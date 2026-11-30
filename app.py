"""Streamlit UI: one task, eight strategies, and a scoreboard that grows with every run.

Run:  uv run streamlit run app.py
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()  # before the imports below, which read CLAUDE_MODEL

from agent.llm import DEFAULT_EFFORT, DEFAULT_MODEL, FALLBACK_MODEL, ClaudeLLM
from agent.loop import TASK, RunResult, Step, estimate_tokens
from agent.modes import MODES, RunEnv

RESULTS = Path(os.environ.get("DEMO_RESULTS_DIR") or Path(__file__).parent / "results")
RUNS_FILE = RESULTS / "runs.json"
BACKUP_FILE = RESULTS / "backup.json"
BAR_COLOR = "#2a78d6"
KIND_LABEL = {"llm": "LLM call", "tool": "tool → context", "bridge": "tool in sandbox", "note": "note"}

st.set_page_config(page_title="MCP to Code Mode", page_icon="🔧", layout="wide")


# --- State ------------------------------------------------------------------
def init_state() -> None:
    defaults: dict[str, Any] = {"mode_index": 0, "task": TASK, "break_it": False, "runs": [], "last": None}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def save_runs(path: Path) -> None:
    RESULTS.mkdir(exist_ok=True)
    path.write_text(json.dumps([r.to_dict() for r in st.session_state.runs], indent=1))


def load_runs(path: Path) -> list[RunResult]:
    return [RunResult.from_dict(raw) for raw in json.loads(path.read_text())]


def set_mode(index: int) -> None:
    st.session_state.mode_index = index % len(MODES)
    st.session_state.task = TASK
    st.session_state.break_it = False


def set_task(task: str | None, break_it: bool) -> None:
    if task is not None:
        st.session_state.task = task
    st.session_state.break_it = break_it


# --- Sidebar: the mode stepper ------------------------------------------------
def sidebar() -> dict[str, Any]:
    with st.sidebar:
        st.title("MCP → Code Mode")
        st.caption("Same task, same data, same model. Only the strategy changes.")
        labels = [f"{m.number} · {m.title}" for m in MODES]
        choice = st.radio("Mode", labels, index=st.session_state.mode_index, label_visibility="collapsed")
        if labels.index(choice) != st.session_state.mode_index:
            set_mode(labels.index(choice))
            st.rerun()
        back, nxt = st.columns(2)
        back.button("← Back", width="stretch", on_click=set_mode, args=(st.session_state.mode_index - 1,))
        nxt.button("Next →", width="stretch", on_click=set_mode, args=(st.session_state.mode_index + 1,))

        card = MODES[st.session_state.mode_index].card
        st.info(f"**Fixes:** {card.fixes}\n\n**How:** {card.how}\n\n**Limit:** {card.limitation}")

        st.divider()
        source = st.radio(
            "GitHub",
            ["mock", "real"],
            horizontal=True,
            format_func=lambda s: "Mock (offline)" if s == "mock" else "Real (throwaway repo)",
        )
        if source == "real":
            st.warning("Real mode posts real comments. Use only a throwaway repo you own.")
        model = st.text_input("Claude model", DEFAULT_MODEL)
        fallback = st.text_input("Fallback model (on overload / 429)", FALLBACK_MODEL)
        efforts = ["low", "medium", "high"]
        effort = st.selectbox(
            "Effort", efforts, index=efforts.index(DEFAULT_EFFORT) if DEFAULT_EFFORT in efforts else 1
        )
        sandbox = st.selectbox(
            "Code Mode sandbox",
            ["docker", "local"],
            format_func=lambda s: "Docker (no network)" if s == "docker" else "Local (UNSAFE, rehearsal)",
        )

        st.divider()
        st.subheader("Results")
        c1, c2 = st.columns(2)
        if c1.button("Save backup", width="stretch", disabled=not st.session_state.runs):
            save_runs(BACKUP_FILE)
            st.toast(f"Saved {len(st.session_state.runs)} runs to results/backup.json")
        if c2.button("Load backup", width="stretch", disabled=not BACKUP_FILE.exists()):
            st.session_state.runs = load_runs(BACKUP_FILE)
            st.session_state.last = st.session_state.runs[-1] if st.session_state.runs else None
            st.rerun()
        if st.button("Clear scoreboard", width="stretch"):
            st.session_state.runs, st.session_state.last = [], None
            st.rerun()
    return {
        "source": source,
        "model": model.strip(),
        "fallback": fallback.strip() or None,
        "effort": effort,
        "sandbox": sandbox,
    }


# --- Trace and context viewer ------------------------------------------------
def trace_frame(steps: list[Step]) -> pd.DataFrame:
    rows = [
        {
            "#": i + 1,
            "step": KIND_LABEL.get(s.kind, s.kind),
            "name": s.name,
            "input tok": s.input_tokens or None,
            "output tok": s.output_tokens or None,
            "cached tok": s.cached_tokens or None,
            "result tok": s.result_tokens or None,
            "detail": ("ERROR " if s.error else "") + s.detail,
        }
        for i, s in enumerate(steps)
    ]
    return pd.DataFrame(rows)


def show_trace(target: Any, steps: list[Step]) -> None:
    if steps:
        target.dataframe(trace_frame(steps), hide_index=True, width="stretch")


def tiles(target: Any, run: RunResult) -> None:
    cols = target.columns(5)
    cols[0].metric("LLM calls", run.llm_calls)
    cols[1].metric("Input tokens", f"{run.input_tokens:,}")
    cols[2].metric("Tool-result tokens", f"{run.tool_result_tokens:,}", help="Estimated (≈4 chars per token)")
    cols[3].metric("Cached tokens", f"{run.cached_tokens:,}", help="Input tokens read from the prompt cache")
    cols[4].metric("Seconds", f"{run.seconds:.1f}")


def context_viewer(run: RunResult) -> None:
    ctx = run.context
    if not ctx:
        return
    tools_json = json.dumps(ctx["tools"])
    history_json = json.dumps(ctx["contents"])
    title = f"Context viewer: the largest call ({run.context_tokens:,} input tokens)"
    with st.expander(title):
        a, b, c = st.columns(3)
        a.metric("System prompt", f"≈{estimate_tokens(ctx['system_instruction']):,} tok")
        b.metric(f"Tool specs ({len(ctx['tools'])})", f"≈{estimate_tokens(tools_json):,} tok")
        c.metric(f"History ({len(ctx['contents'])} messages)", f"≈{estimate_tokens(history_json):,} tok")
        st.markdown("**System prompt**")
        st.code(ctx["system_instruction"], language=None, wrap_lines=True)
        st.markdown(f"**Tool specs sent on this call** ({len(tools_json):,} characters)")
        st.code(json.dumps(ctx["tools"], indent=1), language="json", height=320)
        st.markdown(f"**History** ({len(history_json):,} characters)")
        st.code(json.dumps(ctx["contents"], indent=1, ensure_ascii=False), language="json", height=320)


def code_panel(run: RunResult) -> None:
    for i, code_run in enumerate(run.code_runs, 1):
        st.markdown(f"**Script {i}** written by the model · {code_run.tool_calls} tool calls through the bridge")
        st.code(code_run.code, language="python")
        st.markdown("Printed output (the only part that returns to the model)")
        st.code(code_run.output or "(nothing printed)", language=None, wrap_lines=True)
        if code_run.error:
            st.error(code_run.error)


def outcome(run: RunResult) -> None:
    if run.error:
        st.error(f"Run failed: {run.error}")
    if run.correct is True:
        st.success(f"✅ Correct: {run.check_detail}")
    elif run.correct is False:
        st.error(f"❌ Not correct: {run.check_detail or 'see the trace'}")
    else:
        st.info(f"ℹ️ {run.check_detail or 'Not checked'}")
    if run.answer:
        st.markdown("**Final answer**")
        st.markdown(run.answer)


# --- Scoreboard ----------------------------------------------------------------
def scoreboard(runs: list[RunResult]) -> None:
    st.subheader("Scoreboard")
    if not runs:
        st.caption("Run a mode to start the chart.")
        return
    table = pd.DataFrame([{"run": i + 1, **r.metrics()} for i, r in enumerate(runs)])
    table["label"] = table["run"].map(lambda n: f"#{n}") + " · " + table["mode"]
    chart = (
        alt.Chart(table)
        .mark_bar(color=BAR_COLOR, cornerRadiusEnd=4, height={"band": 0.7})
        .encode(
            x=alt.X(
                "input tokens:Q",
                title="Input tokens (all LLM calls in the run)",
                axis=alt.Axis(grid=True, gridOpacity=0.25),
            ),
            y=alt.Y("label:N", sort=None, title=None, axis=alt.Axis(labelLimit=320)),
            tooltip=[
                alt.Tooltip("mode:N"),
                alt.Tooltip("input tokens:Q", format=","),
                alt.Tooltip("LLM calls:Q"),
                alt.Tooltip("tool calls:Q"),
                alt.Tooltip("tool-result tokens:Q", format=","),
                alt.Tooltip("seconds:Q"),
                alt.Tooltip("correct:N"),
            ],
        )
    )
    labels = chart.mark_text(align="left", dx=4, color="gray").encode(text=alt.Text("input tokens:Q", format=","))
    st.altair_chart((chart + labels).properties(height=max(120, 34 * len(table))), width="stretch")
    st.dataframe(table.drop(columns=["label"]), hide_index=True, width="stretch")


# --- Page ----------------------------------------------------------------------
def main() -> None:
    init_state()
    settings = sidebar()
    mode = MODES[st.session_state.mode_index]

    st.header(f"Mode {mode.number}: {mode.title}")
    st.text_area("Task", key="task", height=80)
    buttons = st.columns(len(mode.break_its) + 1)
    buttons[0].button("Default task", on_click=set_task, args=(TASK, False), width="stretch")
    for col, brk in zip(buttons[1:], mode.break_its, strict=True):
        col.button(f"Break it: {brk.label}", on_click=set_task, args=(brk.prompt, True), width="stretch")
    if st.session_state.break_it:
        st.caption("🔨 This run is a *break it* run: watch what the strategy cannot do.")

    run_clicked = st.button("▶ Run", type="primary")
    tiles_box = st.empty()
    trace_box = st.empty()

    if run_clicked:
        try:
            llm = ClaudeLLM(settings["model"], settings["fallback"], settings["effort"])
        except Exception as exc:  # noqa: BLE001 - e.g. no credentials: show it on screen
            st.error(f"Could not start the Claude client: {exc}")
            st.stop()
        live: list[Step] = []

        def on_step(step: Step, partial: RunResult) -> None:
            live.append(step)
            tiles(tiles_box.container(), partial)
            show_trace(trace_box, live)

        env = RunEnv(llm, source=settings["source"], sandbox=settings["sandbox"], on_step=on_step)
        with st.spinner(f"Running mode {mode.number}…"):
            result = asyncio.run(mode.run(st.session_state.task, env, st.session_state.break_it))
        st.session_state.runs.append(result)
        st.session_state.last = result
        save_runs(RUNS_FILE)

    last: RunResult | None = st.session_state.last
    if last is not None:
        tiles(tiles_box.container(), last)
        show_trace(trace_box, last.steps)
        st.caption(f"Showing: run of mode {last.label} · model {last.model or '?'}")
        outcome(last)
        if last.code_runs:
            code_panel(last)
        context_viewer(last)

    st.divider()
    scoreboard(st.session_state.runs)


main()
