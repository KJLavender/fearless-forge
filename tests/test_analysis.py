from conftest import make_series, make_team
from fearless.analysis import exhaustion_warnings, how_to_deny, key_picks, pressure_targets
from fearless.feasibility import check_team
from fearless.models import Mode


def teams():
    blue = make_team("Blue", {
        "top": ["Jayce", "Gnar", "Aatrox", "Jax"],
        "mid": ["Ahri", "Syndra", "Azir", "Orianna"],
    })
    # Red top and mid both rely on Yone; mid's pool is thin.
    red = make_team("Red", {
        "rtop": ["Yone", "Renekton", "Ksante", "Rumble"],
        "rmid": ["Yone", "Taliyah", "Sylas"],
    })
    return blue, red


def test_bottleneck_is_the_flex_champion_on_the_thin_pool():
    s = make_series(teams(), best_of=3)
    targets = pressure_targets(s, "Red")
    assert targets[0].champion == "Yone"
    assert targets[0].players == ["rmid", "rtop"]
    assert "flex pick" in targets[0].explanation
    # Removing Yone leaves rmid with 2 champions for 3 games.
    assert targets[0].new_holes == 1
    assert "no longer fill 1 more slot with" in targets[0].explanation


def test_we_can_play_flag():
    blue, red = teams()
    blue.players[0].pool["Yone"] = "main"
    s = make_series((blue, red), best_of=3)
    top = pressure_targets(s, "Red")[0]
    assert top.champion == "Yone" and top.we_can_play


def test_pressure_targets_empty_when_series_over():
    s = make_series(teams(), best_of=1)
    s.games = []
    assert pressure_targets(s, "Red")  # bo1 still has a game
    from conftest import game
    s.games = [game(1, {}, {}, winner="Red")]
    assert pressure_targets(s, "Red") == []


def test_warnings_levels():
    s = make_series(teams(), best_of=3)
    r = check_team(s, "Red")
    warnings = exhaustion_warnings(r)
    levels = [w.level for w in warnings]
    assert levels == sorted(levels, key=["danger", "warning", "watch"].index)
    # Red is feasible alone (Yone can go to one player), but rmid has no spare: 3 champs for 3 games.
    assert r.deficit == 0
    assert any(w.player == "rmid" and w.level == "warning" for w in warnings)
    assert any(w.player == "rtop" and w.level == "watch" for w in warnings)


def test_shortfall_produces_danger():
    blue = make_team("Blue", {"top": ["Jayce", "Gnar"]})
    red = make_team("Red", {"rtop": ["Ksante"]})
    s = make_series((blue, red), best_of=3)
    warnings = exhaustion_warnings(check_team(s, "Blue"))
    assert warnings[0].level == "danger"
    assert any("Can't finish" in w.message for w in warnings)


def test_worst_case_warning_mentions_contested():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton", "Ksante"]})
    s = make_series((blue, red), best_of=3)
    warnings = exhaustion_warnings(check_team(s, "Blue"), namer=str.upper, opponent="Red")
    assert any("If Red picks AATROX first" in w.message for w in warnings)


def test_how_to_deny_depends_on_rule():
    assert "pick it" in how_to_deny(make_series(teams()))
    assert "only bans" in how_to_deny(make_series(teams(), mode=Mode.SOFT))


def test_namer_is_used_in_explanations():
    blue = make_team("Blue", {"top": ["MonkeyKing"]})
    red = make_team("Red", {"rtop": ["Ksante"]})
    s = make_series((blue, red), best_of=3)
    msg = exhaustion_warnings(check_team(s, "Blue"), namer=lambda c: {"MonkeyKing": "Wukong"}.get(c, c))[0].message
    assert "Wukong" in msg and "MonkeyKing" not in msg


def test_opponent_view_turns_risk_into_chance():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton", "Ksante"]})
    s = make_series((blue, red), best_of=3)
    msgs = [w.message for w in exhaustion_warnings(check_team(s, "Blue"), as_opponent=True)]
    assert any(m.startswith("Chance for you: if you pick Aatrox") for m in msgs)


def test_key_picks_protect_us_and_hurt_them():
    # Both tops have exactly three champions and share Aatrox: whoever takes it hurts the other.
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton", "Ksante"]})
    s = make_series((blue, red), best_of=3)
    assert key_picks(s, "Blue") == ["Aatrox"]
    assert key_picks(make_series((blue, red), best_of=3, mode=Mode.SOFT), "Blue") == []
