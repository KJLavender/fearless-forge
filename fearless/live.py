"""Advice while a game's draft is in progress.

The series-level analysis says what matters before a game. During the draft the
picture changes with every ban and pick: a ban-out needs fewer bans once some of a
player's champions are gone, a key pick may already be taken, and an enemy pick
can break our series plan on the spot. `live_advice` recomputes all of that from
the bans and picks made so far in the current game.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from .analysis import key_picks
from .feasibility import Plan, Slot, check_team, plural
from .history import Tendencies
from .models import Mode, Series
from .rules import locked_for

LEVELS = ("danger", "do", "warn", "info")


@dataclass
class LiveAdvice:
    level: str  # "danger" | "do" | "warn" | "info"
    text: str
    champions: list[str] = field(default_factory=list)


def _usable(series: Series, team: str, player, game: int, gone: set[str], include_practice: bool) -> set[str]:
    return player.champions(include_practice) - locked_for(series, team, game) - gone


def live_advice(
    series: Series,
    us: str,
    game: int,
    *,
    bans: set[str],
    picks: Mapping[str, Mapping[str, str]],
    next_action: tuple[str, str] | None,
    bans_left: Mapping[str, int],
    include_practice: bool = True,
    history: Tendencies | None = None,
    namer: Callable[[str], str] = str,
) -> list[LiveAdvice]:
    """Advice for `us` given the draft so far in `game`.

    `picks` maps team -> {player: champion} for picks already made this game.
    `next_action` is (team, "ban" | "pick") for the next step, or None when done.
    `bans_left` maps team -> bans it still has before its next pick phase ends
    the ban window (the caller decides: usually the bans left in the current phase).
    """
    them = series.opponent(us).name
    gone = set(bans) | {c for ps in picks.values() for c in ps.values()}
    plan: Plan = {Slot(t, p, game): c for t, ps in picks.items() for p, c in ps.items()}
    out: list[LiveAdvice] = []
    our_turn = next_action is not None and next_action[0] == us
    action = next_action[1] if next_action else None

    # --- whole-series check with this game's picks locked in
    ours = check_team(series, us, plan, include_practice=include_practice)
    theirs = check_team(series, them, plan, include_practice=include_practice, worst_case=False)
    if ours.deficit:
        detail = " ".join(sf.explain(namer) for sf in ours.shortfalls)
        out.append(LiveAdvice("danger", f"With the picks so far, {us} can't finish the series on pool champions. {detail}"))
    if theirs.deficit:
        detail = " ".join(sf.explain(namer) for sf in theirs.shortfalls)
        out.append(LiveAdvice("do", f"{them} can no longer finish the series on pool champions. {detail}"))

    # --- ban-outs, both ways
    for team, other, mine in ((them, us, True), (us, them, False)):
        left = bans_left.get(other, 0)
        open_players = [p for p in series.team(team).players if p.name not in picks.get(team, {})]
        for p in open_players:
            usable = _usable(series, team, p, game, gone, include_practice)
            if not usable:
                text = (f"{p.name} has nothing from their pool left in this game." if mine else
                        f"{p.name} has no pool champion left in this game: plan an off-pool pick for them.")
                out.append(LiveAdvice("info" if mine else "danger", text))
            elif len(usable) <= left:
                names = ", ".join(namer(c) for c in sorted(usable, key=namer))
                if mine:
                    level = "do" if our_turn and action == "ban" else "info"
                    out.append(LiveAdvice(level, f"Ban {names} ({plural(len(usable), 'ban')}) and {p.name} has "
                                                 "nothing from their pool left in this game.", sorted(usable)))
                else:
                    out.append(LiveAdvice("warn", f"{them} can ban out {p.name} with {plural(len(usable), 'ban')} "
                                                  f"({names}). Pick for {p.name} early.", sorted(usable)))

    # --- picks worth making now (Hard Fearless: a pick takes the champion away for good)
    our_open = [p for p in series.team(us).players if p.name not in picks.get(us, {})]
    can_play = {c: p.name for p in our_open for c in _usable(series, us, p, game, gone, include_practice)}
    if series.rule.mode is Mode.HARD:
        keys = [c for c in key_picks(series, us, plan, include_practice=include_practice) if c in can_play]
        for c in keys:
            level = "do" if our_turn and action == "pick" else "info"
            out.append(LiveAdvice(level, f"Key pick {namer(c)} is still open: take it for {can_play[c]}. It protects "
                                         "your plan and breaks theirs.", [c]))
        for c, sfs in ours.breakers.items():
            if c in can_play and c not in keys:
                detail = " ".join(sf.explain(namer) for sf in sfs)
                out.append(LiveAdvice("warn", f"Take {namer(c)} before {them} does. If they pick it: {detail}", [c]))

    # --- what the history says they pick in this game number
    if history and history.picks_by_number.get(game):
        their_usable = set().union(*(
            _usable(series, them, p, game, gone, include_practice)
            for p in series.team(them).players if p.name not in picks.get(them, {})
        )) if series.team(them).players else set()
        likely = [t for t in history.picks_by_number[game] if t.champion in their_usable][:4]
        if likely:
            text = ", ".join(f"{namer(t.champion)} ({t.count} of {t.of})" for t in likely)
            out.append(LiveAdvice("info", f"In game {game} of past series, {them} picked {text}. "
                                          "These are still open.", [t.champion for t in likely]))

    order = {lvl: i for i, lvl in enumerate(LEVELS)}
    out.sort(key=lambda a: order[a.level])
    return out
