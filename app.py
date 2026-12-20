"""Fearless Forge - Streamlit app.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import html
from collections.abc import Callable, Iterable

import pandas as pd
import streamlit as st

from fearless.analysis import ban_outs, exhaustion_warnings, how_to_deny, key_picks, pressure_targets
from fearless.data import (
    DATA_DIR,
    PoolImportError,
    load_champions,
    read_pools_csv,
    series_from_json,
    series_to_json,
    write_pools_csv,
)
from fearless.draft import BAN, DRAFT_ORDER, DraftState
from fearless.feasibility import Slot, check_team, plural, validate_plan
from fearless.live import live_advice
from fearless.history import (
    evidence,
    insights,
    merge_pools,
    pools_from_history,
    read_history_csv,
    series_to_history,
    tendencies,
    write_history_csv,
)
from fearless.models import ROLES, TIERS, FearlessRule, Game, Mode, Series
from fearless.rules import FIRST_PHASE_BANS, is_reset_game, locked_for, validate_game

st.set_page_config(page_title="Fearless Forge", page_icon="⚒️", layout="wide")

SAMPLE_SERIES = DATA_DIR / "sample_series.json"
SAMPLE_POOLS = DATA_DIR / "sample_pools.csv"
SAMPLE_HISTORY = DATA_DIR / "sample_history.csv"
STATUS_TEXT = {
    "ok": ("success", "Can finish the series on pool champions."),
    "at_risk": ("warning", "Can finish, but one enemy pick could break it."),
    "infeasible": ("error", "Can't finish the series on pool champions."),
}

st.html(
    """
<style>
.champ-row {display:flex; flex-wrap:wrap; gap:4px; margin:2px 0 8px 0;}
.champ {position:relative; width:44px; text-align:center; font-size:10px; line-height:1.1;}
.champ img {width:40px; height:40px; border-radius:6px; border:2px solid #3a3f4b;}
.champ span {display:block;}
.champ.main img {border-color:#c9a227;}
.champ.practice img {border-style:dashed;}
.champ.locked img {filter:grayscale(100%) brightness(45%);}
.champ.locked span {text-decoration:line-through; opacity:.55;}
.champ.wide {width:66px;}
.champ.planned img {outline:3px solid #2f9e44;}
.legend {font-size:12px; opacity:.8;}
</style>
"""
)


# --------------------------------------------------------------------------- state


@st.cache_resource
def champion_db():
    return load_champions()


db = champion_db()
NAME = db.name


def load_sample() -> None:
    st.session_state.series = series_from_json(SAMPLE_SERIES.read_text(encoding="utf-8"))
    clear_plan()


def clear_plan() -> None:
    for k in [k for k in st.session_state if str(k).startswith("plan|")]:
        del st.session_state[k]


if "series" not in st.session_state:
    load_sample()
if "history" not in st.session_state:
    st.session_state.history = read_history_csv(SAMPLE_HISTORY.read_text(encoding="utf-8"), db)
    st.session_state.history_source = "demo"

series: Series = st.session_state.series
team_names = [t.name for t in series.teams]


def current_plan() -> dict[Slot, str]:
    plan = {}
    remaining = set(series.remaining_games())
    for key, value in st.session_state.items():
        if not str(key).startswith("plan|") or not value:
            continue
        _, team, player, game = str(key).split("|")
        slot = Slot(team, player, int(game))
        if team in team_names and slot.game in remaining:
            try:
                series.team(team).player(player)
            except KeyError:
                continue
            plan[slot] = value
    return plan


def champ_html(champ: str, css: str = "", title: str = "", label: str = "") -> str:
    tip = html.escape(title or NAME(champ))
    return (
        f'<div class="champ {css}" title="{tip}"><img src="{db.icon_url(champ)}" alt="{tip}">'
        f"<span>{html.escape(label or NAME(champ))}</span></div>"
    )


def champ_row_counts(items: Iterable[tuple[str, str]]) -> str:
    """Icons with a custom label under each, e.g. "Sejuani 3/3"."""
    cells = "".join(champ_html(c, "wide", label, label) for c, label in items)
    return f'<div class="champ-row">{cells}</div>'


def champ_row(
    champs: Iterable[str],
    css_for: Callable[[str], str] = lambda c: "",
    title_for: Callable[[str], str] = lambda c: "",
) -> str:
    items = "".join(champ_html(c, css_for(c), title_for(c)) for c in champs)
    return f'<div class="champ-row">{items}</div>'


# --------------------------------------------------------------------------- sidebar

with st.sidebar:
    st.header("⚒️ Fearless Forge")
    st.caption("Plan a whole Fearless Draft series, not just the next game.")

    us = st.selectbox("Your team", team_names, key="us")
    them = series.opponent(us).name

    st.subheader("Rules")
    mode_label = {Mode.HARD: "Hard Fearless (official)", Mode.SOFT: "Soft Fearless", Mode.OFF: "No Fearless"}
    mode = st.radio("Fearless rule", list(mode_label), format_func=mode_label.get,
                    index=list(mode_label).index(series.rule.mode),
                    help="Hard: a picked champion is locked for BOTH teams. Soft: only for the team that "
                         "picked it. Bans never carry over.")
    reset = st.checkbox("Unlock everything for the final game", value=series.rule.final_game_reset,
                        help="Some formats reset the champion locks for the last possible game.")
    if (mode, reset) != (series.rule.mode, series.rule.final_game_reset):
        series.rule = FearlessRule(mode, reset)
        st.rerun()
    include_practice = st.toggle("Count practice picks", value=True,
                                 help="Turn off to plan only with champions marked main or ok.")

    st.subheader("Save / load")
    st.download_button("Download series (.json)", series_to_json(series), "fearless_series.json",
                       "application/json", width="stretch")
    uploaded = st.file_uploader("Load a saved series", type=["json"], key="series_upload")
    if uploaded is not None and st.session_state.get("loaded_upload") != uploaded.file_id:
        try:
            st.session_state.series = series_from_json(uploaded.getvalue().decode("utf-8"))
            st.session_state.loaded_upload = uploaded.file_id
            clear_plan()
            st.rerun()
        except Exception as exc:  # noqa: BLE001 - show any parse problem to the user
            st.error(f"Could not read that file: {exc}")
    if st.button("Reset to demo series", width="stretch"):
        load_sample()
        st.rerun()
    st.caption(f"Champion data: Riot Data Dragon {db.version}")


# --------------------------------------------------------------------------- header

score = " - ".join(f"{t.name} {series.wins(t.name)}" for t in series.teams)
st.title("Fearless Forge")
remaining = series.remaining_games()
if remaining:
    st.markdown(
        f"**Best of {series.best_of}** · {score} · next up: **Game {remaining[0]}** · "
        f"up to {len(remaining)} game(s) left · rule: **{mode_label[series.rule.mode]}**"
    )
else:
    st.markdown(f"**Best of {series.best_of}** · {score} · **series finished**")

tab_status, tab_live, tab_draft, tab_plan, tab_scout, tab_history, tab_setup = st.tabs(
    ["📊 Overview", "🎮 Live draft", "📝 Draft log", "🧪 Series planner", "🎯 Ban & deny targets", "🔎 Scouting",
     "⚙️ Setup"]
)


def status_box(report, title: str) -> None:
    kind, text = STATUS_TEXT[report.status]
    getattr(st, kind)(f"**{title}:** {text}")


# --------------------------------------------------------------------------- overview

with tab_status:
    if not remaining:
        st.info("The series is over. Load another series or reset to the demo.")
    cols = st.columns(2)
    for col, team in zip(cols, (series.team(us), series.team(them))):
        with col:
            report = check_team(series, team.name, include_practice=include_practice)
            label = f"{team.name} ({'you' if team.name == us else 'opponent'})"
            st.subheader(label)
            if remaining:
                status_box(report, "Status")
                for w in exhaustion_warnings(report, NAME, series.opponent(team.name).name,
                                             as_opponent=team.name != us,
                                             bans=ban_outs(series, team.name, include_practice=include_practice)):
                    icon = {"danger": "🛑", "warning": "⚠️", "watch": "👀"}[w.level]
                    st.markdown(f"{icon} {w.message}")
            next_game = remaining[0] if remaining else series.best_of
            locked = locked_for(series, team.name, next_game)
            for p in team.players:
                pool = sorted(p.champions(include_practice), key=lambda c: (c in locked, NAME(c)))
                free = [c for c in pool if c not in locked]
                spare = report.margins.get(p.name)
                spare_txt = f" · spare: **{spare}**" if spare is not None else ""
                st.markdown(f"**{html.escape(p.name)}** · {p.role} · {len(free)}/{len(pool)} available{spare_txt}")
                st.markdown(
                    champ_row(
                        pool,
                        lambda c, p=p: " ".join(x for x in (p.pool.get(c, ""), "locked" if c in locked else "") if x),
                        lambda c, p=p: f"{NAME(c)} ({p.pool.get(c)})" + (" - locked by Fearless" if c in locked else ""),
                    ),
                    unsafe_allow_html=True,
                )
    st.markdown(
        '<p class="legend">Gold border = main pick · dashed = practice · grey = locked by Fearless</p>',
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------- live draft

LIVE_ICON = {"danger": "🛑", "do": "✅", "warn": "⚠️", "info": "💡"}


def live_state(game_number: int, blue: str, red: str) -> dict:
    """The draft in progress, kept in session state. Starts over if the game or sides change."""
    live = st.session_state.get("live")
    if not live or (live["game"], live["blue"], live["red"]) != (game_number, blue, red):
        live = {"game": game_number, "blue": blue, "red": red, "steps": [], "players": []}
        st.session_state.live = live
    return live


def guess_player(team, champ: str, taken: set[str]) -> int:
    """Index of the open player most likely to play `champ`, for the default choice."""
    open_players = [p for p in team.players if p.name not in taken]
    for i, p in enumerate(open_players):
        if champ in p.pool:
            return i
    return 0


with tab_live:
    st.subheader("Live draft")
    st.write(
        "Enter the bans and picks of the game in progress, in tournament order. The advice below updates "
        "after every step: which ban-outs are still in reach, whether the key pick is still open, and what "
        "an enemy pick just did to your series."
    )
    if not remaining:
        st.info("The series is over.")
    else:
        n = remaining[0]
        side = st.radio("Your side in this game", ["Blue", "Red"], horizontal=True, key="live_side")
        blue, red = (us, them) if side == "Blue" else (them, us)
        live = live_state(n, blue, red)
        draft = DraftState(series, n, blue, red, list(live["steps"]))
        step = draft.next_step()
        pick_players: dict[str, dict[str, str]] = {blue: {}, red: {}}
        for i, (champ, who) in enumerate(zip(live["steps"], live["players"])):
            if who:
                pick_players[draft.team_on(DRAFT_ORDER[i][0])][who] = champ

        st.markdown(f"**Game {n}** · {draft.phase} · step {min(len(live['steps']) + 1, 20)} of 20"
                    + (f" · next: **{step[2]} {step[1]}**" if step else ""))
        cols = st.columns(2)
        for col, team_name, label in ((cols[0], blue, "Blue"), (cols[1], red, "Red")):
            with col:
                st.markdown(f"**{label}: {html.escape(team_name)}**" + (" (you)" if team_name == us else ""))
                st.markdown("Bans" + champ_row(draft.bans(team_name), lambda c: "locked"), unsafe_allow_html=True)
                picked = [(c, f"{NAME(c)} · {p}") for p, c in pick_players[team_name].items()]
                st.markdown("Picks" + champ_row_counts(picked), unsafe_allow_html=True)

        if step:
            _, action, team_name = step
            team = series.team(team_name)
            locked = locked_for(series, team_name, n) if action != BAN else set()
            gone = set(live["steps"])
            pool_first = sorted({c for p in team.players for c in p.champions()}, key=NAME)
            options = [c for c in pool_first + db.sorted_ids() if c not in gone and c not in locked]
            options = list(dict.fromkeys(options))
            c1, c2, c3 = st.columns([3, 2, 2])
            champ = c1.selectbox(f"{team_name} {action}", options, index=None, format_func=NAME,
                                 key=f"live_champ_{len(live['steps'])}", placeholder="choose a champion")
            player = None
            if action != BAN:
                open_players = [p for p in team.players if p.name not in pick_players[team_name]]
                default = guess_player(team, champ, set(pick_players[team_name])) if champ else 0
                player = c2.selectbox("for player", [p.name for p in open_players], index=default,
                                      key=f"live_player_{len(live['steps'])}_{champ}")
            if c3.button("Lock in", type="primary", disabled=champ is None):
                problems = draft.check(champ)
                if problems:
                    for msg in problems:
                        st.error(msg)
                else:
                    live["steps"].append(champ)
                    live["players"].append(player)
                    st.rerun()
            b1, b2 = st.columns(2)
            if action == BAN and b1.button("Skip this ban"):
                live["steps"].append("")
                live["players"].append(None)
                st.rerun()
        if live["steps"] and st.button("Undo last step"):
            live["steps"].pop()
            live["players"].pop()
            st.rerun()

        their_history = tendencies(st.session_state.history, them)
        advice = live_advice(
            series, us, n,
            bans=set(draft.bans(blue)) | set(draft.bans(red)),
            picks=pick_players,
            next_action=(step[2], step[1]) if step else None,
            bans_left={t: draft.remaining_bans(t) for t in (blue, red)},
            include_practice=include_practice,
            history=their_history if their_history.games else None,
            namer=NAME,
        )
        st.markdown("**Advice for " + html.escape(us) + "**")
        if not advice:
            st.caption("Nothing urgent.")
        for a in advice:
            st.markdown(f"{LIVE_ICON[a.level]} {a.text}")

        if draft.is_complete:
            st.success("Draft complete. Pick the winner to save it as game " + str(n) + ".")
            winner = st.radio("Winner", [blue, red], horizontal=True, index=None, key=f"live_winner_{n}")
            if st.button("Save to the draft log", type="primary", disabled=winner is None):
                try:
                    series.games.append(draft.to_game(pick_players, winner))
                    del st.session_state["live"]
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


# --------------------------------------------------------------------------- draft log

with tab_draft:
    st.subheader("Games played")
    if not series.games:
        st.caption("No games yet.")
    for g in series.games:
        with st.container(border=True):
            st.markdown(f"**Game {g.number}** · winner: **{g.winner or '-'}**")
            for t in series.teams:
                picks = [g.picks.get(t.name, {}).get(p.name) for p in t.players]
                bans = g.bans.get(t.name, [])
                c1, c2 = st.columns([3, 2])
                c1.markdown(f"{html.escape(t.name)} picks" + champ_row([c for c in picks if c]),
                            unsafe_allow_html=True)
                c2.markdown(f"{html.escape(t.name)} bans" + champ_row([c for c in bans if c], lambda c: "locked"),
                            unsafe_allow_html=True)
    if series.games and st.button("Undo last game"):
        series.games.pop()
        st.rerun()

    if remaining:
        n = remaining[0]
        st.subheader(f"Enter game {n}")
        reset_note = " (final game reset: everything is unlocked)" if is_reset_game(series, n) else ""
        st.caption("Locked champions are already removed from the pick lists." + reset_note)
        all_ids = db.sorted_ids()
        with st.form(f"game_{n}", clear_on_submit=False):
            picks: dict[str, dict[str, str | None]] = {}
            bans: dict[str, list[str]] = {}
            for t in series.teams:
                locked = locked_for(series, t.name, n)
                st.markdown(f"**{t.name}**")
                cols = st.columns(len(t.players) + 1)
                picks[t.name] = {}
                for col, p in zip(cols, t.players):
                    pool_first = sorted(p.champions(), key=NAME) + [c for c in all_ids if c not in p.pool]
                    options = [c for c in pool_first if c not in locked]
                    choice = col.selectbox(f"{p.role} · {p.name}", options, index=None, format_func=NAME,
                                           key=f"pick|{n}|{t.name}|{p.name}", placeholder="pick")
                    picks[t.name][p.name] = choice
                bans[t.name] = cols[-1].multiselect("Bans", all_ids, format_func=NAME, max_selections=5,
                                                    key=f"ban|{n}|{t.name}")
            winner = st.radio("Winner", team_names, horizontal=True, index=None, key=f"winner|{n}")
            submitted = st.form_submit_button("Save game", type="primary")
        if submitted:
            game = Game(n, {t: {p: c for p, c in ps.items() if c} for t, ps in picks.items()}, bans, winner)
            problems = validate_game(series, game, db.ids())
            missing = [f"{t} {p}" for t, ps in picks.items() for p, c in ps.items() if not c]
            if missing:
                problems.append("Missing picks: " + ", ".join(missing) + ".")
            if not winner:
                problems.append("Choose the winner.")
            if problems:
                for msg in problems:
                    st.error(msg)
            else:
                series.games.append(game)
                st.success(f"Game {n} saved.")
                st.rerun()


# --------------------------------------------------------------------------- planner

with tab_plan:
    st.subheader("Series planner")
    st.write(
        "Pencil in picks for the games still to come. Fearless Forge checks the whole plan at once and "
        "tells you if any player runs out of champions later in the series."
    )
    if not remaining:
        st.info("No games left to plan.")
    else:
        plan_teams = [us] + ([them] if st.toggle("Also plan the opponent's likely picks", False) else [])
        show_all = st.toggle("Allow champions outside the player's pool", False)
        plan_before = current_plan()
        for tname in plan_teams:
            team = series.team(tname)
            st.markdown(f"**{tname}**")
            header = st.columns([2] + [3] * len(remaining))
            header[0].markdown("Player")
            for i, g in enumerate(remaining):
                header[i + 1].markdown(f"Game {g}" + (" (reset)" if is_reset_game(series, g) else ""))
            for p in team.players:
                row = st.columns([2] + [3] * len(remaining))
                row[0].markdown(f"{html.escape(p.name)}  \n{p.role}")
                for i, g in enumerate(remaining):
                    locked = locked_for(series, tname, g)
                    base = sorted(p.champions(include_practice), key=NAME)
                    if show_all:
                        base += [c for c in db.sorted_ids() if c not in base]
                    key = f"plan|{tname}|{p.name}|{g}"
                    current = st.session_state.get(key)
                    options = [c for c in base if c not in locked]
                    if current and current not in options:
                        options.append(current)
                    row[i + 1].selectbox(f"{p.name} game {g}", options, index=None, key=key, format_func=NAME,
                                         placeholder="—", label_visibility="collapsed")

        plan = current_plan()
        errors, warns = validate_plan(series, plan)
        for e in errors:
            st.error(e)
        for w in warns:
            st.warning(w)

        report = check_team(series, us, plan, include_practice=include_practice)
        status_box(report, f"{us} with this plan")
        for sf in report.shortfalls:
            st.markdown(f"🛑 {sf.explain(NAME)}")
        for champ, sfs in report.breakers.items():
            st.markdown(f"⚠️ If {them} picks **{NAME(champ)}** first: " + " ".join(sf.explain(NAME) for sf in sfs))

        if report.assignment:
            st.markdown("**One way to fill the open slots** (planned picks in bold):")
            table = {}
            for p in series.team(us).players:
                row = {}
                for g in remaining:
                    s = Slot(us, p.name, g)
                    if s in plan:
                        row[f"Game {g}"] = f"**{NAME(plan[s])}**"
                    elif s in report.assignment:
                        row[f"Game {g}"] = NAME(report.assignment[s])
                    else:
                        row[f"Game {g}"] = "❌ nothing left"
                table[p.name] = row
            st.table(pd.DataFrame(table).T)

            def fill_suggestion(assignment: dict[Slot, str]) -> None:
                for slot, champ in assignment.items():
                    st.session_state[f"plan|{slot.team}|{slot.player}|{slot.game}"] = champ

            st.button("Fill empty cells with this suggestion", on_click=fill_suggestion,
                      args=(dict(report.assignment),))
        if plan:
            st.button("Clear plan", on_click=clear_plan)


# --------------------------------------------------------------------------- scouting

with tab_scout:
    plan = current_plan()
    their_history = tendencies(st.session_state.history, them)
    if not their_history.games:
        their_history = None
    if not remaining:
        st.info("Nothing to analyse: the series is over.")
    else:
        next_game = remaining[0]
        st.subheader(f"Bans for game {next_game}")
        st.write(
            "A ban lasts one game, so it can't take a champion away for the series. It can cover every "
            "champion a thin pool has left, and then that player has to play something off their pool."
        )
        theirs_out = ban_outs(series, them, include_practice=include_practice)
        sure = [b for b in theirs_out if b.first_phase]
        dodgeable = [b for b in theirs_out if not b.first_phase]
        for b in sure:
            with st.container(border=True):
                st.markdown(
                    f"**Ban out {html.escape(b.player)}** ({b.role}) · {plural(len(b.bans), 'ban')} · "
                    f"{html.escape(b.player)} has nothing from their pool left for game {b.game}."
                    + champ_row(b.bans),
                    unsafe_allow_html=True,
                )
                if b.shared:
                    st.caption("Your team loses these for this game too: " + ", ".join(NAME(c) for c in b.shared))
                if their_history:
                    notes = [f"{NAME(c)}: {note}" for c in b.bans if (note := evidence(their_history, c))]
                    if notes:
                        st.caption(f"History ({their_history.series} series): " + " · ".join(notes))
        if not sure:
            st.success(f"No {them} player can be banned out with the first {FIRST_PHASE_BANS} bans.")
        if dodgeable:
            st.caption(
                f"These need 4-5 bans. Bans 4 and 5 come after the first {FIRST_PHASE_BANS} picks each, so "
                f"{them} can dodge them by picking that player early: "
                + "; ".join(f"{b.player} ({', '.join(NAME(c) for c in b.bans)})" for b in dodgeable)
            )

        st.subheader(f"Deny targets against {them} (rest of the series)")
        st.write(
            f"For every champion {them} can still use, Fearless Forge removes it for the rest of the series "
            "and re-checks their whole plan. Champions whose loss leaves a slot they can't fill, or squeezes a "
            "thin pool, rank first."
        )
        st.caption(how_to_deny(series))
        for champ in key_picks(series, us, plan, include_practice=include_practice):
            st.success(
                f"**Key pick: {NAME(champ)}.** It is one of your thin spots and one of theirs. "
                f"Picking it early protects your plan and breaks theirs."
            )
        targets = pressure_targets(series, them, plan, include_practice=include_practice, top_k=10, namer=NAME)
        for t in targets:
            with st.container(border=True):
                c1, c2 = st.columns([1, 6])
                c1.markdown(champ_row([t.champion]), unsafe_allow_html=True)
                badge = " · ✅ **you can play it** - pick it to deny it" if (
                    t.we_can_play and series.rule.mode is Mode.HARD) else ""
                note = evidence(their_history, t.champion) if their_history else None
                history_line = f"  \n*History: {note}*" if note else ""
                c2.markdown(f"**{NAME(t.champion)}** · pressure score {t.score:g}{badge}  \n{t.explanation}"
                            + history_line)

        st.subheader(f"Your weak spots ({us})")
        ours = check_team(series, us, plan, include_practice=include_practice)
        our_out = [b for b in ban_outs(series, us, include_practice=include_practice) if b.first_phase]
        for champ, sfs in ours.breakers.items():
            st.markdown(f"⚠️ **{NAME(champ)}**: if {them} takes it, " + " ".join(sf.explain(NAME) for sf in sfs))
        for b in our_out:
            st.markdown(
                f"⚠️ **{html.escape(b.player)}** can be banned out in game {b.game} with "
                f"{plural(len(b.bans), 'ban')}: " + ", ".join(NAME(c) for c in b.bans)
                + ". Have an off-pool option ready."
            )
        if not ours.breakers and not our_out:
            st.success(f"No single {them} pick breaks your plan, and none of your players can be banned out.")


# --------------------------------------------------------------------------- scouting from past drafts

with tab_history:
    st.subheader("Scouting from past drafts")
    st.write(
        "Load the drafts of earlier series, one row per team per game. Fearless Forge shows what a team "
        "repeats and how its picks change once a series reaches game 3, 4 or 5. Every number comes with "
        "the sample it is based on."
    )
    history = st.session_state.history
    source = st.session_state.get("history_source", "demo")
    c1, c2 = st.columns([3, 2])
    hist_upload = c1.file_uploader("Load a draft history CSV", type=["csv"], key="history_upload")
    if hist_upload is not None and st.session_state.get("loaded_history") != hist_upload.file_id:
        try:
            st.session_state.history = read_history_csv(hist_upload.getvalue().decode("utf-8-sig"), db)
            st.session_state.history_source = hist_upload.name
            st.session_state.loaded_history = hist_upload.file_id
            st.rerun()
        except PoolImportError as exc:
            st.error("Could not read that history:\n\n" + str(exc).replace("\n", "  \n"))
    c2.download_button("Download the demo history CSV", SAMPLE_HISTORY.read_text(encoding="utf-8"),
                       "sample_history.csv", "text/csv")
    if series.games:
        c2.download_button(
            "Download this series as draft history",
            write_history_csv(series_to_history(series, "this-series"), NAME),
            "this-series_history.csv",
            "text/csv",
        )
    if source == "demo":
        st.caption("Showing the demo history: made-up past series for the two demo teams.")
    else:
        st.caption(f"Showing {source}.")

    teams_in_history = sorted({g.team for g in history})
    if not teams_in_history:
        st.info("No games in this history file.")
    else:
        default = them if them in teams_in_history else teams_in_history[0]
        scout_team = st.selectbox("Team to scout", teams_in_history, index=teams_in_history.index(default),
                                  key="scout_team")
        t = tendencies(history, scout_team)
        st.markdown(
            f"**Sample:** {plural(t.games, 'game')} in {t.series} series, {t.wins} won · "
            + " · ".join(f"game {n}: {c}" for n, c in t.games_by_number.items())
        )
        found = insights(t, NAME)
        st.markdown("**What repeats**")
        if found:
            st.markdown("\n".join(f"- {line}" for line in found))
        else:
            st.caption("Nothing repeats often enough to call it a habit yet.")

        st.markdown("**Picks by role** (number of series the champion was picked in)")
        for role, tallies in t.series_picks_by_role.items():
            if tallies:
                st.markdown(
                    f"{role}" + champ_row_counts([(x.champion, f"{NAME(x.champion)} {x.count}/{x.of}") for x in tallies]),
                    unsafe_allow_html=True,
                )
        st.markdown(f"**First-phase bans** (number of games out of {t.games})")
        st.markdown(champ_row_counts([(x.champion, f"{NAME(x.champion)} {x.count}/{x.of}")
                                      for x in t.first_phase_bans[:10]]), unsafe_allow_html=True)
        st.markdown("**Picks by game number**: how the draft shifts as Fearless locks build up")
        for n, tallies in t.picks_by_number.items():
            st.markdown(f"Game {n} ({plural(t.games_by_number[n], 'game')})"
                        + champ_row_counts([(x.champion, f"{NAME(x.champion)} {x.count}") for x in tallies]),
                        unsafe_allow_html=True)

        if scout_team in team_names:
            pools = pools_from_history(history, scout_team)
            st.caption(
                f"Pools from history: played 3+ times = main, twice = ok, once = practice. Adding them keeps "
                f"the current {scout_team} champions and only raises tiers."
            )

            def add_history_pools(team_name: str = scout_team, found_pools=pools) -> None:
                changes = merge_pools(st.session_state.series.team(team_name), found_pools)
                st.session_state.history_merge_msg = (
                    "Added to the pools: " + "; ".join(changes) if changes
                    else f"The {team_name} pools already had every champion from the history. Tiers were updated."
                )

            st.button(f"Add history champions to the {scout_team} pools", on_click=add_history_pools)
            if msg := st.session_state.pop("history_merge_msg", None):
                st.success(msg)


# --------------------------------------------------------------------------- setup

with tab_setup:
    st.subheader("Series setup")
    st.write("Edit the champion pools below, or upload a CSV with columns "
             "`team, player, role, champion, tier` (tier is main, ok or practice).")
    c1, c2 = st.columns(2)
    c1.download_button("Download pools as CSV", write_pools_csv(series.teams), "pools.csv", "text/csv")
    c2.download_button("Download demo CSV", SAMPLE_POOLS.read_text(encoding="utf-8"), "sample_pools.csv", "text/csv")

    best_of = st.radio("Format", [1, 3, 5, 7], index=[1, 3, 5, 7].index(series.best_of),
                       format_func=lambda b: f"Best of {b}", horizontal=True)

    rows = [
        {"team": t.name, "player": p.name, "role": p.role, "champion": NAME(c), "tier": tier}
        for t in series.teams for p in t.players for c, tier in p.pool.items()
    ]
    edited = st.data_editor(
        pd.DataFrame(rows, columns=["team", "player", "role", "champion", "tier"]),
        num_rows="dynamic",
        width="stretch",
        height=380,
        column_config={
            "role": st.column_config.SelectboxColumn(options=list(ROLES), required=True),
            "champion": st.column_config.SelectboxColumn(options=[NAME(c) for c in db.sorted_ids()], required=True),
            "tier": st.column_config.SelectboxColumn(options=list(TIERS), required=True),
        },
        key="pool_editor",
    )
    upload = st.file_uploader("…or upload a pool CSV", type=["csv"], key="pool_upload")

    def apply_teams(teams, new_best_of: int) -> None:
        names = {t.name for t in teams}
        keep_games = series.games
        problems = []
        if len(keep_games) > new_best_of:
            problems.append("more games were played than the new format allows")
        for g in keep_games:
            for tname, ps in g.picks.items():
                if tname not in names:
                    problems.append(f"team {tname} no longer exists")
                    break
                team = next(t for t in teams if t.name == tname)
                for pname in ps:
                    if pname not in {p.name for p in team.players}:
                        problems.append(f"{tname} {pname} no longer exists")
        if problems:
            keep_games = []
            st.warning("Played games were cleared because " + "; ".join(sorted(set(problems))) + ".")
        new = Series(new_best_of, teams, keep_games, series.rule)
        st.session_state.series = new
        clear_plan()
        st.success("Series updated.")

    if st.button("Apply changes", type="primary"):
        try:
            if upload is not None:
                text = upload.getvalue().decode("utf-8-sig")
            else:
                text = edited.fillna("").to_csv(index=False)
            apply_teams(read_pools_csv(text, db), best_of)
            st.rerun()
        except PoolImportError as exc:
            st.error("Could not use these pools:\n\n" + str(exc).replace("\n", "  \n"))
        except ValueError as exc:
            st.error(str(exc))

    if st.button("Start a fresh series with these pools (clears games)"):
        try:
            st.session_state.series = Series(best_of, [*series.teams], [], series.rule)
            clear_plan()
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))

st.divider()
st.caption(
    "Fearless Forge isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or "
    "anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated "
    "properties are trademarks or registered trademarks of Riot Games, Inc."
)
