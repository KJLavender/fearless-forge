"""Smoke tests for the Streamlit UI using Streamlit's AppTest runner."""

from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
AppTest = st_testing.AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def run_app() -> "AppTest":
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def all_text(at) -> str:
    parts = [m.value for m in at.markdown] + [e.value for e in at.error] + [w.value for w in at.warning]
    parts += [s.value for s in at.success] + [i.value for i in at.info]
    return "\n".join(str(p) for p in parts)


def test_app_loads_demo_series():
    at = run_app()
    text = all_text(at)
    assert "Best of 5" in text
    assert "Skyforge" in text and "Iron Wolves" in text
    # Overview shows the K'Sante risk for Skyforge and pressure targets list Gragas first.
    assert "If Iron Wolves picks K'Sante first" in text
    assert "Gragas" in text
    assert "Chance for you: if you pick Wukong" in text
    assert "Key pick: K'Sante" in text
    # Ban-outs: Hollow can be banned out with 3 bans; Ridge is the same risk for us.
    assert "Ban out Hollow" in text
    assert "Chance for you in game 3: ban Gragas, Wukong, Nidalee (3 bans)" in text
    assert "Ridge has only 3 usable champions for game 3" in text
    assert "Ridge** can be banned out in game 3 with 3 bans" in text
    assert "banning K'Sante early" not in text and "or banning" not in text
    # Targets carry evidence from the demo history.
    assert "History: their top picked it in 1 of 3 series (in game 4)" in text


def test_double_ban_is_rejected():
    at = run_app()
    at.multiselect(key="ban|3|Skyforge").set_value(["Ornn"])
    at.multiselect(key="ban|3|Iron Wolves").set_value(["Ornn"])
    at.button[[b.label for b in at.button].index("Save game")].click()
    at.run()
    assert not at.exception
    assert any("Ornn was banned by both teams" in e.value for e in at.error)


def test_planner_flags_game_five_problem():
    at = run_app()
    at.selectbox(key="plan|Skyforge|Halcyon|3").set_value("Jayce")
    at.run()
    assert not at.exception
    errors = " ".join(e.value for e in at.error)
    assert "Can't finish the series" in errors
    text = all_text(at)
    assert "Ridge (games 3, 4, 5) needs 3 picks, but only 2 usable champions are left" in text


def test_fill_suggestion_and_clear():
    at = run_app()
    at.button[[b.label for b in at.button].index("Fill empty cells with this suggestion")].click()
    at.run()
    assert not at.exception
    assert at.selectbox(key="plan|Skyforge|Ridge|3").value is not None
    at.button[[b.label for b in at.button].index("Clear plan")].click()
    at.run()
    assert at.selectbox(key="plan|Skyforge|Ridge|3").value is None


def test_enter_game_three_locks_champions():
    at = run_app()
    picks = {
        "Skyforge": {"Ridge": "KSante", "Wisp": "MonkeyKing", "Halcyon": "Sylas", "Lumen": "Jinx", "Tidewell": "Alistar"},
        "Iron Wolves": {"Grimtooth": "Gragas", "Hollow": "Nidalee", "Sable": "Ahri", "Kestrel": "Ashe",
                        "Mossback": "Braum"},
    }
    for team, ps in picks.items():
        for player, champ in ps.items():
            at.selectbox(key=f"pick|3|{team}|{player}").set_value(champ)
    at.radio(key="winner|3").set_value("Skyforge")
    at.button[[b.label for b in at.button].index("Save game")].click()
    at.run()
    assert not at.exception
    series = at.session_state["series"]
    assert len(series.games) == 3 and series.wins("Skyforge") == 2
    # Under Hard Fearless, K'Sante can no longer be picked in game 4 by either team.
    options = at.selectbox(key="pick|4|Iron Wolves|Grimtooth").options
    assert "K'Sante" not in options and "Sion" in options


def test_invalid_game_is_rejected():
    at = run_app()
    at.selectbox(key="pick|3|Skyforge|Ridge").set_value("Jayce")
    at.radio(key="winner|3").set_value("Skyforge")
    at.button[[b.label for b in at.button].index("Save game")].click()
    at.run()
    assert not at.exception
    assert any("Missing picks" in e.value for e in at.error)
    assert len(at.session_state["series"].games) == 2


def test_soft_rule_switch():
    at = run_app()
    from fearless.models import Mode
    at.sidebar.radio[0].set_value(Mode.SOFT)
    at.run()
    assert not at.exception
    assert "Soft Fearless" in all_text(at)
    assert at.session_state["series"].rule.mode is Mode.SOFT
    assert "picks don't lock anything for them" in " ".join(c.value for c in at.caption)


def test_loading_series_with_other_team_names():
    from fearless.models import Series
    from conftest import make_team
    at = run_app()
    at.selectbox(key="us").set_value("Iron Wolves")
    at.run()
    assert not at.exception
    at.session_state["series"] = Series(3, [make_team("Alpha", {"a": ["Aatrox", "Gnar", "Jax"]}),
                                            make_team("Beta", {"b": ["Ahri", "Azir", "Syndra"]})])
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key="us").value in ("Alpha", "Beta")


def test_setup_apply_changes_best_of():
    at = run_app()
    at.radio[[r.label for r in at.radio].index("Format")].set_value(3)
    at.button[[b.label for b in at.button].index("Apply changes")].click()
    at.run()
    assert not at.exception, at.exception
    s = at.session_state["series"]
    assert s.best_of == 3 and len(s.games) == 2  # games kept, pools unchanged
    assert s.remaining_games() == [3]


def test_scouting_tab_shows_tendencies_and_merges_pools():
    at = run_app()
    text = all_text(at)
    assert "Iron Wolves bans Jayce in the first ban phase in 11 of 12 games (92%)." in text
    assert "Gragas is their late-series flex pick" in text
    assert "12 games in 3 series" in text
    label = "Add history champions to the Iron Wolves pools"
    at.button[[b.label for b in at.button].index(label)].click()
    at.run()
    assert not at.exception
    assert any("already had every champion" in s.value or "Added to the pools" in s.value for s in at.success)


def click(at, label):
    at.button[[b.label for b in at.button].index(label)].click()
    at.run()
    assert not at.exception, at.exception


def test_live_draft_ban_out_and_save():
    at = run_app()
    text = all_text(at)
    assert "Ban Gragas, Nidalee, Wukong (3 bans) and Hollow has nothing from their pool left in this game." in text
    at.selectbox(key="live_champ_0").set_value("Gragas")
    at.run()
    click(at, "Lock in")
    assert at.session_state["live"]["steps"] == ["Gragas"]
    assert "Ban Nidalee, Wukong (2 bans) and Hollow has nothing" in all_text(at)
    click(at, "Undo last step")
    assert at.session_state["live"]["steps"] == []


def test_live_draft_pick_assigns_player_and_saves_game():
    at = run_app()
    bans = ["Gragas", "Viktor", "Nidalee", "Caitlyn", "Corki", "Poppy"]
    at.session_state["live"] = {"game": 3, "blue": "Skyforge", "red": "Iron Wolves",
                                "steps": list(bans), "players": [None] * 6}
    at.run()
    at.selectbox(key="live_champ_6").set_value("MonkeyKing")
    at.run()
    assert at.selectbox(key="live_player_6_MonkeyKing").value == "Wisp"  # guessed from the pools
    click(at, "Lock in")
    text = all_text(at)
    assert "Hollow has nothing from their pool left in this game." in text
    # Finish the draft and save it.
    rest = ["Sion", "Kindred", "KSante", "Sylas", "Ahri", "Lucian", "Zed", "Akali", "Zyra",
            "Ashe", "Jinx", "Alistar", "Braum"]
    owners = {"Sion": "Grimtooth", "Kindred": "Hollow", "KSante": "Ridge", "Sylas": "Halcyon", "Ahri": "Sable",
              "Ashe": "Kestrel", "Jinx": "Lumen", "Alistar": "Tidewell", "Braum": "Mossback"}
    live = at.session_state["live"]
    live["steps"] += rest
    live["players"] += [owners.get(c) for c in rest]
    at.run()
    assert "Draft complete" in all_text(at)
    at.radio(key="live_winner_3").set_value("Skyforge")
    at.run()
    click(at, "Save to the draft log")
    series = at.session_state["series"]
    assert len(series.games) == 3 and series.games[-1].picks["Iron Wolves"]["Hollow"] == "Kindred"
    assert series.games[-1].bans["Skyforge"] == ["Gragas", "Nidalee", "Corki", "Zed", "Zyra"]


def test_live_draft_red_side_soft_rule_and_reset_game():
    from fearless.models import FearlessRule, Mode
    at = run_app()
    at.radio(key="live_side").set_value("Red")
    at.run()
    assert not at.exception
    assert at.session_state["live"]["blue"] == "Iron Wolves"
    assert "next: **Iron Wolves ban**" in all_text(at)
    at.session_state["series"].rule = FearlessRule(Mode.SOFT, True)
    at.run()
    assert not at.exception
    # Soft Fearless: no key picks, our risk is only bans; the app still renders advice.
    assert "Key pick" not in " ".join(m.value for m in at.markdown if "Advice" in m.value)
