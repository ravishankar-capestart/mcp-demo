import pytest

from agent.loop import TASK, RunResult
from agent.modes import MODES, RunEnv
from agent.modes.compact import trim_text
from agent.modes.routing import parse_route
from tests.fake_llm import ScriptedLLM


async def run(number: int, task: str = TASK, break_it: bool = False) -> RunResult:
    return await MODES[number].run(task, RunEnv(ScriptedLLM(), sandbox="local"), break_it)


@pytest.mark.parametrize("number", range(8))
async def test_every_mode_completes_the_triage_task(number: int):
    result = await run(number)
    assert result.error is None, result.error
    assert result.correct is True, result.check_detail
    assert result.llm_calls >= 1


async def test_scoping_cuts_input_tokens_against_the_baseline():
    baseline, scoped = await run(0), await run(1)
    assert scoped.input_tokens < baseline.input_tokens / 5


async def test_compact_results_cut_tool_result_tokens():
    scoped, compact = await run(1), await run(5)
    assert compact.tool_result_tokens < scoped.tool_result_tokens / 3


async def test_composite_tool_needs_a_single_tool_call():
    assert (await run(6)).tool_calls == 1


async def test_code_mode_keeps_tool_results_out_of_the_context():
    baseline, code = await run(0), await run(7)
    assert code.tool_calls == 8  # search + execute + 6 bridge calls
    assert code.tool_result_tokens < baseline.tool_result_tokens / 4
    assert code.code_runs and "import github" in code.code_runs[0].code
    assert [s.kind for s in code.steps].count("bridge") == 6


async def test_tool_search_adds_round_trips():
    scoped, search = await run(1), await run(2)
    assert search.llm_calls > scoped.llm_calls


async def test_routing_makes_a_router_call_first():
    result = await run(3)
    assert result.steps[0].name == "Router call"


async def test_caching_break_it_notes_the_reshuffle():
    result = await run(4, break_it=True)
    assert any("reshuffled" in s.name for s in result.steps)


async def test_results_round_trip_through_json():
    result = await run(1)
    again = RunResult.from_dict(result.to_dict())
    assert again.metrics() == result.metrics()


def test_trimmer_keeps_only_number_title_created_at():
    text = '[{"number": 7, "title": "x", "created_at": "2025", "body": "long", "user": {"login": "a"}}]'
    assert trim_text(text) == '[{"number":7,"title":"x","created_at":"2025"}]'


def test_router_parsing_defaults_to_issues():
    assert parse_route("ci") == "ci"
    assert parse_route("The prs agent.") == "prs"
    assert parse_route("???") == "issues"


async def test_caching_reads_the_stable_prefix_from_the_cache():
    assert (await run(4)).cached_tokens > 0
    assert (await run(0)).cached_tokens == 0


async def test_caching_break_it_misses_the_cache():
    assert (await run(4, break_it=True)).cached_tokens == 0
