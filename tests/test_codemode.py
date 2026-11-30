import shutil
import subprocess

import pytest

from agent.checker import check_run
from agent.loop import TASK
from agent.mcp_client import GitHubMCP, ToolSpec
from codemode.bridge import Bridge
from codemode.sandbox import Sandbox, cap_output
from codemode.stubs import generate_module, signature
from tests.fake_llm import TRIAGE_SCRIPT

LIST_ISSUES = ToolSpec(
    "list_issues",
    "List issues.",
    {
        "type": "object",
        "properties": {
            "owner": {"type": "string"},
            "repo": {"type": "string"},
            "perPage": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None},
        },
        "required": ["owner", "repo"],
    },
)


def test_signature_puts_required_params_first_and_marks_optional():
    assert signature(LIST_ISSUES) == "github.list_issues(owner: str, repo: str, perPage: int | None = None)"


def test_generated_module_for_the_whole_catalog_compiles():
    source = generate_module(
        [
            LIST_ISSUES,
            ToolSpec(
                "odd",
                "Has a keyword param.",
                {"type": "object", "properties": {"from": {"type": "string"}}, "required": ["from"]},
            ),
        ]
    )
    compile(source, "github.py", "exec")
    assert "def odd(from_: str)" in source


def test_output_is_capped():
    assert cap_output("x" * 10, limit=4).startswith("xxxx\n... [output truncated: 6")


async def run_script(backend: str, code: str, allowed: set[str] | None = None) -> tuple:
    async with GitHubMCP() as mcp:
        tools = await mcp.tools()
        bridge = Bridge(mcp, allowed if allowed is not None else {t.name for t in tools})
        result = await Sandbox(backend, timeout=60).run(code, generate_module(tools), bridge)
        state = await mcp.admin("state")
    return result, bridge, state


async def test_local_runner_completes_the_triage_task_through_the_bridge():
    result, bridge, state = await run_script("local", TRIAGE_SCRIPT)
    assert result.error is None
    assert "Commented on [7, 19, 23, 38, 44]" in result.stdout
    assert bridge.calls == 6
    assert check_run(TASK, state, "").correct is True


async def test_bridge_refuses_tools_outside_the_allowlist():
    code = "import github\ngithub.add_issue_comment(owner='demo-org', repo='api', issue_number=7, body='x')"
    result, bridge, state = await run_script("local", code, allowed={"list_issues"})
    assert "not allowed in Code Mode" in (result.error or "")
    assert bridge.calls == 0
    assert state["comments"] == {}


async def test_script_errors_come_back_as_a_short_traceback():
    result, _, _ = await run_script("local", "print('before')\n1/0")
    assert "before" in result.stdout
    assert "ZeroDivisionError" in (result.error or "")
    assert "runner.py" not in (result.error or "")


async def test_runaway_script_times_out():
    async with GitHubMCP() as mcp:
        result = await Sandbox("local", timeout=2).run("while True: pass", "", Bridge(mcp, set()))
    assert result.timed_out


def docker_ready() -> bool:
    return (
        shutil.which("docker") is not None
        and subprocess.run(["docker", "info"], capture_output=True, check=False).returncode == 0
    )


@pytest.mark.skipif(not docker_ready(), reason="Docker is not running")
async def test_docker_sandbox_completes_the_task_without_network():
    Sandbox("docker").ensure_ready()
    code = (
        TRIAGE_SCRIPT + "\nimport socket\ntry:\n    socket.create_connection(('1.1.1.1', 53), timeout=2)\n"
        "    print('NETWORK OPEN')\nexcept OSError:\n    print('network blocked')\n"
    )
    result, _, state = await run_script("docker", code)
    assert result.error is None, result.error
    assert "network blocked" in result.stdout
    assert check_run(TASK, state, "").correct is True
