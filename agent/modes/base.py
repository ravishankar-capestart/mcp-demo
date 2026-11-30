"""The strategy interface: every mode is `run(task) -> RunResult` against the same MCP server."""

from __future__ import annotations

import time
import traceback
from dataclasses import dataclass
from typing import ClassVar

from agent.checker import check_run
from agent.llm import LLM
from agent.loop import Recorder, RunResult, StepCallback
from agent.mcp_client import GitHubMCP, ToolOutput, ToolSpec

SCOPED_TOOLS = ["list_issues", "get_issue", "add_issue_comment", "update_issue"]


@dataclass
class RunEnv:
    llm: LLM
    source: str = "mock"  # "mock" | "real"
    sandbox: str = "docker"  # Code Mode backend: "docker" | "local" (unsafe, rehearsal only)
    on_step: StepCallback | None = None


@dataclass(frozen=True)
class BreakIt:
    label: str
    prompt: str | None = None  # None: the break is an option of the mode, not a new prompt


@dataclass(frozen=True)
class Card:
    fixes: str
    how: str
    limitation: str


class Mode:
    number: ClassVar[int]
    title: ClassVar[str]
    card: ClassVar[Card]
    break_its: ClassVar[tuple[BreakIt, ...]] = ()
    composite: ClassVar[bool] = False

    async def run(self, task: str, env: RunEnv, break_it: bool = False) -> RunResult:
        result = RunResult(self.number, self.title, task, break_it=break_it)
        rec = Recorder(result, env.on_step)
        start = time.perf_counter()
        try:
            async with GitHubMCP(env.source, composite=self.composite) as mcp:
                await mcp.admin("reset")
                result.answer = await self.execute(task, mcp, env, rec, break_it)
                state = await mcp.admin("state")
                check = check_run(task, state, result.answer)
                result.correct, result.check_detail = check.correct, check.detail
        except Exception as exc:  # noqa: BLE001 - any failure is shown on stage instead of crashing the UI
            result.error = f"{type(exc).__name__}: {exc}"
            result.correct = False if result.correct is None else result.correct
            rec.note("Run failed: " + "".join(traceback.format_exception_only(exc)).strip())
        finally:
            result.seconds = time.perf_counter() - start
        return result

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        raise NotImplementedError


def pick(tools: list[ToolSpec], names: list[str]) -> list[ToolSpec]:
    by_name = {t.name: t for t in tools}
    return [by_name[n] for n in names if n in by_name]


def unknown_tool(name: str) -> ToolOutput:
    return ToolOutput(f"Unknown tool '{name}': it is not available to you.", True)
