"""Coach-facing analysis built on top of the feasibility check."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .feasibility import Plan, TeamFeasibility, check_team, plural
from .models import Mode, Series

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
) -> list[Alert]:
    """Turn a feasibility report into plain-language warnings, most severe first.

    With `as_opponent=True` the report is about the other team, so risks to them
    are phrased as chances for us ("if you pick X ...").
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
                "Every one of them has to be played, and bans can force an off-pool pick."))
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
                f"Consider picking or banning {namer(champ)} early."))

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


def how_to_deny(series: Series) -> str:
    if series.rule.mode is Mode.HARD:
        return ("A ban keeps it out of one game. Under Hard Fearless you can also pick it yourself: "
                "once you play it, it is gone for them for the rest of the series.")
    if series.rule.mode is Mode.SOFT:
        return "Under Soft Fearless only bans work, and a ban lasts one game."
    return "Without Fearless, a ban only lasts one game."
