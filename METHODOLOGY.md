# Methodology

This document explains how Fearless Forge decides whether a team can finish a Fearless Draft series, how it explains a problem, and how it ranks ban and deny targets. The code lives in `fearless/rules.py`, `fearless/feasibility.py` and `fearless/analysis.py`.

## 1. The question

A coach going into game 3 of a best-of-5 wants to know:

> If the series goes to game 5, can every one of my players still play a champion they are comfortable on in every game?

Under Fearless Draft that isn't a per-player question. Two players who share a champion compete for it, and under Hard Fearless the opponent competes for it too. Counting each player's remaining champions isn't enough. In the example below, both players look fine on their own, but the team as a whole doesn't have enough champions:

| Player | Pool left | Games left |
|---|---|---|
| Top | Jayce, Yone, Gnar | 3 |
| Mid | Jayce, Yone, Ahri, Syndra | 3 |

Top has 3 champions for 3 games and mid has 4 for 3. Together they need 6 different champions, but there are only 5 (Jayce, Yone, Gnar, Ahri, Syndra).

## 2. Which champions are still allowed

`rules.locked_for(series, team, game)` returns the champions a team can't pick in a given game:

- **Hard Fearless**: every champion picked by either team in an earlier game. This is the rule LoL Esports uses.
- **Soft Fearless**: only champions this team picked earlier.
- **No Fearless**: nothing.
- **Final-game reset** (optional): nothing is locked in the last possible game.

Bans never carry over to the next game.

## 3. The rest of the series as a bipartite matching

We build a bipartite graph:

- **Left nodes**: every (player, game) slot that still needs a pick. We always assume the series goes the full distance, because that's the case a coach must be ready for.
- **Right nodes**: "champion uses". What counts as one use depends on the rule:
  - Hard Fearless: one use per champion for the whole series, shared by both teams.
  - Soft Fearless: one use per champion per team.
  - No Fearless, or the reset game: one use per champion per game.
- **Edges**: from a slot to every use of a champion in that player's pool that isn't locked.

Picks the coach has already planned in the sandbox are removed from the left side, and the uses they take are removed from the right side. Under Hard Fearless the opponent's planned picks take uses too.

A team can finish the series on pool champions **exactly when a maximum matching covers every slot**. We use Kuhn's augmenting path algorithm. Graphs here are tiny: a best-of-5 has at most 5 players × 5 games = 25 slots per team, against about 170 champions. On a laptop one check of the demo team at the start of a best-of-5 takes about 0.2 ms, so the app can re-run it hundreds of times per page for the analyses below.

The matching also gives the coach something useful when the plan works: one concrete way to fill every open slot ("One way to fill the open slots" in the planner).

## 4. Explaining a failure: Hall violators

"Can't finish" isn't enough. The coach needs to know *who* is short and *where*. Hall's marriage theorem says a perfect matching fails to exist exactly when some group of slots S can reach fewer than |S| champions in total. That group is the explanation.

We find it from the maximum matching itself, using the same idea as the proof of Kőnig's theorem. Start at an unmatched slot. Follow every edge to a champion, then follow that champion's matched edge back to the slot that holds it, and repeat. The slots and champions you can reach this way form a group where:

- every reached champion is already matched to a reached slot (otherwise there would be an augmenting path and the matching wouldn't be maximum), so
- the group has exactly one more slot than champions for each unmatched slot it contains.

Groups that share a slot or a player are merged, so each player is named once. Each group becomes a sentence like:

> Ridge (games 3, 4, 5) needs 3 picks, but only 2 usable champions are left for them: Aatrox, K'Sante. Short by 1.

The group only contains players who are actually involved. Players with plenty of options never show up in it.

## 5. "At risk": one enemy pick away from failure

Under Hard Fearless the opponent can take a champion away from us just by picking it. The opponent's future picks are unknown, so we ask a narrower question that we can answer exactly:

> Is there a single champion, wanted by both teams, whose loss would make our series infeasible?

For each champion that is both in our usable pools and in the opponent's usable pools, we remove it and run the matching again. Every champion that breaks the matching is listed as a risk, together with the shortfall it would cause. A team with at least one such champion is shown as **at risk**.

We first tried a stricter test: assume the opponent takes *every* shared champion. Almost every team failed it, because bot and support pools overlap a lot. A warning that fires every time is not useful. The one-pick test points at the champions that really matter.

## 6. Per-player spare count

For each player we also show a simple number: usable champions minus games left. It's easy to read at a glance ("Ridge: spare 0"). It can't catch flex-pick conflicts on its own, which is why the matching check runs on top of it.

- spare below 0: the player can't finish (danger)
- spare 0: every remaining champion must be played, and bans can force an off-pool pick (warning)
- spare 1: one spare (watch)

## 7. Ban and deny targets (bottleneck champions)

To rank the opponent's champions, we remove each champion they can still use, one at a time, and re-run their whole feasibility check. The score combines:

- **New holes** (weight 10 each): slots they can no longer fill with any pool champion.
- **Pressure change**: how much tighter their players get. Each player adds a pressure value based on their spare count: 0 for 3 or more, 1 for 2, 2 for 1, 4 for 0, and 8 + 4 per missing champion below 0. The pressure grows fast near zero because a player with no spare is where bans start to bite.
- **Flex bonus** (0.25 per extra player who uses it): a small tie-breaker for champions that several of their players rely on.

The explanation shown to the coach is built from the same numbers ("flex pick for Grimtooth and Hollow; Hollow would be 1 champion short").

How to take the champion away depends on the rule:

- A **ban** only removes it for one game.
- Under **Hard Fearless**, **picking it yourself** removes it for the rest of the series. So we mark targets that are also in your own pools ("you can play it").

**Key picks** are the champions that show up in both lists: they are a risk for you (section 5) and a bottleneck for the opponent. Picking one early protects your plan and hurts theirs with a single pick.

## 8. How we test it

- The matching is checked against brute force on 200 random small graphs. On every graph we also check the Hall-violator property: each reported group reaches only the champions listed, and the group sizes add up to the number of unfilled slots.
- Rule tests cover Hard, Soft, no Fearless, the final-game reset, bans not carrying over, and draft validation.
- Feasibility tests cover flex conflicts, opponent picks locking our champions under Hard Fearless only, planned picks, practice-tier filtering and finished series.
- The demo series has its own test, so the story shown in the video stays true when the code changes.
- UI tests drive the real Streamlit app with Streamlit's `AppTest`: entering a game, catching an invalid draft, the planner flagging game 5, switching rules, and loading a series with different team names.

## 9. What the model leaves out

- Pools are lists. The model doesn't know about matchups, patches or team compositions, and it treats all pool champions as equally playable unless you turn off practice picks.
- It plans for the longest possible series.
- The at-risk check looks at one enemy pick at a time, not at every combination of picks.
- Under Soft Fearless the two teams are checked separately. The rule that both teams can't pick the same champion in the same game is enforced in the draft log and planner, but not modeled when looking ahead.
