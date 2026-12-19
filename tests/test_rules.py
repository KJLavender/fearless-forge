import pytest

from conftest import game, make_series
from fearless.models import Mode, Series
from fearless.rules import locked_for, used_by, validate_game


def g1():
    return game(1, {"b_top": "Aatrox", "b_mid": "Ahri"}, {"r_top": "Renekton", "r_mid": "Orianna"},
                blue_bans=["Jax"], red_bans=["Syndra"], winner="Blue")


def test_hard_fearless_locks_picks_for_both_teams(two_teams):
    s = make_series(two_teams, games=[g1()])
    expected = {"Aatrox", "Ahri", "Renekton", "Orianna"}
    assert locked_for(s, "Blue", 2) == expected
    assert locked_for(s, "Red", 2) == expected


def test_soft_fearless_only_locks_own_picks(two_teams):
    s = make_series(two_teams, mode=Mode.SOFT, games=[g1()])
    assert locked_for(s, "Blue", 2) == {"Aatrox", "Ahri"}
    assert locked_for(s, "Red", 2) == {"Renekton", "Orianna"}


def test_bans_never_carry_over(two_teams):
    s = make_series(two_teams, games=[g1()])
    assert "Jax" not in locked_for(s, "Blue", 2)
    assert "Syndra" not in locked_for(s, "Red", 2)


def test_off_mode_locks_nothing(two_teams):
    s = make_series(two_teams, mode=Mode.OFF, games=[g1()])
    assert locked_for(s, "Blue", 2) == set()


def test_game_one_has_nothing_locked(two_teams):
    s = make_series(two_teams, games=[g1()])
    assert locked_for(s, "Blue", 1) == set()


def test_final_game_reset(two_teams):
    s = make_series(two_teams, best_of=3, reset=True, games=[g1()])
    assert locked_for(s, "Blue", 2)  # game 2 is not the final game
    assert locked_for(s, "Blue", 3) == set()


def test_used_by_is_per_team(two_teams):
    s = make_series(two_teams, games=[g1()])
    assert used_by(s, "Blue") == {"Aatrox", "Ahri"}
    assert used_by(s, "Red", before_game=1) == set()


def test_validate_catches_locked_banned_and_duplicate(two_teams):
    s = make_series(two_teams, games=[g1()])
    bad = game(2, {"b_top": "Renekton", "b_mid": "Taliyah"}, {"r_top": "Gnar", "r_mid": "Taliyah"},
               blue_bans=["Gnar", "Gnar"])
    problems = validate_game(s, bad)
    text = " | ".join(problems)
    assert "Renekton is locked" in text
    assert "Gnar is banned" in text
    assert "Taliyah was already picked" in text
    assert "banned Gnar more than once" in text
    assert len(problems) == 4


def test_validate_accepts_clean_game(two_teams):
    s = make_series(two_teams, games=[g1()])
    ok = game(2, {"b_top": "Gnar", "b_mid": "Syndra"}, {"r_top": "Ksante", "r_mid": "Taliyah"})
    assert validate_game(s, ok, known_champions={"Gnar", "Syndra", "Ksante", "Taliyah"}) == []


def test_validate_unknown_champion(two_teams):
    s = make_series(two_teams)
    g = game(1, {"b_top": "Gnarr"}, {})
    assert any("unknown champion" in p for p in validate_game(s, g, known_champions={"Gnar"}))


def test_series_bookkeeping(two_teams):
    s = make_series(two_teams, best_of=3, games=[g1()])
    assert s.remaining_games() == [2, 3]
    s.games.append(game(2, {}, {}, winner="Blue"))
    assert s.is_decided() and s.remaining_games() == []


def test_series_roundtrip(two_teams):
    s = make_series(two_teams, mode=Mode.SOFT, reset=True, games=[g1()])
    again = Series.from_dict(s.to_dict())
    assert again.to_dict() == s.to_dict()


def test_series_validation(two_teams):
    with pytest.raises(ValueError):
        make_series(two_teams, best_of=4)
    with pytest.raises(ValueError):
        make_series([two_teams[0], two_teams[0]])


def test_validate_ban_limits(two_teams):
    s = make_series(two_teams)
    both = game(1, {}, {}, blue_bans=["Gnar"], red_bans=["Gnar"])
    assert any("Gnar was banned by both teams" in p for p in validate_game(s, both))
    too_many = game(1, {}, {}, blue_bans=["A", "B", "C", "D", "E", "F"])
    assert any("6 bans" in p and "limit is 5" in p for p in validate_game(s, too_many))
    assert validate_game(s, game(1, {}, {}, blue_bans=["A", "B"], red_bans=["C", "D"])) == []
