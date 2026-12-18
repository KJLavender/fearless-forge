import pytest

from fearless.data import (
    PoolImportError,
    load_champions,
    read_pools_csv,
    series_from_json,
    series_to_json,
    write_pools_csv,
    DATA_DIR,
)
from fearless.feasibility import check_team


@pytest.fixture(scope="module")
def db():
    return load_champions()


def test_champion_file_is_complete(db):
    assert len(db) > 150
    assert db.resolve("Wukong") == "MonkeyKing"
    assert db.resolve("kai'sa") == "Kaisa"
    assert db.resolve("Nunu") == "Nunu"
    assert db.resolve("not a champ") is None
    assert db.icon_url("Ahri").endswith("/img/champion/Ahri.png")


def test_sample_pools_load(db):
    teams = read_pools_csv((DATA_DIR / "sample_pools.csv").read_text(encoding="utf-8"), db)
    assert [t.name for t in teams] == ["Skyforge", "Iron Wolves"]
    assert all(len(t.players) == 5 for t in teams)
    assert teams[1].player("Hollow").pool["Nidalee"] == "practice"


def test_csv_roundtrip(db):
    teams = read_pools_csv((DATA_DIR / "sample_pools.csv").read_text(encoding="utf-8"), db)
    again = read_pools_csv(write_pools_csv(teams), db)
    assert [t.to_dict() for t in again] == [t.to_dict() for t in teams]


def test_csv_errors_are_collected(db):
    text = "team,player,role,champion,tier\nA,p1,Top,Aatrox,main\nA,p1,Mid,Ahri,main\nB,p2,Lane,Ahri,main\nB,p3,Top,Nope,main\nB,p4,Top,Gnar,super\n"
    with pytest.raises(PoolImportError) as exc:
        read_pools_csv(text, db)
    msg = str(exc.value)
    assert "both Top and Mid" in msg and "unknown role" in msg and "unknown champion 'Nope'" in msg
    assert "unknown tier" in msg


def test_csv_needs_columns_and_two_teams(db):
    with pytest.raises(PoolImportError, match="Missing column"):
        read_pools_csv("team,player\nA,b\n", db)
    with pytest.raises(PoolImportError, match="exactly 2 teams"):
        read_pools_csv("team,player,role,champion\nA,p,Top,Aatrox\n", db)


def test_csv_tier_is_optional_and_bom_is_ok(db):
    text = "﻿team,player,role,champion\nA,p,top,aatrox\nB,q,Mid,ahri\n"
    teams = read_pools_csv(text, db)
    assert teams[0].players[0].pool == {"Aatrox": "main"} and teams[0].players[0].role == "Top"


def test_sample_series_tells_the_demo_story(db):
    s = series_from_json((DATA_DIR / "sample_series.json").read_text(encoding="utf-8"))
    assert series_from_json(series_to_json(s)).to_dict() == s.to_dict()
    assert s.remaining_games() == [3, 4, 5]
    ours = check_team(s, "Skyforge")
    assert ours.status == "at_risk" and "KSante" in ours.breakers
    assert check_team(s, "Iron Wolves").status == "at_risk"
