# Project guidelines for Junie

Fearless Forge is a Streamlit app that helps League of Legends coaches plan a whole
Fearless Draft series. Python 3.11, no extra dependencies beyond requirements.txt.

## Layout

- `fearless/models.py`: dataclasses (`Series`, `Team`, `Player`, `Game`, `FearlessRule`, `Mode`).
- `fearless/rules.py`: Fearless locks (`locked_for`), draft validation, `MAX_BANS`, `FIRST_PHASE_BANS`.
- `fearless/feasibility.py`: bipartite matching and the "can this team finish the series" check.
- `fearless/analysis.py`: warnings, ban-outs, deny targets, key picks.
- `app.py`: the Streamlit UI. Keep logic out of it; put logic in `fearless/`.
- `tests/`: pytest. `tests/conftest.py` has `make_team`, `make_series` and `game` helpers.

## Conventions

- Champion ids are Data Dragon ids (`"KSante"`, `"MonkeyKing"`), never display names.
- Plain dataclasses and functions, type hints everywhere, short docstrings that say why.
- Every new function gets pytest tests in `tests/`. Run the tests with the project virtualenv: `.venv\Scripts\python -m pytest -q` (Windows). Keep all tests passing.
- Error messages are short, plain English sentences a coach can read.
- Do not add dependencies, do not touch `app.py` unless the task says so.
