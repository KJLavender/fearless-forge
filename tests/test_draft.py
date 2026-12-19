import pytest

from fearless.data import DATA_DIR, series_from_json
from fearless.draft import BAN, BLUE, DRAFT_ORDER, PICK, RED, DraftState


@pytest.fixture
def series():
    return series_from_json((DATA_DIR / "sample_series.json").read_text(encoding="utf-8"))


SKY_PICKS = ["KSante", "MonkeyKing", "Sylas", "Jinx", "Alistar"]
IW_PICKS = ["Sion", "Kindred", "Ahri", "Ashe", "Braum"]
SKY_BANS = ["Gragas", "Nidalee", "Corki", "Lucian", "Zed"]
IW_BANS = ["Viktor", "Caitlyn", "Poppy", "Thresh", "Akali"]


def full_draft(state):
    """Play the demo game 3 with Skyforge on blue."""
    bans = {BLUE: iter(SKY_BANS), RED: iter(IW_BANS)}
    picks = {BLUE: iter(SKY_PICKS), RED: iter(IW_PICKS)}
    for side, action in DRAFT_ORDER:
        state.apply(next((bans if action == BAN else picks)[side]))


def test_order_shape():
    assert len(DRAFT_ORDER) == 20
    assert sum(a == BAN for _, a in DRAFT_ORDER) == 10
    assert sum(s == BLUE for s, _ in DRAFT_ORDER) == 10
    assert DRAFT_ORDER[:6] == ((BLUE, BAN), (RED, BAN)) * 3
    assert DRAFT_ORDER[6:12] == ((BLUE, PICK), (RED, PICK), (RED, PICK), (BLUE, PICK), (BLUE, PICK), (RED, PICK))
    assert DRAFT_ORDER[12:16] == ((RED, BAN), (BLUE, BAN)) * 2
    assert DRAFT_ORDER[16:] == ((RED, PICK), (BLUE, PICK), (BLUE, PICK), (RED, PICK))


def test_full_draft_and_game(series):
    d = DraftState(series, 3, "Skyforge", "Iron Wolves")
    assert d.next_step() == (BLUE, BAN, "Skyforge") and d.phase == "Ban phase 1"
    full_draft(d)
    assert d.is_complete and d.next_step() is None and d.phase == "Done"
    assert d.picks("Skyforge") == SKY_PICKS and d.bans("Iron Wolves") == IW_BANS
    sky = dict(zip(["Ridge", "Wisp", "Halcyon", "Lumen", "Tidewell"], SKY_PICKS))
    iw = dict(zip(["Grimtooth", "Hollow", "Sable", "Kestrel", "Mossback"], IW_PICKS))
    game = d.to_game({"Skyforge": sky, "Iron Wolves": iw}, "Skyforge")
    assert game.number == 3 and game.picks["Iron Wolves"]["Hollow"] == "Kindred"
    assert game.bans["Skyforge"] == SKY_BANS and game.winner == "Skyforge"


def test_checks(series):
    d = DraftState(series, 3, "Iron Wolves", "Skyforge")
    d.apply("Ahri")  # blue ban
    assert d.check("Ahri") == ["Ahri was already banned or picked in this game."]
    d.apply("Rumble")  # a ban may target a Fearless-locked champion
    d.apply("")  # skipped ban is fine
    for c in ("Zed", "Akali", "Lux"):
        d.apply(c)
    assert d.phase == "Pick phase 1"
    assert d.check("") == ["A pick can't be skipped."]
    assert d.check("Ornn") == ["Ornn is locked for Iron Wolves by Fearless."]  # Ornn played in game 1
    with pytest.raises(ValueError, match="locked"):
        d.apply("Ornn")
    d.apply("Gragas")
    assert d.picks("Iron Wolves") == ["Gragas"] and d.bans("Iron Wolves") == ["Ahri", "Akali"]
    assert d.bans("Skyforge") == ["Rumble", "Zed", "Lux"]


def test_undo(series):
    d = DraftState(series, 3, "Skyforge", "Iron Wolves")
    d.apply("Gragas")
    d.apply("Viktor")
    d.undo()
    assert d.steps == ["Gragas"] and d.next_step() == (RED, BAN, "Iron Wolves")
    d.undo()
    d.undo()  # no-op when empty
    assert d.steps == []


def test_remaining_bans(series):
    d = DraftState(series, 3, "Skyforge", "Iron Wolves")
    assert d.remaining_bans("Skyforge") == 3 and d.remaining_bans("Iron Wolves") == 3
    assert d.remaining_bans("Skyforge", phase_only=False) == 5
    d.apply("Gragas")
    assert d.remaining_bans("Skyforge") == 2 and d.remaining_bans("Iron Wolves") == 3
    for c in ("Viktor", "Nidalee", "Caitlyn", "Corki", "Poppy"):
        d.apply(c)
    # In pick phase 1 the next window is ban phase 2: 2 bans each.
    assert d.remaining_bans("Skyforge") == 2 and d.remaining_bans("Iron Wolves") == 2
    for c in ("KSante", "Sion", "Ahri", "MonkeyKing", "Sylas", "Ashe", "Thresh"):
        d.apply(c)
    assert d.phase == "Ban phase 2"
    assert d.remaining_bans("Iron Wolves") == 1 and d.remaining_bans("Skyforge") == 2


def test_to_game_errors(series):
    d = DraftState(series, 3, "Skyforge", "Iron Wolves")
    with pytest.raises(ValueError, match="not complete"):
        d.to_game({}, None)
    full_draft(d)
    sky = dict(zip(["Ridge", "Wisp", "Halcyon", "Lumen", "Tidewell"], SKY_PICKS))
    iw = dict(zip(["Grimtooth", "Hollow", "Sable", "Kestrel", "Mossback"], IW_PICKS))
    with pytest.raises(ValueError, match="each Iron Wolves player"):
        d.to_game({"Skyforge": sky, "Iron Wolves": {"Grimtooth": "Sion"}}, None)
    wrong = dict(iw, Hollow="Vi")
    with pytest.raises(ValueError, match="exactly its five picks"):
        d.to_game({"Skyforge": sky, "Iron Wolves": wrong}, None)
    with pytest.raises(ValueError, match="winner"):
        d.to_game({"Skyforge": sky, "Iron Wolves": iw}, "Nova")


def test_constructor_validation(series):
    with pytest.raises(ValueError, match="two teams"):
        DraftState(series, 3, "Skyforge", "Skyforge")
    with pytest.raises(ValueError, match="can still be played"):
        DraftState(series, 1, "Skyforge", "Iron Wolves")
