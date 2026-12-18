"""Plain data structures for a Fearless Draft series.

Champions are stored by their Data Dragon id (e.g. "MonkeyKing" for Wukong).
Everything here is a simple dataclass that can round-trip through JSON so a
coach can save a series and load it again later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

ROLES = ("Top", "Jungle", "Mid", "Bot", "Support")
TIERS = ("main", "ok", "practice")


class Mode(str, Enum):
    HARD = "hard"  # a pick locks the champion for BOTH teams (official LoL esports rule)
    SOFT = "soft"  # a pick only locks the champion for the team that picked it
    OFF = "off"  # normal tournament draft, nothing carries over


@dataclass(frozen=True)
class FearlessRule:
    mode: Mode = Mode.HARD
    # Some formats unlock every champion again for the last possible game.
    final_game_reset: bool = False

    def to_dict(self) -> dict:
        return {"mode": self.mode.value, "final_game_reset": self.final_game_reset}

    @classmethod
    def from_dict(cls, d: dict) -> "FearlessRule":
        return cls(Mode(d.get("mode", "hard")), bool(d.get("final_game_reset", False)))


@dataclass
class Player:
    name: str
    role: str
    # champion id -> tier ("main", "ok", "practice")
    pool: dict[str, str] = field(default_factory=dict)

    def champions(self, include_practice: bool = True) -> set[str]:
        return {c for c, t in self.pool.items() if include_practice or t != "practice"}

    def to_dict(self) -> dict:
        return {"name": self.name, "role": self.role, "pool": dict(self.pool)}

    @classmethod
    def from_dict(cls, d: dict) -> "Player":
        return cls(d["name"], d["role"], dict(d.get("pool", {})))


@dataclass
class Team:
    name: str
    players: list[Player] = field(default_factory=list)

    def player(self, name: str) -> Player:
        for p in self.players:
            if p.name == name:
                return p
        raise KeyError(f"{self.name} has no player named {name!r}")

    def to_dict(self) -> dict:
        return {"name": self.name, "players": [p.to_dict() for p in self.players]}

    @classmethod
    def from_dict(cls, d: dict) -> "Team":
        return cls(d["name"], [Player.from_dict(p) for p in d.get("players", [])])


@dataclass
class Game:
    number: int
    # team name -> {player name -> champion id}
    picks: dict[str, dict[str, str]] = field(default_factory=dict)
    # team name -> champion ids banned by that team
    bans: dict[str, list[str]] = field(default_factory=dict)
    winner: str | None = None

    def all_picks(self) -> set[str]:
        return {c for team_picks in self.picks.values() for c in team_picks.values() if c}

    def all_bans(self) -> set[str]:
        return {c for team_bans in self.bans.values() for c in team_bans if c}

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "picks": {t: dict(p) for t, p in self.picks.items()},
            "bans": {t: list(b) for t, b in self.bans.items()},
            "winner": self.winner,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Game":
        return cls(
            int(d["number"]),
            {t: dict(p) for t, p in d.get("picks", {}).items()},
            {t: list(b) for t, b in d.get("bans", {}).items()},
            d.get("winner"),
        )


@dataclass
class Series:
    best_of: int
    teams: list[Team]  # exactly two teams
    games: list[Game] = field(default_factory=list)  # games already played, in order
    rule: FearlessRule = field(default_factory=FearlessRule)

    def __post_init__(self) -> None:
        if self.best_of not in (1, 3, 5, 7):
            raise ValueError("best_of must be 1, 3, 5 or 7")
        if len(self.teams) != 2:
            raise ValueError("a series needs exactly two teams")
        if self.teams[0].name == self.teams[1].name:
            raise ValueError("the two teams need different names")

    def team(self, name: str) -> Team:
        for t in self.teams:
            if t.name == name:
                return t
        raise KeyError(f"no team named {name!r}")

    def opponent(self, name: str) -> Team:
        self.team(name)
        return next(t for t in self.teams if t.name != name)

    def wins(self, team_name: str) -> int:
        return sum(1 for g in self.games if g.winner == team_name)

    def is_decided(self) -> bool:
        need = self.best_of // 2 + 1
        return any(self.wins(t.name) >= need for t in self.teams)

    def next_game_number(self) -> int:
        return len(self.games) + 1

    def remaining_games(self) -> list[int]:
        """Games that may still be played, assuming the worst case (series goes the distance)."""
        if self.is_decided():
            return []
        return list(range(self.next_game_number(), self.best_of + 1))

    def to_dict(self) -> dict:
        return {
            "best_of": self.best_of,
            "teams": [t.to_dict() for t in self.teams],
            "games": [g.to_dict() for g in self.games],
            "rule": self.rule.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Series":
        return cls(
            int(d["best_of"]),
            [Team.from_dict(t) for t in d["teams"]],
            [Game.from_dict(g) for g in d.get("games", [])],
            FearlessRule.from_dict(d.get("rule", {})),
        )
