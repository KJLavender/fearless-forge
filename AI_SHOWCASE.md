# How we used JetBrains tools

Fearless Forge used two JetBrains tools: Junie, JetBrains' AI coding agent, and PyCharm's code inspections. This page says what each one did, what it did not do, and what we ran into.

Junie wrote one complete feature. The rest of the app was already there and was not written with Junie.

## Junie: exporting a series as draft history

**The gap.** The Scouting tab reads past drafts from a CSV file. The app already had every draft of the current series in its log, but there was no way to get them out in that format. A coach would have had to type them again.

**The setup.** `.junie/guidelines.md` tells Junie how the project is laid out, which conventions to follow and how to run the tests.

**The task.** We ran the Junie command line tool (26.12.2, with the free Junie Lite model) without its interactive screen and gave it this task:

```text
Add "export the played games of a series as draft history" so that every series a coach logs feeds the Scouting tab next time.

1. In `fearless/history.py` add `series_to_history(series: Series, series_id: str, date: str = "") -> list[HistoryGame]`:
   - one `HistoryGame` per team per played game in `series.games`;
   - `team` is the team, `opponent` the other team, `game` the game number, `series` = `series_id`, `date` = `date`;
   - `picks` maps each player's role (from the team's `Player.role`) to the champion that player picked in that game; skip players without a pick;
   - `bans` = that team's bans in that game, in order;
   - `won` = True/False from `Game.winner` (None when no winner was recorded);
   - `side` = "" (the draft log does not record sides).
2. Add `write_history_csv(games: list[HistoryGame], namer=str) -> str` that writes the same CSV format `read_history_csv` reads (columns in `HISTORY_COLUMNS`, bans joined with `;`, result `win`/`loss`/empty, champion display names via `namer`).
   `read_history_csv(write_history_csv(games, db.name), db)` must give back equal games.
3. In `app.py`, in the Scouting tab (`with tab_history:`), add a `st.download_button` labelled "Download this series as draft history" that exports the current `series` with `series_to_history(series, "this-series")` and `write_history_csv(..., NAME)`. Show it only when `series.games` is not empty. Do not change anything else in `app.py`.
4. Tests in `tests/test_history.py`:
   - the demo series (`data/sample_series.json`) exports 4 rows (2 games x 2 teams) with the right roles, bans and results;
   - write -> read round trip with the champion DB from `fearless.data.load_champions()`;
   - a game without a winner gives an empty result.
5. Run `.venv\Scripts\python -m pytest -q`; all tests must pass.
```

**What Junie did.** The run took about a minute and a half:

1. It read the history module, the app and the demo data.
2. It wrote the tests first and ran them. They failed because the functions didn't exist yet.
3. It added `series_to_history` and `write_history_csv` to `fearless/history.py` and the download button to `app.py`.
4. It ran the history tests, then the whole suite: 89 passed, up from 86.

**What we checked.** We read the diff, ran the tests again, exported the demo series, read the file back in and ran the scouting analysis on it. We didn't need to change Junie's code. It is in its own commit, [`1049764`](https://github.com/KJLavender/fearless-forge/commit/1049764): 3 files, 127 lines added.

## PyCharm: code inspections

We ran PyCharm 2026.3's inspections on the whole project with its command line tool, `inspect.bat`. They found:

- an unused import;
- a mutable default argument in a button callback;
- redundant parentheses;
- type hints in the matching code that were too loose.

The fixes are in commit [`6b3e65c`](https://github.com/KJLavender/fearless-forge/commit/6b3e65c). We ran the inspections again afterwards to confirm.

## What we learned

- **A precise task helped.** The task names the functions, the file format, the edge case (a game with no winner) and the check that must hold: writing a file and reading it back gives the same games. That made the result easy to review.
- **Say what not to touch.** "Do not change anything else in `app.py`" kept the diff small.
- **On Windows, pipe the task in.** Started from a background Git Bash command, Junie crashed while reading its input and kept restarting. Piping the task text in from PowerShell worked:

  ```powershell
  Get-Content -Raw -Encoding UTF8 task.md | junie --project "C:\path\to\project" --trust-project
  ```
