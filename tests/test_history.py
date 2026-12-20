import csv
import io

import pytest

from conftest import make_team
from fearless.data import PoolImportError, load_champions, series_from_json
from fearless.history import (
    evidence,
    insights,
    merge_pools,
    pools_from_history,
    read_history_csv,
    series_to_history,
    tendencies,
    write_history_csv,
)
from fearless.data import DATA_DIR

HEADER = "date,series,game,team,opponent,side,result,top,jungle,mid,bot,support,bans\n"


@pytest.fixture(scope="module")
def db():
    return load_champions()


def rows(*lines):
    return HEADER + "\n".join(lines) + "\n"


@pytest.fixture
def sample_series():
    return series_from_json((DATA_DIR / "sample_series.json").read_text(encoding="utf-8"))


def test_series_to_history_exports_each_team_game(sample_series):
    history = series_to_history(sample_series, "S1")

    assert len(history) == 4
    by_team_game = {(game.team, game.game): game for game in history}
    expected = {
        ("Skyforge", 1): (
            "Iron Wolves",
            {"Top": "Rumble", "Jungle": "Vi", "Mid": "Taliyah", "Bot": "Kaisa", "Support": "Rakan"},
            ["Corki", "Ashe", "Leona", "LeeSin", "Kalista"],
            True,
        ),
        ("Iron Wolves", 1): (
            "Skyforge",
            {"Top": "Ornn", "Jungle": "Sejuani", "Mid": "Azir", "Bot": "Varus", "Support": "Rell"},
            ["Yone", "Jayce", "Xayah", "Maokai", "Ezreal"],
            False,
        ),
        ("Skyforge", 2): (
            "Iron Wolves",
            {"Top": "Gnar", "Jungle": "XinZhao", "Mid": "Yone", "Bot": "Ezreal", "Support": "Nautilus"},
            ["Syndra", "Gragas", "Sivir", "Thresh", "KSante"],
            False,
        ),
        ("Iron Wolves", 2): (
            "Skyforge",
            {"Top": "Renekton", "Jungle": "LeeSin", "Mid": "Orianna", "Bot": "Kalista", "Support": "Leona"},
            ["Jayce", "Xayah", "Viego", "Braum", "Rakan"],
            True,
        ),
    }
    for key, (opponent, picks, bans, won) in expected.items():
        game = by_team_game[key]
        assert game.team == key[0]
        assert game.opponent == opponent
        assert game.series == "S1"
        assert game.date == ""
        assert game.side == ""
        assert game.picks == picks
        assert game.bans == bans
        assert game.won is won


def test_series_history_csv_round_trip(sample_series, db):
    history = series_to_history(sample_series, "S1", "2026-01-02")

    assert read_history_csv(write_history_csv(history, db.name), db) == history


def test_series_history_without_winner_writes_empty_result(sample_series, db):
    sample_series.games[0].winner = None
    history = series_to_history(sample_series, "S1")

    exported = write_history_csv(history, db.name)
    rows_by_game = list(csv.DictReader(io.StringIO(exported)))
    assert [row["result"] for row in rows_by_game if row["game"] == "1"] == ["", ""]


def test_reads_names_and_bans_in_order(db):
    h = read_history_csv(rows("2026-01-01,S1,1,Blue,Red,blue,win,K'Sante,Wukong,Ahri,Kai'Sa,Rell,Jayce;yone;Xayah"), db)
    g = h[0]
    assert g.picks["Top"] == "KSante" and g.picks["Jungle"] == "MonkeyKing" and g.picks["Bot"] == "Kaisa"
    assert g.bans == ["Jayce", "Yone", "Xayah"]
    assert g.won is True and g.side == "blue" and g.game == 1


def test_errors_are_collected(db):
    text = rows(
        "x,S1,one,Blue,Red,blue,win,Ornn,,,,,",
        "x,S1,1,Blue,Red,green,win,Ornn,,,,,",
        "x,S1,2,Blue,Red,blue,draw,Ornn,,,,,",
        "x,S1,3,Blue,Red,blue,win,Notachamp,,,,,Alsofake",
        "x,S1,4,Blue,Red,blue,win,Ornn,,,,,",
        "x,S1,4,Blue,Red,blue,win,Ornn,,,,,",
    )
    with pytest.raises(PoolImportError) as exc:
        read_history_csv(text, db)
    msg = str(exc.value)
    for part in ("game must be a number", "side must be blue or red", "result must be win or loss",
                 "unknown champion 'Notachamp'", "unknown banned champion 'Alsofake'", "listed twice"):
        assert part in msg


def test_missing_columns(db):
    with pytest.raises(PoolImportError, match="Missing column"):
        read_history_csv("team,game\nBlue,1\n", db)


def test_series_habits_and_late_fallbacks(db):
    text = rows(
        "d,S1,1,Blue,Red,blue,win,Ornn,Sejuani,Azir,Varus,Rell,Jayce;Yone;Xayah",
        "d,S1,2,Blue,Red,red,loss,Gnar,Vi,Ahri,Ashe,Leona,Jayce;Yone;Corki",
        "d,S1,3,Blue,Red,blue,win,Gragas,Nidalee,Syndra,Jinx,Braum,Jayce;Xayah;Corki",
        "d,S2,1,Blue,Green,red,win,Ornn,Sejuani,Orianna,Varus,Rell,Jayce;Yone;Lucian",
        "d,S2,2,Blue,Green,blue,win,Gnar,Vi,Azir,Ashe,Leona,Yone;Xayah;Lucian",
        "d,S2,3,Blue,Green,red,loss,Sion,Gragas,Ahri,Kalista,Nautilus,Jayce;Corki;Lucian",
    )
    t = tendencies(read_history_csv(text, db), "Blue")
    assert (t.games, t.series, t.wins) == (6, 2, 4)
    assert t.games_by_number == {1: 2, 2: 2, 3: 2}
    jungle = {x.champion: (x.count, x.of) for x in t.series_picks_by_role["Jungle"]}
    assert jungle["Sejuani"] == (2, 2)
    assert t.pick_games[("Jungle", "Sejuani")] == [1, 1]
    assert t.first_phase_bans[0].champion == "Jayce" and t.first_phase_bans[0].count == 5
    assert t.late_only["Top"] == ["Gragas", "Sion"]
    assert t.late_only["Jungle"] == ["Gragas", "Nidalee"]

    lines = insights(t)
    assert "Blue bans Jayce in the first ban phase in 5 of 6 games (83%)." in lines
    assert any(l.startswith("Their jungle picks Sejuani in 2 of 2 series, in game 1 every time.") for l in lines)
    assert any(l.startswith("From game 3 on, their top falls back on Gragas, Sion") for l in lines)
    assert "Gragas is their late-series flex pick: played top and jungle, only in games 3 and later." in lines


def test_insights_empty_for_unknown_team(db):
    t = tendencies([], "Nobody")
    assert t.games == 0 and insights(t) == []


def test_pools_from_history_and_merge(db):
    text = rows(
        "d,S1,1,Blue,Red,blue,win,Ornn,,,,,",
        "d,S2,1,Blue,Red,blue,win,Ornn,,,,,",
        "d,S3,1,Blue,Red,blue,win,Ornn,,,,,",
        "d,S3,2,Blue,Red,blue,win,Gnar,,,,,",
        "d,S4,1,Blue,Red,blue,win,Gnar,,,,,",
        "d,S4,2,Blue,Red,blue,win,Sion,,,,,",
    )
    pools = pools_from_history(read_history_csv(text, db), "Blue")
    assert pools == {"Top": {"Gnar": "ok", "Ornn": "main", "Sion": "practice"}}
    team = make_team("Blue", {"top": ["Ornn"], "jg": ["Vi"]})
    team.players[0].pool["Ornn"] = "practice"
    changes = merge_pools(team, pools)
    assert team.players[0].pool == {"Ornn": "main", "Gnar": "ok", "Sion": "practice"}
    assert changes == ["top: added Gnar, Sion"]
    assert team.players[1].pool == {"Vi": "main"}  # other roles untouched


def test_demo_history_tells_the_same_story_as_the_demo_series(db):
    h = read_history_csv((DATA_DIR / "sample_history.csv").read_text(encoding="utf-8"), db)
    t = tendencies(h, "Iron Wolves")
    lines = insights(t, db.name)
    assert t.games == 12 and t.series == 3
    assert "Iron Wolves bans Jayce in the first ban phase in 11 of 12 games (92%)." in lines
    assert t.late_only["Jungle"] == ["Gragas", "MonkeyKing", "Nidalee"]
    assert any("Gragas is their late-series flex pick" in l for l in lines)


def test_evidence_line(db):
    h = read_history_csv((DATA_DIR / "sample_history.csv").read_text(encoding="utf-8"), db)
    t = tendencies(h, "Iron Wolves")
    assert evidence(t, "Sejuani") == "their jungle picked it in 3 of 3 series (in game 1 every time)"
    assert evidence(t, "Gragas") == ("their top picked it in 1 of 3 series (in game 4); "
                                     "their jungle picked it in 2 of 3 series (in games 3, 4)")
    assert evidence(t, "Jayce") == "they ban it first phase in 11 of 12 games"
    assert evidence(t, "Teemo") is None
