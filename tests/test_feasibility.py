import itertools
import random

from conftest import game, make_series, make_team
from fearless.feasibility import Slot, check_team, hall_violators, max_matching, validate_plan
from fearless.models import Mode


# ----------------------------------------------------------------- raw matching


def brute_force_max(adj):
    lefts = list(adj)
    best = 0
    rights = sorted({v for vs in adj.values() for v in vs})
    for r in range(len(lefts), 0, -1):
        for subset in itertools.combinations(lefts, r):
            for perm in itertools.permutations(rights, r):
                if all(perm[i] in adj[u] for i, u in enumerate(subset)):
                    return r
    return best


def test_matching_matches_brute_force_on_random_graphs():
    rng = random.Random(7)
    for _ in range(200):
        n_left, n_right = rng.randint(1, 5), rng.randint(1, 5)
        adj = {f"L{i}": {f"R{j}" for j in range(n_right) if rng.random() < 0.4} for i in range(n_left)}
        m = max_matching(adj)
        assert len(set(m.values())) == len(m)  # each right used once
        assert all(v in adj[u] for u, v in m.items())  # only real edges
        assert len(m) == brute_force_max(adj)
        groups = hall_violators(adj, m)
        unmatched = [u for u in adj if u not in m]
        assert sum(len(lefts) - len(rights) for lefts, rights in groups) == len(unmatched)
        for lefts, rights in groups:
            reach = set().union(*(adj[u] for u in lefts))
            assert reach == rights  # the group really can only reach these champions


def test_hall_violator_has_fewer_rights_than_lefts():
    adj = {"a": {"x"}, "b": {"x"}, "c": {"x", "y"}, "d": {"z"}}
    m = max_matching(adj)
    assert len(m) == 3
    groups = hall_violators(adj, m)
    assert len(groups) == 1
    lefts, rights = groups[0]
    assert len(lefts) - len(rights) == 1
    assert "d" not in lefts  # unrelated slot is not blamed


# ----------------------------------------------------------------- series feasibility


def flex_teams():
    # Blue top and mid both lean on Jayce/Yone. Each looks fine alone (enough champs
    # for 3 games) but together they need 6 picks from only 5 champions.
    blue = make_team("Blue", {
        "top": ["Jayce", "Yone", "Gnar"],
        "mid": ["Jayce", "Yone", "Ahri", "Syndra"],
        "bot": ["Jinx", "Kaisa", "Varus", "Ezreal"],
    })
    red = make_team("Red", {
        "rtop": ["Ksante", "Renekton", "Rumble"],
        "rmid": ["Orianna", "Azir", "Taliyah"],
        "rbot": ["Xayah", "Aphelios", "Zeri"],
    })
    return blue, red


def test_flex_conflict_is_detected_and_explained():
    s = make_series(flex_teams(), best_of=3)
    r = check_team(s, "Blue")
    assert r.status == "infeasible"
    assert r.deficit == 1
    assert r.margins["top"] == 0 and r.margins["mid"] == 1  # per-player counts look fine
    (sf,) = r.shortfalls
    assert {sl.player for sl in sf.slots} == {"top", "mid"}
    assert sf.champions == ["Ahri", "Gnar", "Jayce", "Syndra", "Yone"]
    assert sf.missing == 1
    assert "Short by" in sf.explain()


def test_team_without_conflict_is_ok_and_assignment_is_valid():
    s = make_series(flex_teams(), best_of=3)
    r = check_team(s, "Red")
    assert r.status == "ok"
    assert len(r.assignment) == 9
    assert len(set(r.assignment.values())) == 9  # hard fearless: all distinct


def test_played_games_reduce_options():
    blue, red = flex_teams()
    g1 = game(1, {"top": "Gnar", "mid": "Ahri", "bot": "Jinx"},
              {"rtop": "Ksante", "rmid": "Orianna", "rbot": "Xayah"}, winner="Red")
    s = make_series((blue, red), best_of=3, games=[g1])
    r = check_team(s, "Blue")
    # Top and Mid now share Jayce/Yone/Syndra for games 2 and 3: 4 slots, 3 champions.
    assert r.deficit == 1
    assert r.games == [2, 3]


def test_hard_fearless_opponent_picks_lock_our_champions():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton"]})
    g1 = game(1, {"top": "Gnar"}, {"rtop": "Aatrox"}, winner="Blue")
    hard = make_series((blue, red), best_of=3, games=[g1])
    assert check_team(hard, "Blue").deficit == 2  # both of top's champions are gone
    soft = make_series((blue, red), best_of=3, mode=Mode.SOFT, games=[g1])
    r = check_team(soft, "Blue")
    assert r.deficit == 1  # only Gnar gone; Aatrox still ours for one game


def test_worst_case_flags_contested_champions():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton", "Ksante"]})
    s = make_series((blue, red), best_of=3)
    r = check_team(s, "Blue")
    assert r.deficit == 0
    assert r.contested == ["Aatrox"]
    assert r.status == "at_risk"  # if Red takes Aatrox first, Blue top has 2 champs for 3 games
    assert list(r.breakers) == ["Aatrox"]


def test_contested_champion_that_does_not_break_us_is_not_a_risk():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax", "Fiora"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton", "Ksante"]})
    s = make_series((blue, red), best_of=3)
    r = check_team(s, "Blue")
    assert r.contested == ["Aatrox"] and r.breakers == {} and r.status == "ok"
    soft = make_series((blue, red), best_of=3, mode=Mode.SOFT)
    assert check_team(soft, "Blue").status == "ok"


def test_final_game_reset_gives_back_champions():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar"]})
    red = make_team("Red", {"rtop": ["Renekton", "Ksante", "Rumble"]})
    s = make_series((blue, red), best_of=3)
    assert check_team(s, "Blue").deficit == 1
    s_reset = make_series((blue, red), best_of=3, reset=True)
    assert check_team(s_reset, "Blue").deficit == 0


def test_plan_fixes_slots_and_consumes_champions():
    s = make_series(flex_teams(), best_of=3)
    plan = {Slot("Blue", "top", 1): "Jayce", Slot("Blue", "mid", 1): "Yone"}
    r = check_team(s, "Blue", plan)
    assert Slot("Blue", "top", 1) not in r.slots
    assert "Jayce" not in r.assignment.values() and "Yone" not in r.assignment.values()
    assert r.deficit == 1  # top: only Gnar left for games 2 and 3


def test_opponent_plan_blocks_champion_under_hard_rule():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax"]})
    red = make_team("Red", {"rtop": ["Aatrox", "Renekton", "Ksante"]})
    s = make_series((blue, red), best_of=3)
    r = check_team(s, "Blue", {Slot("Red", "rtop", 2): "Aatrox"})
    assert r.deficit == 1


def test_validate_plan():
    s = make_series(flex_teams(), best_of=3)
    plan = {
        Slot("Blue", "top", 2): "Jayce",
        Slot("Blue", "mid", 3): "Jayce",  # hard: same champion twice in the series
        Slot("Red", "rtop", 2): "Gnar",  # off-pool -> warning only
        Slot("Blue", "bot", 9): "Jinx",  # game does not exist
    }
    errors, warnings = validate_plan(s, plan)
    assert any("also planned" in e for e in errors)
    assert any("game 9" in e for e in errors)
    assert any("not in rtop's champion pool" in w for w in warnings)
    assert len(errors) == 2


def test_series_already_decided_has_nothing_to_check():
    blue, red = flex_teams()
    s = make_series((blue, red), best_of=3, games=[
        game(1, {}, {}, winner="Red"), game(2, {}, {}, winner="Red")])
    r = check_team(s, "Blue")
    assert r.slots == [] and r.status == "ok"


def test_include_practice_toggle():
    blue = make_team("Blue", {"top": ["Aatrox", "Gnar", "Jax"]})
    blue.players[0].pool["Jax"] = "practice"
    red = make_team("Red", {"rtop": ["Renekton"]})
    s = make_series((blue, red), best_of=3)
    assert check_team(s, "Blue").deficit == 0
    assert check_team(s, "Blue", include_practice=False).deficit == 1


def test_shortfalls_for_one_player_are_merged_and_grammar_is_clean():
    blue = make_team("Blue", {"top": ["Aatrox"]})
    red = make_team("Red", {"rtop": ["Renekton", "Gnar", "Jax"]})
    g1 = game(1, {"top": "Aatrox"}, {"rtop": "Renekton"}, winner="Red")
    s = make_series((blue, red), best_of=3, games=[g1])
    r = check_team(s, "Blue")
    (sf,) = r.shortfalls
    assert sf.missing == 2
    assert sf.explain() == "top (games 2, 3) needs 2 picks, but no usable champions are left for them. Short by 2."
