import pytest

from fearless.data import DATA_DIR, load_champions, series_from_json
from fearless.history import read_history_csv, tendencies
from fearless.live import live_advice


@pytest.fixture
def series():
    return series_from_json((DATA_DIR / "sample_series.json").read_text(encoding="utf-8"))


def texts(advice, level=None):
    return [a.text for a in advice if level is None or a.level == level]


def test_start_of_game_three(series):
    advice = live_advice(series, "Skyforge", 3, bans=set(), picks={}, next_action=("Skyforge", "ban"),
                         bans_left={"Skyforge": 3, "Iron Wolves": 3})
    do = texts(advice, "do")
    assert "Ban Gragas, MonkeyKing, Nidalee (3 bans) and Hollow has nothing from their pool left in this game." in do
    assert any(t.startswith("Iron Wolves can ban out Ridge with 3 bans") for t in texts(advice, "warn"))
    # It's our ban, not our pick: the key pick is mentioned but not as the thing to do now.
    assert any(t.startswith("Key pick KSante is still open") for t in texts(advice, "info"))


def test_fewer_bans_needed_once_some_are_gone(series):
    advice = live_advice(series, "Skyforge", 3, bans={"Gragas"}, picks={}, next_action=("Skyforge", "ban"),
                         bans_left={"Skyforge": 2, "Iron Wolves": 3})
    assert "Ban MonkeyKing, Nidalee (2 bans) and Hollow has nothing from their pool left in this game." in texts(advice)


def test_ban_out_plus_deny_pick_breaks_their_series(series):
    advice = live_advice(series, "Skyforge", 3, bans={"Gragas", "Nidalee"},
                         picks={"Skyforge": {"Wisp": "MonkeyKing"}}, next_action=("Iron Wolves", "pick"),
                         bans_left={"Skyforge": 0, "Iron Wolves": 0})
    assert "Hollow has nothing from their pool left in this game." in texts(advice, "info")
    assert any(t.startswith("Iron Wolves can no longer finish the series on pool champions.") for t in texts(advice, "do"))


def test_enemy_takes_our_breaker(series):
    advice = live_advice(series, "Skyforge", 3, bans=set(), picks={"Iron Wolves": {"Grimtooth": "KSante"}},
                         next_action=("Skyforge", "pick"), bans_left={"Skyforge": 0, "Iron Wolves": 0})
    danger = texts(advice, "danger")
    assert danger and danger[0].startswith("With the picks so far, Skyforge can't finish the series")
    assert "Ridge (games 3, 4, 5) needs 3 picks" in danger[0]
    assert advice[0].level == "danger"


def test_key_pick_is_the_move_on_our_pick(series):
    advice = live_advice(series, "Skyforge", 3, bans=set(), picks={}, next_action=("Skyforge", "pick"),
                         bans_left={"Skyforge": 0, "Iron Wolves": 0})
    assert any(t.startswith("Key pick KSante is still open: take it for Ridge") for t in texts(advice, "do"))


def test_history_shows_likely_picks_still_open(series):
    db = load_champions()
    h = read_history_csv((DATA_DIR / "sample_history.csv").read_text(encoding="utf-8"), db)
    t = tendencies(h, "Iron Wolves")
    advice = live_advice(series, "Skyforge", 3, bans=set(), picks={}, next_action=("Skyforge", "ban"),
                         bans_left={"Skyforge": 3, "Iron Wolves": 3}, history=t, namer=db.name)
    line = next(x for x in texts(advice, "info") if x.startswith("In game 3 of past series"))
    # Champions already locked in this series (e.g. Renekton, Orianna) are left out.
    assert "Gragas (1 of 3)" in line and "Renekton" not in line and "Orianna" not in line


def test_off_pool_warning_for_us(series):
    advice = live_advice(series, "Skyforge", 3, bans={"Aatrox", "Jayce", "KSante"}, picks={},
                         next_action=("Skyforge", "pick"), bans_left={"Skyforge": 0, "Iron Wolves": 0})
    assert "Ridge has no pool champion left in this game: plan an off-pool pick for them." in texts(advice, "danger")
