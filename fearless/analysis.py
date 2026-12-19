"""Coach-facing analysis built on top of the feasibility check."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from .feasibility import Plan, TeamFeasibility, check_team, plural
from .models import Mode, Series
from .rules import FIRST_PHASE_BANS, MAX_BANS, locked_for

LEVELS = ("danger", "warning", "watch")
Namer = Callable[[str], str]


@dataclass
class Alert:
    level: str  # "danger" | "warning" | "watch"
    player: str | None
    message: str


def exhaustion_warnings(
    report: TeamFeasibility,
    namer: Namer = str,
    opponent: str = "the opponent",
    *,
    as_opponent: bool = False,
    bans: Sequence[BanOut] = (),
) -> list[Alert]:
    """Turn a feasibility report into plain-language warnings, most severe first.

    With `as_opponent=True` the report is about the other team, so risks to them
    are phrased as chances for us ("if you pick X ..."). `bans` are ban-outs
    against this team (see `ban_outs`); only first-phase ones are reported.
    """
    out: list[Alert] = []
    if not report.games:
        return out

    for sf in report.shortfalls:
        out.append(Alert("danger", None, "Can't finish the series on pool champions. " + sf.explain(namer)))

    for player, margin in report.margins.items():
        have = len(report.options.get(player, []))
        need = have - margin
        if margin < 0:
            out.append(Alert("danger", player,
                f"{player} has {plural(have, 'usable champion')} left but may need to play "
                f"{plural(need, 'more game')}."))
        elif margin == 0:
            out.append(Alert("warning", player,
                f"{player} has exactly {plural(have, 'champion')} for {plural(need, 'game')}: no spare. "
                "Every one of them has to be played."))
        elif margin == 1:
            out.append(Alert("watch", player,
                f"{player} has only 1 spare champion ({have} left for {plural(need, 'game')})."))

    for champ, shortfalls in report.breakers.items():
        detail = " ".join(sf.explain(namer) for sf in shortfalls)
        if as_opponent:
            out.append(Alert("warning", None,
                f"Chance for you: if you pick {namer(champ)}, {report.team} can't finish on pool champions. {detail}"))
        else:
            out.append(Alert("warning", None,
                f"If {opponent} picks {namer(champ)} first, the plan breaks: {detail} "
                f"Pick {namer(champ)} yourself before they do. A ban only keeps it out of one game."))

    sure = [b for b in bans if b.first_phase]
    if len(sure) == 1:
        b = sure[0]
        champs = ", ".join(namer(c) for c in b.bans)
        if as_opponent:
            out.append(Alert("warning", b.player,
                f"Chance for you in game {b.game}: ban {champs} ({plural(len(b.bans), 'ban')}) and "
                f"{b.player} has nothing from their pool left for that game. Use your first three bans, "
                "before they can pick around it."))
        else:
            out.append(Alert("warning", b.player,
                f"{b.player} has only {plural(len(b.bans), 'usable champion')} for game {b.game} ({champs}). "
                f"{opponent} can ban all of them in the first ban phase and force an off-pool pick."))
    elif sure:
        who = "; ".join(f"{b.player} ({', '.join(namer(c) for c in b.bans)})" for b in sure)
        game = sure[0].game
        if as_opponent:
            out.append(Alert("warning", None,
                f"Chance for you in game {game}: your first three bans can leave one of these players with "
                f"nothing from their pool: {who}."))
        else:
            out.append(Alert("warning", None,
                f"In game {game}, {opponent} can use their first three bans to leave one of these players "
                f"with nothing from their pool: {who}."))

    order = {lvl: i for i, lvl in enumerate(LEVELS)}
    out.sort(key=lambda w: order[w.level])
    return out


def _pressure(margin: int) -> float:
    """How much a player's thin pool hurts. Grows fast as spares run out."""
    if margin < 0:
        return 8.0 + (-margin) * 4.0
    return {0: 4.0, 1: 2.0, 2: 1.0}.get(margin, 0.0)


@dataclass
class PressureTarget:
    champion: str
    score: float
    players: list[str]  # opponent players who lose an option
    new_holes: int  # slots they could no longer fill on pool champions
    explanation: str
    we_can_play: bool = False
    margins_after: dict[str, int] = field(default_factory=dict)


def pressure_targets(
    series: Series,
    target_team: str,
    plan: Plan | None = None,
    *,
    include_practice: bool = True,
    top_k: int | None = 8,
    namer: Namer = str,
) -> list[PressureTarget]:
    """Rank the target team's champions by how much losing them hurts their series.

    For every champion the target team can still use, remove it for the rest of
    the series and re-run the feasibility check. Champions whose loss opens a hole
    (an unfillable slot) or squeezes a thin pool rank highest - these are the
    bottleneck champions.
    """
    base = check_team(series, target_team, plan, include_practice=include_practice, worst_case=False)
    if not base.games or not base.options:
        return []
    base_pressure = sum(_pressure(m) for m in base.margins.values())

    us = series.opponent(target_team).name
    ours = check_team(series, us, plan, include_practice=include_practice, worst_case=False)
    our_options = set().union(*map(set, ours.options.values())) if ours.options else set()

    results: list[PressureTarget] = []
    for champ in sorted(set().union(*map(set, base.options.values()))):
        after = check_team(series, target_team, plan, include_practice=include_practice,
                           removed={champ}, worst_case=False)
        players = sorted(p for p, opts in base.options.items() if champ in opts)
        new_holes = after.deficit - base.deficit
        delta = sum(_pressure(m) for m in after.margins.values()) - base_pressure
        score = 10.0 * new_holes + delta + 0.25 * (len(players) - 1)

        parts = []
        if new_holes > 0:
            parts.append(f"they can no longer fill {plural(new_holes, 'more slot')} with pool champions")
        if len(players) > 1:
            parts.append(f"flex pick for {' and '.join(players)}")
        for p in players:
            before_m, after_m = base.margins.get(p, 0), after.margins.get(p, 0)
            if after_m < 0:
                parts.append(f"{p} would be {plural(-after_m, 'champion')} short")
            elif after_m == 0:
                parts.append(f"{p} would have no spare")
            elif after_m == 1:
                parts.append(f"{p} down to 1 spare")
        explanation = "; ".join(parts) if parts else "small effect: they have other options"

        results.append(PressureTarget(champ, round(score, 2), players, new_holes, explanation,
                                      we_can_play=champ in our_options, margins_after=after.margins))

    results.sort(key=lambda r: (-r.score, -len(r.players), namer(r.champion)))
    return results[:top_k] if top_k else results


def key_picks(series: Series, us: str, plan: Plan | None = None, *, include_practice: bool = True) -> list[str]:
    """Champions that protect us AND hurt them: one of our breakers that is also a
    breaker for the opponent. Picking one early is a two-for-one under Hard Fearless."""
    if series.rule.mode is not Mode.HARD:
        return []
    ours = check_team(series, us, plan, include_practice=include_practice)
    theirs = check_team(series, series.opponent(us).name, plan, include_practice=include_practice)
    return sorted(set(ours.breakers) & set(theirs.breakers))


@dataclass
class BanOut:
    """A player whose usable pool for the next game fits inside one team's bans."""

    team: str
    player: str
    role: str
    game: int
    bans: list[str]  # every pool champion the player can still use in that game
    shared: list[str] = field(default_factory=list)  # of those, ones the banning team could play too

    @property
    def first_phase(self) -> bool:
        """Fits in the first ban phase, before any picks, so they can't dodge it.

        Bans 4 and 5 come after three picks each: by then they can have picked
        this player already."""
        return len(self.bans) <= FIRST_PHASE_BANS


def ban_outs(series: Series, target_team: str, *, include_practice: bool = True,
             max_bans: int = MAX_BANS) -> list[BanOut]:
    """Players on `target_team` who can be banned out of their pool in the next game.

    A ban lasts one game, so it can't take a champion away for the series. What it
    can do is cover every champion a thin pool has left: then that player has to
    play something off their pool in that game. Based on the games played so far.
    Sorted cheapest first; check `first_phase` to see whether they can dodge it.
    """
    remaining = series.remaining_games()
    if not remaining:
        return []
    game = remaining[0]
    team = series.team(target_team)
    other = series.opponent(target_team)
    other_can_play = set().union(*(p.champions(include_practice) for p in other.players))
    other_can_play -= locked_for(series, other.name, game)

    out = []
    for p in team.players:
        usable = p.champions(include_practice) - locked_for(series, target_team, game)
        if 0 < len(usable) <= max_bans:
            out.append(BanOut(target_team, p.name, p.role, game, sorted(usable), sorted(usable & other_can_play)))
    out.sort(key=lambda b: (len(b.bans), b.player))
    return out


def how_to_deny(series: Series) -> str:
    if series.rule.mode is Mode.HARD:
        return ("To take one of these away for the rest of the series, pick it yourself: under Hard Fearless "
                "it is then locked for both teams. Banning it only keeps it out of one game.")
    if series.rule.mode is Mode.SOFT:
        return ("Under Soft Fearless your picks don't lock anything for them, and a ban only lasts one game. "
                "Read this list as what they rely on most, not as something you can take away for good.")
    return "Without Fearless nothing carries over, and a ban only lasts one game."
