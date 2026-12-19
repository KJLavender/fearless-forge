from conftest import make_series, make_team
from conftest import game
from fearless.analysis import ban_outs, exhaustion_warnings, how_to_deny, key_picks, pressure_targets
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
    hard = how_to_deny(make_series(teams()))
    assert "pick it yourself" in hard and "one game" in hard
    assert "don't lock anything" in how_to_deny(make_series(teams(), mode=Mode.SOFT))
    assert "nothing carries over" in how_to_deny(make_series(teams(), mode=Mode.OFF))


def test_breaker_advice_says_pick_not_ban():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton", "Ksante"]})
    s = make_series((blue, red), best_of=3)
    msg = next(w.message for w in exhaustion_warnings(check_team(s, "Blue"), opponent="Red") if "Aatrox" in w.message)
    assert "Pick Aatrox yourself" in msg and "only keeps it out of one game" in msg
    assert "banning" not in msg


def test_ban_outs_list_thin_pools_for_the_next_game():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax", "Ksante"], "mid": list("ABCDEF")})
    red = make_team("Red", {"rtop": ["Ksante", "Ornn", "Sion", "Gragas", "Rumble", "Jayce"]})
    s = make_series((blue, red), best_of=5, games=[game(1, {"top": "Aatrox"}, {"rtop": "Ornn"}, winner="Blue")])
    outs = ban_outs(s, "Blue")
    assert [b.player for b in outs] == ["top"]  # mid has 6: more than 5 bans
    top = outs[0]
    assert top.game == 2 and top.bans == ["Gnar", "Jax", "Ksante"]  # Aatrox is locked after game 1
    assert top.first_phase  # 3 bans fit before any pick
    assert top.shared == ["Ksante"]  # Red could play it, so banning it costs Red too
    # Red top has 5 left: possible, but only with second-phase bans, so they can dodge.
    red_out = ban_outs(s, "Red")
    assert len(red_out) == 1 and not red_out[0].first_phase


def test_ban_outs_respect_practice_toggle_reset_and_series_end():
    blue = make_team("Blue", {"top": list("ABCD")})
    blue.players[0].pool["D"] = "practice"
    red = make_team("Red", {"rtop": list("WXYZ")})
    s = make_series((blue, red), best_of=3)
    assert len(ban_outs(s, "Blue")[0].bans) == 4
    assert ban_outs(s, "Blue", include_practice=False)[0].bans == ["A", "B", "C"]
    played = [game(1, {"top": "A"}, {"rtop": "W"}, winner="Blue"), game(2, {"top": "B"}, {"rtop": "X"}, winner="Red")]
    reset = make_series((blue, red), best_of=3, reset=True, games=played)
    assert ban_outs(reset, "Blue")[0].bans == ["A", "B", "C", "D"]  # final game unlocks everything
    over = make_series((blue, red), best_of=3, games=played + [game(3, {"top": "C"}, {"rtop": "Y"}, winner="Blue")])
    assert ban_outs(over, "Blue") == []


def test_ban_out_alerts_only_for_first_phase():
    blue = make_team("Blue", {"top": list("ABC"), "mid": list("DEFGH")})
    red = make_team("Red", {"rtop": list("WXYZ")})
    s = make_series((blue, red), best_of=3)
    outs = ban_outs(s, "Blue")
    assert len(outs) == 2
    ours = [w.message for w in exhaustion_warnings(check_team(s, "Blue"), opponent="Red", bans=outs)]
    assert any("top has only 3 usable champions for game 1 (A, B, C). Red can ban all of them" in m for m in ours)
    assert not any("mid has only" in m for m in ours)
    theirs = [w.message for w in exhaustion_warnings(check_team(s, "Blue"), as_opponent=True, bans=outs)]
    assert any(m.startswith("Chance for you in game 1: ban A, B, C (3 bans)") for m in theirs)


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


def test_several_ban_outs_are_one_alert():
    blue = make_team("Blue", {"top": list("ABC"), "mid": list("DE")})
    red = make_team("Red", {"rtop": list("WXYZ")})
    s = make_series((blue, red), best_of=3)
    outs = ban_outs(s, "Blue")
    msgs = [w.message for w in exhaustion_warnings(check_team(s, "Blue"), opponent="Red", bans=outs)
            if "first three bans" in w.message]
    assert msgs == ["In game 1, Red can use their first three bans to leave one of these players with nothing "
                    "from their pool: mid (D, E); top (A, B, C)."]
