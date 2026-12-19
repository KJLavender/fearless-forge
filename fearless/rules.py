"""Fearless rule engine: which champions can a team still pick in a given game?"""

from __future__ import annotations

from .models import Game, Mode, Series

# LoL tournament draft: each team bans 3, both teams pick 3, each team bans 2 more,
# then the last 2 picks each.
MAX_BANS = 5
FIRST_PHASE_BANS = 3


def is_reset_game(series: Series, game_number: int) -> bool:
    return series.rule.final_game_reset and game_number == series.best_of


def locked_for(series: Series, team_name: str, game_number: int) -> set[str]:
    """Champions this team may not pick in `game_number` because of Fearless.

    Only picks from earlier games count. Bans never carry over.
    """
    series.team(team_name)  # validates the name
    if series.rule.mode is Mode.OFF or is_reset_game(series, game_number):
        return set()
    locked: set[str] = set()
    for game in series.games:
        if game.number >= game_number:
            continue
        if series.rule.mode is Mode.HARD:
            locked |= game.all_picks()
        else:  # SOFT
            locked |= {c for c in game.picks.get(team_name, {}).values() if c}
    return locked


def used_by(series: Series, team_name: str, before_game: int | None = None) -> set[str]:
    """Champions this team itself has picked so far (optionally before a game number)."""
    out: set[str] = set()
    for game in series.games:
        if before_game is not None and game.number >= before_game:
            continue
        out |= {c for c in game.picks.get(team_name, {}).values() if c}
    return out


def validate_game(series: Series, game: Game, known_champions: set[str] | None = None) -> list[str]:
    """Return human-readable problems with a game's draft (empty list = valid)."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    banned = game.all_bans()

    banned_by: dict[str, str] = {}
    for team_name, team_bans in game.bans.items():
        real = [c for c in team_bans if c]
        if len(real) > MAX_BANS:
            problems.append(f"{team_name} has {len(real)} bans in game {game.number}; the limit is {MAX_BANS}.")
        dupes = {c for c in real if real.count(c) > 1}
        for c in sorted(dupes):
            problems.append(f"{team_name} banned {c} more than once in game {game.number}.")
        for c in sorted(set(real)):
            if c in banned_by and banned_by[c] != team_name:
                problems.append(f"{c} was banned by both teams in game {game.number}; it can only be banned once.")
            banned_by.setdefault(c, team_name)

    for team_name, picks in game.picks.items():
        team = series.team(team_name)
        locked = locked_for(series, team_name, game.number)
        for player_name, champ in picks.items():
            if not champ:
                continue
            team.player(player_name)  # raises if the player does not exist
            where = f"{team_name} {player_name} (game {game.number})"
            if known_champions is not None and champ not in known_champions:
                problems.append(f"{where}: unknown champion {champ!r}.")
            if champ in locked:
                problems.append(f"{where}: {champ} is locked by Fearless (picked in an earlier game).")
            if champ in banned:
                problems.append(f"{where}: {champ} is banned this game.")
            if champ in seen:
                problems.append(f"{where}: {champ} was already picked this game by {seen[champ]}.")
            else:
                seen[champ] = f"{team_name} {player_name}"
    return problems
