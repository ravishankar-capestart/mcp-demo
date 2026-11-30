"""Drive the Streamlit page headlessly with the scripted model in place of Claude."""

import pytest
from streamlit.testing.v1 import AppTest

import agent.llm
from tests.fake_llm import ScriptedLLM


@pytest.fixture(autouse=True)
def scripted_model(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_RESULTS_DIR", str(tmp_path))
    monkeypatch.setattr(agent.llm, "ClaudeLLM", lambda *args, **kwargs: ScriptedLLM())


def run_app() -> AppTest:
    return AppTest.from_file("../app.py", default_timeout=60).run()


def test_page_renders_the_stepper_and_the_default_task():
    at = run_app()
    assert not at.exception
    assert at.header[0].value == "Mode 0: Baseline"
    assert "Triage: needs owner" in at.text_area(key="task").value


def test_next_moves_to_scope_and_running_adds_to_the_scoreboard():
    at = run_app()
    next(b for b in at.button if b.label == "Next →").click().run()
    assert at.header[0].value == "Mode 1: Scope tools"
    next(b for b in at.button if b.label == "▶ Run").click().run()
    assert not at.exception
    assert any("Correct" in s.value for s in at.success)
    assert len(at.session_state.runs) == 1


def test_break_it_loads_the_prompt():
    at = run_app()
    next(b for b in at.button if b.label == "Next →").click().run()
    next(b for b in at.button if b.label.startswith("Break it")).click().run()
    assert "CI run fail" in at.text_area(key="task").value
