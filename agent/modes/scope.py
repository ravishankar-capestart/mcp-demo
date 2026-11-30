"""Mode 1: scope the tools. The agent config lists only the 4 issue tools it needs."""

from __future__ import annotations

from typing import Any

from agent.checker import CI_TASK
from agent.loop import BASE_SYSTEM, Recorder, tool_loop
from agent.mcp_client import GitHubMCP, ToolOutput
from agent.modes.base import SCOPED_TOOLS, BreakIt, Card, Mode, RunEnv, pick, unknown_tool


class Scope(Mode):
    number = 1
    title = "Scope tools"
    card = Card(
        fixes="Spec tokens: the model sees 4 tools instead of ~90.",
        how="Agent config allow-lists list_issues, get_issue, add_issue_comment, update_issue.",
        limitation="Anything outside the list is impossible: no CI, no PRs.",
    )
    break_its = (BreakIt("CI question (no Actions tools)", CI_TASK),)

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        tools = pick(await mcp.tools(), SCOPED_TOOLS)
        allowed = {t.name for t in tools}

        async def call(name: str, args: dict[str, Any]) -> ToolOutput:
            return await mcp.call(name, args) if name in allowed else unknown_tool(name)

        return await tool_loop(env.llm, BASE_SYSTEM, task, rec, lambda _turn: tools, call)
