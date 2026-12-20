"""Scouting from past drafts: what a team picks and bans, and how that shifts late in a series.

Coaches already keep past drafts in spreadsheets. The history file is one row per
team per game:

    date,series,game,team,opponent,side,result,top,jungle,mid,bot,support,bans
    2026-11-02,IW-NOVA,1,Iron Wolves,Nova,blue,win,Ornn,Sejuani,Azir,Varus,Rell,Jayce;Yone;Xayah;Maokai;Ezreal

`bans` lists the team's own bans in draft order, separated by `;`. The first three
are the first ban phase. Every number we show comes with the sample it is based on,
so a coach can tell a habit from a one-off.
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from .data import ChampionDB, PoolImportError
from .models import ROLES, Series, Team
from .rules import FIRST_PHASE_BANS

HISTORY_COLUMNS = ("date", "series", "game", "team", "opponent", "side", "result",
                   "top", "jungle", "mid", "bot", "support", "bans")
SIDES = ("blue", "red")
RESULTS = ("win", "loss", "")
# Games played on a champion -> pool tier suggested from history.
MAIN_AT, OK_AT = 3, 2


@dataclass
class HistoryGame:
    date: str
    series: str
    game: int
    team: str
    opponent: str
    side: str
    won: bool | None
    picks: dict[str, str]  # role -> champion id
    bans: list[str]  # in draft order


def read_history_csv(text: str, db: ChampionDB) -> list[HistoryGame]:
    """Parse a draft history CSV. Collects every problem before raising."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    header = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
    missing = [c for c in HISTORY_COLUMNS if c not in header and c not in ("date", "result", "bans", "side")]
    if missing:
        raise PoolImportError(f"Missing column(s): {', '.join(missing)}.")

    games: list[HistoryGame] = []
    errors: list[str] = []
    seen: set[tuple[str, str, int]] = set()
    for line_no, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if not any(row.values()):
            continue
        where = f"line {line_no}"
        team, series = row.get("team", ""), row.get("series", "")
        if not team or not series:
            errors.append(f"{where}: team and series are required.")
            continue
        try:
            number = int(row.get("game", ""))
            if number < 1:
                raise ValueError
        except ValueError:
            errors.append(f"{where}: game must be a number from 1 up.")
            continue
        key = (team, series, number)
        if key in seen:
            errors.append(f"{where}: {team} game {number} of {series} is listed twice.")
            continue
        seen.add(key)
        side = row.get("side", "").lower()
        if side not in SIDES + ("",):
            errors.append(f"{where}: side must be blue or red.")
            continue
        result = row.get("result", "").lower()
        if result not in RESULTS:
            errors.append(f"{where}: result must be win or loss.")
            continue

        picks: dict[str, str] = {}
        bad = False
        for role in ROLES:
            text_champ = row.get(role.lower(), "")
            if not text_champ:
                continue
            champ = db.resolve(text_champ)
            if champ is None:
                errors.append(f"{where}: unknown champion {text_champ!r} ({role}).")
                bad = True
            else:
                picks[role] = champ
        bans: list[str] = []
        for text_ban in filter(None, (b.strip() for b in row.get("bans", "").split(";"))):
            champ = db.resolve(text_ban)
            if champ is None:
                errors.append(f"{where}: unknown banned champion {text_ban!r}.")
                bad = True
            else:
                bans.append(champ)
        if bad:
            continue
        games.append(HistoryGame(row.get("date", ""), series, number, team, row.get("opponent", ""),
                                 side, {"win": True, "loss": False}.get(result), picks, bans))
    if errors:
        raise PoolImportError("\n".join(errors))
    return games


def series_to_history(series: Series, series_id: str, date: str = "") -> list[HistoryGame]:
    """Convert each team's played games into rows for scouting history."""
    history = []
    for game in series.games:
        for team in series.teams:
            player_picks = game.picks.get(team.name, {})
            picks = {
                player.role: player_picks[player.name]
                for player in team.players
                if player_picks.get(player.name)
            }
            won = None if game.winner is None else game.winner == team.name
            history.append(HistoryGame(
                date, series_id, game.number, team.name, series.opponent(team.name).name, "", won, picks,
                list(game.bans.get(team.name, [])),
            ))
    return history


def write_history_csv(games: list[HistoryGame], namer: Callable[[str], str] = str) -> str:
    """Write history rows in the CSV format accepted by the history importer."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(HISTORY_COLUMNS)
    for game in games:
        result = "" if game.won is None else "win" if game.won else "loss"
        writer.writerow([
            game.date,
            game.series,
            game.game,
            game.team,
            game.opponent,
            game.side,
            result,
            *(namer(game.picks[role]) if role in game.picks else "" for role in ROLES),
            ";".join(namer(champ) for champ in game.bans),
        ])
    return buf.getvalue()


@dataclass
class Tally:
    """`count` out of `of` games (or series)."""

    champion: str
    count: int
    of: int

    @property
    def share(self) -> float:
        return self.count / self.of if self.of else 0.0


def _tallies(counter: Counter, of: int, top: int | None = None) -> list[Tally]:
    items = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    return [Tally(c, n, of) for c, n in items[:top]]


@dataclass
class Tendencies:
    team: str
    games: int
    series: int
    wins: int
    picks_by_role: dict[str, list[Tally]]
    bans: list[Tally]  # any phase, out of games
    first_phase_bans: list[Tally]  # first three bans, out of games
    games_by_number: dict[int, int]  # game number -> how many games with that number
    picks_by_number: dict[int, list[Tally]]  # game number -> picks in that game slot
    late_only: dict[str, list[str]] = field(default_factory=dict)  # role -> champions seen only in game 3+
    openers: list[Tally] = field(default_factory=list)  # picks in game 1, out of series
    # Under Fearless a team plays a champion at most once per series, so "how many
    # series" is the honest measure of a habit. role -> tallies out of series.
    series_picks_by_role: dict[str, list[Tally]] = field(default_factory=dict)
    # (role, champion) -> game numbers it was picked in, one entry per series
    pick_games: dict[tuple[str, str], list[int]] = field(default_factory=dict)


def tendencies(history: Iterable[HistoryGame], team: str) -> Tendencies:
    games = [g for g in history if g.team == team]
    series = {g.series for g in games}
    picks_by_role = {r: Counter() for r in ROLES}
    by_number: dict[int, Counter] = {}
    games_by_number: Counter = Counter()
    bans, first = Counter(), Counter()
    early_roles: dict[str, set[str]] = {r: set() for r in ROLES}
    late_roles: dict[str, set[str]] = {r: set() for r in ROLES}
    series_roles: dict[str, Counter] = {r: Counter() for r in ROLES}
    pick_games: dict[tuple[str, str], list[int]] = {}
    seen_in_series: set[tuple[str, str, str]] = set()
    for g in sorted(games, key=lambda g: (g.series, g.game)):
        games_by_number[g.game] += 1
        bucket = by_number.setdefault(g.game, Counter())
        for role, champ in g.picks.items():
            picks_by_role[role][champ] += 1
            bucket[champ] += 1
            (late_roles if g.game >= 3 else early_roles)[role].add(champ)
            if (g.series, role, champ) not in seen_in_series:
                seen_in_series.add((g.series, role, champ))
                series_roles[role][champ] += 1
                pick_games.setdefault((role, champ), []).append(g.game)
        bans.update(set(g.bans))
        first.update(set(g.bans[:FIRST_PHASE_BANS]))
    n = len(games)
    return Tendencies(
        team=team,
        games=n,
        series=len(series),
        wins=sum(1 for g in games if g.won),
        picks_by_role={r: _tallies(c, n) for r, c in picks_by_role.items()},
        bans=_tallies(bans, n),
        first_phase_bans=_tallies(first, n),
        games_by_number=dict(sorted(games_by_number.items())),
        picks_by_number={k: _tallies(v, games_by_number[k]) for k, v in sorted(by_number.items())},
        late_only={r: sorted(late_roles[r] - early_roles[r]) for r in ROLES if late_roles[r] - early_roles[r]},
        openers=_tallies(by_number.get(1, Counter()), games_by_number.get(1, 0)),
        series_picks_by_role={r: _tallies(c, len(series)) for r, c in series_roles.items()},
        pick_games=pick_games,
    )


def _when(games: list[int]) -> str:
    if len(games) == 1:
        return f"in game {games[0]}"
    if len(set(games)) == 1:
        return f"in game {games[0]} every time"
    return "in games " + ", ".join(str(n) for n in sorted(games))


def insights(t: Tendencies, namer: Callable[[str], str] = str, *, min_share: float = 0.6) -> list[str]:
    """The tendencies worth a coach's attention, as plain sentences with their sample size."""
    if not t.games:
        return []
    out: list[str] = []
    for tally in t.first_phase_bans[:3]:
        if tally.share >= min_share:
            out.append(f"{t.team} bans {namer(tally.champion)} in the first ban phase in {tally.count} of "
                       f"{tally.of} games ({tally.share:.0%}).")
    habits = [(tally, role) for role, tallies in t.series_picks_by_role.items() for tally in tallies
              if tally.of >= 2 and tally.count >= 2 and tally.share >= min_share]
    habits.sort(key=lambda x: (-x[0].share, ROLES.index(x[1]), x[0].champion))
    for tally, role in habits[:4]:
        games = t.pick_games[(role, tally.champion)]
        note = " Under Fearless it is then gone for the rest of that series." if set(games) == {1} else ""
        out.append(f"Their {role.lower()} picks {namer(tally.champion)} in {tally.count} of {tally.of} series, "
                   f"{_when(games)}.{note}")
    late = {r: cs for r, cs in t.late_only.items() if len(cs) >= 2}
    for role, champs in sorted(late.items(), key=lambda kv: (-len(kv[1]), ROLES.index(kv[0])))[:2]:
        out.append(f"From game 3 on, their {role.lower()} falls back on {', '.join(namer(c) for c in champs)}, "
                   "champions they never pick earlier in a series. That is where their pool runs thin.")
    roles_of: dict[str, list[str]] = {}
    for role, champs in t.late_only.items():
        for c in champs:
            roles_of.setdefault(c, []).append(role.lower())
    for champ, roles in sorted(roles_of.items()):
        if len(roles) >= 2:
            out.append(f"{namer(champ)} is their late-series flex pick: played {' and '.join(roles)}, "
                       "only in games 3 and later.")
    return out


def evidence(t: Tendencies, champion: str) -> str | None:
    """One line on what the history says about a champion for this team, or None."""
    parts = []
    for role, tallies in t.series_picks_by_role.items():
        for tally in tallies:
            if tally.champion == champion:
                games = t.pick_games[(role, champion)]
                parts.append(f"their {role.lower()} picked it in {tally.count} of {tally.of} series ({_when(games)})")
    for tally in t.first_phase_bans:
        if tally.champion == champion and tally.count >= 2:
            parts.append(f"they ban it first phase in {tally.count} of {tally.of} games")
    return "; ".join(parts) if parts else None


def pools_from_history(history: Iterable[HistoryGame], team: str) -> dict[str, dict[str, str]]:
    """Role -> {champion: tier}, from how often the team played each champion in that role."""
    counts: dict[str, Counter] = {r: Counter() for r in ROLES}
    for g in history:
        if g.team == team:
            for role, champ in g.picks.items():
                counts[role][champ] += 1
    tier = lambda n: "main" if n >= MAIN_AT else ("ok" if n >= OK_AT else "practice")  # noqa: E731
    return {r: {c: tier(n) for c, n in sorted(cnt.items())} for r, cnt in counts.items() if cnt}


def merge_pools(team: Team, pools: dict[str, dict[str, str]]) -> list[str]:
    """Add history champions to the players of `team`, matched by role.

    Existing champions stay; a champion seen in history keeps the higher of the two
    tiers. Returns one line per player that changed, for the coach to read.
    """
    rank = {"practice": 0, "ok": 1, "main": 2}
    changes = []
    for player in team.players:
        added = []
        for champ, tier in pools.get(player.role, {}).items():
            old = player.pool.get(champ)
            if old is None:
                player.pool[champ] = tier
                added.append(champ)
            elif rank[tier] > rank[old]:
                player.pool[champ] = tier
        if added:
            changes.append(f"{player.name}: added {', '.join(sorted(added))}")
    return changes
