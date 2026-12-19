"""One game's draft, step by step, in tournament order.

The LoL tournament draft has 20 steps: 3 bans each, 3 picks each, 2 more bans
each, then the last 2 picks each. `DraftState` records the champions chosen so
far, checks each new step against the draft and the Fearless locks, and turns a
finished draft into a `Game` for the series log.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Game, Series
from .rules import locked_for

BAN, PICK = "ban", "pick"
BLUE, RED = "blue", "red"

DRAFT_ORDER: tuple[tuple[str, str], ...] = (
    # ban phase 1
    (BLUE, BAN), (RED, BAN), (BLUE, BAN), (RED, BAN), (BLUE, BAN), (RED, BAN),
    # pick phase 1
    (BLUE, PICK), (RED, PICK), (RED, PICK), (BLUE, PICK), (BLUE, PICK), (RED, PICK),
    # ban phase 2
    (RED, BAN), (BLUE, BAN), (RED, BAN), (BLUE, BAN),
    # pick phase 2
    (RED, PICK), (BLUE, PICK), (BLUE, PICK), (RED, PICK),
)
PHASES: tuple[tuple[str, int, int], ...] = (  # label, first step, end step (exclusive)
    ("Ban phase 1", 0, 6),
    ("Pick phase 1", 6, 12),
    ("Ban phase 2", 12, 16),
    ("Pick phase 2", 16, 20),
)


@dataclass
class DraftState:
    series: Series
    game_number: int
    blue: str
    red: str
    steps: list[str] = field(default_factory=list)  # "" = skipped ban

    def __post_init__(self) -> None:
        names = {t.name for t in self.series.teams}
        if {self.blue, self.red} != names:
            raise ValueError("Blue and red must be the two teams of the series.")
        if self.game_number not in self.series.remaining_games():
            raise ValueError(f"Game {self.game_number} is not a game that can still be played.")

    # ------------------------------------------------------------------ sides and steps

    def team_on(self, side: str) -> str:
        return self.blue if side == BLUE else self.red

    def side_of(self, team: str) -> str:
        if team == self.blue:
            return BLUE
        if team == self.red:
            return RED
        raise ValueError(f"{team} is not in this draft.")

    @property
    def is_complete(self) -> bool:
        return len(self.steps) >= len(DRAFT_ORDER)

    def next_step(self) -> tuple[str, str, str] | None:
        """(side, action, team) of the next step, or None when the draft is done."""
        if self.is_complete:
            return None
        side, action = DRAFT_ORDER[len(self.steps)]
        return side, action, self.team_on(side)

    @property
    def phase(self) -> str:
        i = len(self.steps)
        for label, start, end in PHASES:
            if start <= i < end:
                return label
        return "Done"

    def _chosen(self, team: str, action: str) -> list[str]:
        side = self.side_of(team)
        return [c for c, (s, a) in zip(self.steps, DRAFT_ORDER) if s == side and a == action and c]

    def bans(self, team: str) -> list[str]:
        return self._chosen(team, BAN)

    def picks(self, team: str) -> list[str]:
        return self._chosen(team, PICK)

    def remaining_bans(self, team: str, phase_only: bool = True) -> int:
        side = self.side_of(team)
        i = len(self.steps)
        end = len(DRAFT_ORDER)
        if phase_only:
            # Bans left before the next pick: the rest of the current ban phase, or
            # of the next ban phase if we are in a pick phase.
            upcoming = [p for p in PHASES if p[0].startswith("Ban") and p[2] > i]
            if not upcoming:
                return 0
            _, start, end = upcoming[0]
            i = max(i, start)
        return sum(1 for s, a in DRAFT_ORDER[i:end] if s == side and a == BAN)

    # ------------------------------------------------------------------ changes

    def check(self, champion: str) -> list[str]:
        step = self.next_step()
        if step is None:
            return ["The draft is already complete."]
        side, action, team = step
        if not champion:
            return [] if action == BAN else ["A pick can't be skipped."]
        problems = []
        if champion in self.steps:
            problems.append(f"{champion} was already banned or picked in this game.")
        if action == PICK and champion in locked_for(self.series, team, self.game_number):
            problems.append(f"{champion} is locked for {team} by Fearless.")
        return problems

    def apply(self, champion: str) -> None:
        problems = self.check(champion)
        if problems:
            raise ValueError(" ".join(problems))
        self.steps.append(champion)

    def undo(self) -> None:
        if self.steps:
            self.steps.pop()

    # ------------------------------------------------------------------ result

    def to_game(self, assignments: dict[str, dict[str, str]], winner: str | None) -> Game:
        """Turn the finished draft into a `Game`. `assignments` maps team -> {player: champion}."""
        if not self.is_complete:
            raise ValueError("The draft is not complete yet.")
        for team_name in (self.blue, self.red):
            team = self.series.team(team_name)
            given = assignments.get(team_name, {})
            if set(given) != {p.name for p in team.players}:
                raise ValueError(f"Assign one champion to each {team_name} player.")
            if sorted(given.values()) != sorted(self.picks(team_name)):
                raise ValueError(f"The {team_name} assignment must use exactly its five picks.")
        if winner is not None and winner not in (self.blue, self.red):
            raise ValueError("The winner must be one of the two teams.")
        return Game(
            self.game_number,
            {t: dict(assignments[t]) for t in (self.blue, self.red)},
            {t: self.bans(t) for t in (self.blue, self.red)},
            winner,
        )
