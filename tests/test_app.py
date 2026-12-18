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


def test_planner_flags_game_five_problem():
    at = run_app()
    at.selectbox(key="plan|Skyforge|Halcyon|3").set_value("Jayce")
    at.run()
    assert not at.exception
    errors = " ".join(e.value for e in at.error)
    assert "Can't finish the series" in errors
    text = all_text(at)
    assert "Ridge (games 3, 4, 5) need 3 picks" in text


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
    assert "only bans work" in " ".join(c.value for c in at.caption)
