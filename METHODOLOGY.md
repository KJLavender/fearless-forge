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
- spare 0: every remaining champion must be played (warning)
- spare 1: one spare (watch)

## 7. Ban-outs for the next game

A ban only lasts one game, so in the matching it hardly matters: the player just plays that champion in a later game instead. Removing a champion for one game only breaks the series plan when it leaves a (player, game) slot with nothing at all. That is the thing a ban can actually do: cover every champion a player has left for that game, so they have to play something off their pool.

`analysis.ban_outs` lists every player whose usable champions for the next game (pool minus Fearless locks) number 5 or fewer, the most bans one team has in a game. The tournament draft has two ban phases: 3 bans each, then 3 picks each, then 2 more bans each. A ban-out that needs 4 or 5 bans relies on second-phase bans, and by then the opponent can already have picked that player. So only ban-outs that fit in the first 3 bans are shown as warnings; the others are listed as dodgeable. Each ban-out also shows which of the banned champions the banning team could have played itself, since a ban takes those away from both teams for that game.

## 8. Deny targets for the rest of the series (bottleneck champions)

To rank the opponent's champions, we remove each champion they can still use, one at a time, and re-run their whole feasibility check. The score combines:

- **New holes** (weight 10 each): slots they can no longer fill with any pool champion.
- **Pressure change**: how much tighter their players get. Each player adds a pressure value based on their spare count: 0 for 3 or more, 1 for 2, 2 for 1, 4 for 0, and 8 + 4 per missing champion below 0. The pressure grows fast near zero because that is where losing one more champion starts to hurt.
- **Flex bonus** (0.25 per extra player who uses it): a small tie-breaker for champions that several of their players rely on.

The explanation shown to the coach is built from the same numbers ("flex pick for Grimtooth and Hollow; Hollow would be 1 champion short").

This list assumes the champion is gone for the rest of the series. Only one action does that: under **Hard Fearless**, **picking it yourself**. A ban only removes it for one game (see section 7). So we mark targets that are also in your own pools ("you can play it"). Under Soft Fearless or without Fearless nothing you do takes a champion away for good, and the list only shows what the opponent relies on most.

The same applies to our own risks from section 5: the advice is to pick the champion before the opponent does, not to ban it, because a ban only delays the problem by one game.

**Key picks** are the champions that show up in both lists: they are a risk for you (section 5) and a bottleneck for the opponent. Picking one early protects your plan and hurts theirs with a single pick.

## 9. Live draft

`fearless/draft.py` follows one game through the 20 tournament draft steps: ban phase 1 (B R B R B R), pick phase 1 (B R R B B R), ban phase 2 (R B R B) and pick phase 2 (R B B R). Each step is checked: a champion can be used only once per game, a pick can't use a champion the picking team has lost to Fearless, and only bans can be skipped.

`fearless/live.py` recomputes the advice after every step, reusing the series checks:

- This game's picks are added to the plan (with the player each pick is for), so the feasibility check tells at once whether an enemy pick has broken our series, or whether ours has broken theirs.
- Ban-outs use the champions still open in this game and the bans each team has left before the next pick, so "ban these three" becomes "ban these two" once one of them is gone.
- The key pick and our risk champions (section 5) are only suggested while they are still open and one of our players without a pick can play them.
- If a draft history is loaded, the champions the opponent picked in this game number in past series, and that are still open, are shown as likely picks.

All of this takes about 5 ms per step for the demo series on a laptop, so the advice is ready as soon as a pick is locked in.

## 10. Scouting from past drafts

`fearless/history.py` reads a draft history (one row per team per game, bans in draft order) and counts what a team repeats. Two choices make the numbers honest under Fearless:

- **Picks are counted per series, not per game.** A team can play a champion at most once per series, so "Sejuani in 3 of 12 games" undersells a habit that is really "Sejuani in 3 of 3 series, always in game 1". Each habit also lists the game numbers it was picked in.
- **Late-series fallbacks.** For every role we compare the champions picked in games 1-2 with those picked in games 3 and later. Champions that only ever appear from game 3 on show where the pool runs thin, and a champion that shows up late in two roles is flagged as a late-series flex pick.

First-phase bans are the first three bans of each game. Insights are only shown when they repeat often enough (60% or more, and at least twice), and every line states its sample. History champions can be merged into a team's pools: 3 or more games makes a champion `main`, 2 makes it `ok`, 1 makes it `practice`, and existing tiers are never lowered.

A logged series can be exported in the same CSV format (`series_to_history`, `write_history_csv`), so the drafts a team plays become scouting data for the next match.

## 11. How we test it

- The matching is checked against brute force on 200 random small graphs. On every graph we also check the Hall-violator property: each reported group reaches only the champions listed, and the group sizes add up to the number of unfilled slots.
- Rule tests cover Hard, Soft, no Fearless, the final-game reset, bans not carrying over, and draft validation (including the 5-ban limit and the same champion banned by both teams).
- Draft tests cover the 20-step order, a full draft into a `Game`, duplicate and Fearless checks, skipped bans, undo, bans left per phase and the error cases. Live advice tests replay the demo game 3: a ban-out, an enemy taking our risk champion, the key pick on our turn, and history picks that are still open.
- History tests cover CSV errors (collected, not first-only), per-series counting, late-only champions, the flex insight, pool tiers and merging, the demo history, and exporting a logged series (a write-then-read round trip gives back the same games).
- Ban-out tests cover Fearless locks, the practice toggle, the final-game reset, the first-phase cut-off and the finished series.
- Feasibility tests cover flex conflicts, opponent picks locking our champions under Hard Fearless only, planned picks, practice-tier filtering and finished series.
- The demo series has its own test, so the story shown in the video stays true when the code changes.
- UI tests drive the real Streamlit app with Streamlit's `AppTest`: entering a game, catching an invalid draft, the planner flagging game 5, switching rules, and loading a series with different team names.

## 12. What the model leaves out

- Pools are lists. The model doesn't know about matchups, patches or team compositions, and it treats all pool champions as equally playable unless you turn off practice picks.
- It plans for the longest possible series.
- The at-risk check looks at one enemy pick at a time, not at every combination of picks.
- Sides and pick order are not modeled. A key pick only works if you get to it first.
- Ban-outs look at the games already played; bans and picks of a game in progress can't be entered yet.
- Under Soft Fearless the two teams are checked separately. The rule that both teams can't pick the same champion in the same game is enforced in the draft log and planner, but not modeled when looking ahead.
