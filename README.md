# Fearless Forge

**English** | [繁體中文](README.zh-TW.md)

Fearless Forge helps League of Legends coaches plan a whole Fearless Draft series instead of one game at a time.

In Fearless Draft, a champion picked in one game of a best-of-3 or best-of-5 can't be picked again later in that series. Every pick uses up a champion you might need in game 4 or 5. Fearless Forge keeps track of what each player still has. It warns you before someone runs out, and it points at the opponent players you can ban out and the champions worth taking first.

Try it in the browser: https://fearless-forge.streamlit.app (it opens with a demo series loaded). Demo video (under 3 minutes): https://youtu.be/T8Z5IKAtwQ8

![Overview of the demo series](docs/images/overview.png)

## The problem

Most teams track Fearless picks in a spreadsheet. A sheet can show which champions are gone. It can't easily answer questions like "if our mid plays Jayce now, can our top laner still get through game 5?" That gets hard when two players share a champion (a "flex pick"): each player looks fine on their own, but together they don't have enough.

## What it does

- **Live draft**: enter the game in progress step by step, in tournament order (3 bans each, 3 picks each, 2 bans each, 2 picks each). After every step the advice updates: which opponent player can still be banned out with the bans you have left, which of your players needs to be picked early before they get banned out, whether the key pick is still open, what an enemy pick just did to your series, and what the opponent picked in this game number in past series. The finished draft is saved to the draft log.
- **Draft log**: enter each game's picks, bans and winner. Locked champions drop out of the pick lists and turn grey everywhere.
- **Overview**: for both teams, checks whether every player can finish the series on champions from their own pool. You get one of three answers: *OK*, *at risk* (one enemy pick would break it) or *can't finish*, with the exact players and games that come up short. It also warns when a player has so few champions left that the other team can ban all of them.
- **Series planner**: pencil in picks for the games still to come. The whole plan is checked at once, and it shows one way to fill the empty slots.
- **Ban & deny targets**, in two parts, because bans and picks do different things:
  - *Bans for the next game*: a ban only lasts one game, so it can't take a champion away for the series. What it can do is cover every champion a thin pool has left. The app lists opponent players whose remaining champions fit in your first three bans. Those come before any pick, so the opponent can't dodge them by picking that player early.
  - *Deny targets for the rest of the series*: ranks the opponent's champions by how much losing them for good would hurt their series, and marks the ones you can play yourself. Under Hard Fearless, picking a champion yourself is how you take it away for good.
- **Scouting**: load the drafts of earlier series and see what a team repeats: which champions it bans in the first ban phase, which champions each role picks and in which game, and which champions only show up once a series reaches game 3. Every number comes with its sample size ("in 3 of 3 series"), and the champions can be added to that team's pools.
- **Rules**: Hard Fearless (a pick locks the champion for both teams; this is the rule LoL Esports uses), Soft Fearless (locks it only for the team that picked it), or no Fearless. There is an optional "unlock everything for the final game" switch. Bans never carry over.
- **Your own data**: edit pools in the app, import a CSV, and save or load the whole series as a JSON file.

## Try the demo series

The app opens with a made-up best-of-5 between **Skyforge** and **Iron Wolves**, tied 1-1 after two games.

1. **Overview**: Skyforge is *at risk*. Their top laner Ridge has exactly three champions left for up to three games, and one of them, K'Sante, is also in Iron Wolves' pool. If Iron Wolves pick K'Sante first, Ridge runs out. Iron Wolves could also ban all three of Ridge's champions in game 3.
2. **Series planner**: put Jayce on the mid laner Halcyon in game 3. The app turns red: Jayce was also one of Ridge's three champions, so Ridge can't cover games 3, 4 and 5.

   ![Planner catching a problem two games ahead](docs/images/planner.png)

3. **Ban & deny targets**: Iron Wolves' jungler Hollow has only Gragas, Wukong and Nidalee left, so three bans in game 3 leave Hollow with nothing from their pool. For the rest of the series, Gragas is their biggest weak spot, because both their top laner and jungler need it. K'Sante shows up as a **key pick**: taking it protects Skyforge's top lane and breaks Iron Wolves' plan at the same time.

   ![Ban and deny targets](docs/images/targets.png)

4. **Live draft**: play game 3 on blue. Ban Gragas and Nidalee, then take Wukong with the first pick. The advice turns green: Hollow has nothing from their pool left in this game, and Iron Wolves can no longer finish the series on pool champions.

   ![Live draft advice after a ban-out](docs/images/live.png)

5. **Scouting**: the demo history (three made-up Iron Wolves series) shows why: they ban Jayce in the first phase in 11 of 12 games, open with Sejuani in game 1 of every series, and from game 3 on their jungler only plays Gragas, Wukong and Nidalee. Gragas is also their top laner's late-series pick, which is why it matters so much.

   ![Scouting from past drafts](docs/images/scouting.png)

## Run it locally

You need Python 3.11 or newer.

```bash
git clone https://github.com/KJLavender/fearless-forge.git
cd fearless-forge
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501.

To run the tests:

```bash
pip install -r requirements-dev.txt
pytest
```

The code is also checked with PyCharm's code inspections, run from the command line with PyCharm's `inspect.bat`. They caught an unused import, a mutable default argument and loose type hints in the matching code, which are fixed.

One feature was written by Junie, JetBrains' AI coding agent, from a written task: the button in the Scouting tab that downloads the current series as draft history. Its commit is marked as such and was reviewed and tested before it went in. [AI_SHOWCASE.md](AI_SHOWCASE.md) has the task and what happened.

## Using your own teams

Champion pools are a CSV file with one row per player and champion:

```csv
team,player,role,champion,tier
Skyforge,Ridge,Top,Jayce,main
Skyforge,Ridge,Top,K'Sante,ok
Skyforge,Halcyon,Mid,Galio,practice
```

- `role` is Top, Jungle, Mid, Bot or Support.
- `tier` is `main`, `ok` or `practice`. It's optional and defaults to `main`. The sidebar switch "Count practice picks" lets you plan with or without practice champions.
- Champion names are forgiving: `kaisa`, `Kai'Sa` and `KaiSa` all work, and so does `Wukong`.

Upload the file in the **Setup** tab, or edit the table there directly. Use **Download series** in the sidebar to save everything, including the games played so far, and load it again later.

The champion list comes from Riot's Data Dragon and is stored in `data/champions.json`. To update it after a new patch:

```bash
python scripts/update_champions.py
```

### Draft history for scouting

The **Scouting** tab reads past drafts, one row per team per game:

```csv
date,series,game,team,opponent,side,result,top,jungle,mid,bot,support,bans
2026-11-01,IW-REDLINE,1,Iron Wolves,Redline,red,win,Ornn,Sejuani,Azir,Kai'Sa,Rell,Jayce;Yone;Zeri;Maokai;Lucian
```

- `series` groups the games of one series, and `game` is the game number in it.
- `bans` are the team's own bans in draft order, separated by `;`. The first three count as the first ban phase.
- `date`, `opponent`, `side` and `result` are optional. You only need rows for the teams you want to scout.
- A spreadsheet export works: save it as CSV with these column names. `data/sample_history.csv` is a full example.
- **Download this series as draft history** in the Scouting tab saves the games you logged in this format, so you can add them to your history file for the next match. The draft log doesn't record sides, so `side` is left empty.

## How it works

The rest of a series is treated as a matching problem. Each (player, game) slot that still needs a pick has to be matched to a different champion from that player's pool. If no matching covers every slot, the team can't finish on comfort picks. The app then finds the smallest group of players and games that is short of champions and names it. The full write-up, with the reasoning behind the scores, is in [METHODOLOGY.md](METHODOLOGY.md).

## Limits

- A player's pool is just a list of champions they're willing to play. The app doesn't know about matchups, patches or team compositions.
- It assumes the series could go the full distance, since that's the case you have to be ready for.
- It doesn't know what the opponent will pick. "At risk" checks one enemy pick at a time; it doesn't search every combination.
- Pick order is only modeled in the live draft. The other tabs plan for the series as a whole, so a key pick there only helps if you get to pick it before the opponent does.
- The live draft doesn't know which player an enemy pick is for until you say so, and it doesn't predict their next pick beyond what the history shows.
- Pools and draft history come from CSV files or the in-app editor. There is no direct import from GRID or other match data yet.
- Scouting counts what happened. It doesn't weigh patches, and a small sample is shown as a small sample, not as a trend.

## Project layout

```
app.py                  Streamlit app
fearless/models.py      Series, teams, players, games
fearless/rules.py       Which champions are locked for a team in a given game
fearless/feasibility.py Matching, shortfall explanations, plan checks
fearless/analysis.py    Warnings, ban/deny targets, key picks
fearless/draft.py       One game's draft in tournament order
fearless/live.py        Advice during a draft in progress
fearless/history.py     Draft history CSV and scouting tendencies
fearless/data.py        Data Dragon champion list, CSV and JSON files
data/                   Champion list, demo pools, demo series and demo draft history
tests/                  pytest suite, including UI tests with Streamlit's AppTest
```

## License

MIT. See [LICENSE](LICENSE).

Fearless Forge isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc. Champion images are loaded from Riot's Data Dragon.
