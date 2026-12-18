import pytest

from fearless.models import FearlessRule, Game, Mode, Player, Series, Team


def make_team(name: str, pools: dict[str, list[str]]) -> Team:
    roles = ["Top", "Jungle", "Mid", "Bot", "Support"]
    players = [
        Player(pname, roles[i % 5], {c: "main" for c in champs})
        for i, (pname, champs) in enumerate(pools.items())
    ]
    return Team(name, players)


@pytest.fixture
def two_teams() -> tuple[Team, Team]:
    blue = make_team("Blue", {"b_top": ["Aatrox", "Gnar", "Jax"], "b_mid": ["Ahri", "Syndra", "Azir"]})
    red = make_team("Red", {"r_top": ["Aatrox", "Renekton", "Ksante"], "r_mid": ["Ahri", "Orianna", "Taliyah"]})
    return blue, red


def make_series(teams, best_of=5, mode=Mode.HARD, reset=False, games=None) -> Series:
    return Series(best_of, list(teams), games or [], FearlessRule(mode, reset))


def game(number, blue_picks, red_picks, blue_bans=(), red_bans=(), winner=None) -> Game:
    return Game(number, {"Blue": dict(blue_picks), "Red": dict(red_picks)},
                {"Blue": list(blue_bans), "Red": list(red_bans)}, winner)
