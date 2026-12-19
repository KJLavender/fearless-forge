"""Can a team still get through the rest of the series on champions its players know?

We model the rest of the series as a bipartite graph:

* left side  - one node per (player, game) slot that still has to be filled
* right side - one node per "champion use" that the rule still allows
* edge       - the player has that champion in their pool and it is not locked

A team can finish the series on comfort picks exactly when a maximum matching
covers every slot. When it can't, we pull out a *Hall violator*: a group of
slots that together can reach fewer champions than there are slots. That group
is the explanation we show the coach ("Top and Mid need 4 champions in games
3-5 but only have 3 between them").

What a "champion use" is depends on the rule:

* Hard Fearless  - one use per champion for the whole series, shared by both teams
* Soft Fearless  - one use per champion per team
* No Fearless / final-game reset - one use per champion per game
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import TypeVar

from .models import Mode, Series
from .rules import is_reset_game, locked_for


@dataclass(frozen=True, order=True)
class Slot:
    team: str
    player: str
    game: int


Plan = dict[Slot, str]


# --------------------------------------------------------------------------- matching


L = TypeVar("L", bound=Hashable)
R = TypeVar("R", bound=Hashable)


def max_matching(adj: Mapping[L, Iterable[R]]) -> dict[L, R]:
    """Maximum bipartite matching with augmenting paths (Kuhn's algorithm).

    `adj` maps each left node to the right nodes it may use. Returns left -> right.
    Graphs here are tiny (at most ~50 slots), so the simple algorithm is plenty.
    """
    options = {u: sorted(vs, key=repr) for u, vs in adj.items()}
    owner: dict[R, L] = {}  # right -> left

    def augment(u: L, seen: set[R]) -> bool:
        for v in options[u]:
            if v in seen:
                continue
            seen.add(v)
            if v not in owner or augment(owner[v], seen):
                owner[v] = u
                return True
        return False

    # Most constrained slots first: same result size, more natural assignments.
    for u in sorted(options, key=lambda x: (len(options[x]), repr(x))):
        augment(u, set())
    return {u: v for v, u in owner.items()}


def hall_violators(adj: Mapping[L, Iterable[R]], matching: Mapping[L, R]) -> list[tuple[set[L], set[R]]]:
    """For every unmatched left node, return the set of left nodes and right nodes
    reachable by alternating paths. Each such group has more left nodes than right
    nodes (Hall's condition fails), which is exactly why some slot stays empty.
    Overlapping groups are merged.
    """
    owner = {v: u for u, v in matching.items()}
    groups: list[tuple[set[L], set[R]]] = []
    for start in adj:
        if start in matching:
            continue
        lefts, rights, queue = {start}, set(), [start]
        while queue:
            u = queue.pop()
            for v in adj[u]:
                if v in rights:
                    continue
                rights.add(v)
                w = owner.get(v)  # always matched, otherwise the matching was not maximum
                if w is not None and w not in lefts:
                    lefts.add(w)
                    queue.append(w)
        groups.append((lefts, rights))

    merged: list[tuple[set[L], set[R]]] = []
    for lefts, rights in groups:
        for m in merged:
            if m[0] & lefts:
                m[0].update(lefts)
                m[1].update(rights)
                break
        else:
            merged.append((set(lefts), set(rights)))
    return merged


# --------------------------------------------------------------------------- rule-aware graph


def use_key(series: Series, team: str, game: int, champion: str) -> tuple:
    """The right-hand node a pick consumes under the series rule."""
    if series.rule.mode is Mode.OFF or is_reset_game(series, game):
        return "game", game, champion
    if series.rule.mode is Mode.HARD:
        return "series", champion
    return "team", team, champion


def validate_plan(series: Series, plan: Plan) -> tuple[list[str], list[str]]:
    """Check a sandbox plan. Returns (errors, warnings).

    Errors break the rule; warnings are allowed but worth a look (off-pool picks).
    """
    errors: list[str] = []
    warnings: list[str] = []
    remaining = set(series.remaining_games())
    taken: dict[tuple, Slot] = {}
    in_game: dict[tuple[int, str], Slot] = {}

    for slot, champ in sorted(plan.items()):
        if not champ:
            continue
        label = f"{slot.team} {slot.player} game {slot.game}"
        if slot.game not in remaining:
            errors.append(f"{label}: game {slot.game} is not a game that can still be played.")
            continue
        team = series.team(slot.team)
        player = team.player(slot.player)
        if champ in locked_for(series, slot.team, slot.game):
            errors.append(f"{label}: {champ} is already locked by Fearless.")
        key = use_key(series, slot.team, slot.game, champ)
        if key in taken:
            other = taken[key]
            errors.append(
                f"{label}: {champ} is also planned for {other.team} {other.player} in game {other.game}."
            )
        else:
            taken[key] = slot
        same_game = (slot.game, champ)
        if same_game in in_game and in_game[same_game].team != slot.team:
            errors.append(f"{label}: {champ} is planned for both teams in game {slot.game}.")
        in_game.setdefault(same_game, slot)
        if champ not in player.pool:
            warnings.append(f"{label}: {champ} is not in {slot.player}'s champion pool.")
        elif player.pool[champ] == "practice":
            warnings.append(f"{label}: {champ} is only a practice pick for {slot.player}.")
    return errors, warnings


@dataclass
class Shortfall:
    slots: list[Slot]
    champions: list[str]

    @property
    def missing(self) -> int:
        return len(self.slots) - len(self.champions)

    def explain(self, namer: Callable[[str], str] = str) -> str:
        by_player: dict[str, list[int]] = {}
        for s in sorted(self.slots):
            by_player.setdefault(s.player, []).append(s.game)
        who = " and ".join(
            f"{p} (game{'s' if len(g) > 1 else ''} {', '.join(map(str, g))})" for p, g in by_player.items()
        )
        verb = "needs" if len(by_player) == 1 else "need"
        n = len(self.champions)
        champs = ", ".join(sorted(namer(c) for c in self.champions))
        if n == 0:
            left = "no usable champions are left for them"
        elif n == 1:
            left = f"only 1 usable champion is left for them: {champs}"
        else:
            left = f"only {n} usable champions are left for them: {champs}"
        return f"{who} {verb} {plural(len(self.slots), 'pick')}, but {left}. Short by {self.missing}."


def plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def merge_by_player(shortfalls: list[Shortfall]) -> list[Shortfall]:
    """Join shortfalls that involve the same player so each player is named once.

    Groups from `hall_violators` never share champions unless they share slots,
    so merging keeps `missing` additive.
    """
    merged: list[Shortfall] = []
    for sf in shortfalls:
        players = {s.player for s in sf.slots}
        for m in merged:
            if players & {s.player for s in m.slots}:
                m.slots = sorted(set(m.slots) | set(sf.slots))
                m.champions = sorted(set(m.champions) | set(sf.champions))
                break
        else:
            merged.append(Shortfall(list(sf.slots), list(sf.champions)))
    return merged


@dataclass
class TeamFeasibility:
    team: str
    games: list[int]
    slots: list[Slot]
    assignment: dict[Slot, str]  # one way to fill the open slots (best effort if infeasible)
    shortfalls: list[Shortfall]
    margins: dict[str, int]  # player -> spare champions beyond what they need
    options: dict[str, list[str]]  # player -> champions still usable
    contested: list[str] = field(default_factory=list)  # shared with the opponent (hard fearless)
    # contested champion -> what breaks if the opponent picks it first
    breakers: dict[str, list[Shortfall]] = field(default_factory=dict)

    @property
    def deficit(self) -> int:
        return len(self.slots) - len(self.assignment)

    @property
    def status(self) -> str:
        if self.deficit > 0:
            return "infeasible"
        if self.breakers:
            return "at_risk"
        return "ok"


def _player_options(series: Series, team_name: str, player, game: int, include_practice: bool) -> set[str]:
    return player.champions(include_practice) - locked_for(series, team_name, game)


def check_team(
    series: Series,
    team_name: str,
    plan: Plan | None = None,
    *,
    include_practice: bool = True,
    removed: Iterable[str] = (),
    worst_case: bool = True,
) -> TeamFeasibility:
    """Can `team_name` fill every remaining (player, game) slot with a pool champion?

    `plan`      - sandbox picks that are already decided (either team).
    `removed`   - champions to treat as gone for the rest of the series (used for
                  "what if they lose X" analysis).
    `worst_case`- under Hard Fearless, also find each champion both teams want
                  whose loss (the opponent picks it first) would break our plan.
    """
    plan = {s: c for s, c in (plan or {}).items() if c}
    removed = set(removed)
    team = series.team(team_name)
    games = series.remaining_games()

    # Right-hand nodes already consumed by planned picks. Under Hard Fearless the
    # opponent's plan matters too; under Soft only our own.
    blocked = {
        use_key(series, s.team, s.game, c)
        for s, c in plan.items()
        if s.game in games and (series.rule.mode is Mode.HARD or s.team == team_name)
    }
    # Champions planned by the other team in a given game can't be ours in that game.
    opp_in_game = {(s.game, c) for s, c in plan.items() if s.team != team_name}

    open_slots: list[Slot] = []
    adj: dict[Slot, set[tuple]] = {}
    options: dict[str, set[str]] = {}
    for player in team.players:
        for g in games:
            slot = Slot(team_name, player.name, g)
            if slot in plan:
                continue
            champs = _player_options(series, team_name, player, g, include_practice)
            if not is_reset_game(series, g):
                champs -= removed
            champs = {
                c for c in champs
                if use_key(series, team_name, g, c) not in blocked and (g, c) not in opp_in_game
            }
            open_slots.append(slot)
            adj[slot] = {use_key(series, team_name, g, c) for c in champs}
            options.setdefault(player.name, set()).update(champs)

    matching = max_matching(adj)
    assignment = {s: key[-1] for s, key in matching.items()}
    shortfalls = merge_by_player([
        Shortfall(sorted(lefts), sorted({k[-1] for k in rights}))
        for lefts, rights in hall_violators(adj, matching)
    ])

    margins = {}
    for player in team.players:
        need = sum(1 for s in open_slots if s.player == player.name)
        if need:
            margins[player.name] = len(options.get(player.name, ())) - need

    report = TeamFeasibility(
        team=team_name,
        games=games,
        slots=open_slots,
        assignment=assignment,
        shortfalls=shortfalls,
        margins=margins,
        options={p: sorted(c) for p, c in options.items()},
    )

    if series.rule.mode is Mode.HARD and games:
        opp = series.opponent(team_name)
        opp_wants = set()
        for p in opp.players:
            opp_wants |= _player_options(series, opp.name, p, games[0], include_practice)
        ours = set().union(*options.values()) if options else set()
        contested = sorted((ours & opp_wants) - removed)
        report.contested = contested
        if worst_case and report.deficit == 0:
            for champ in contested:
                after = check_team(
                    series, team_name, plan,
                    include_practice=include_practice,
                    removed=removed | {champ},
                    worst_case=False,
                )
                if after.deficit > 0:
                    report.breakers[champ] = after.shortfalls
    return report
