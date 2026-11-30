"""Mode 6: a composite tool. The server adds triage_bugs(owner, repo, count) that does the whole job."""

from __future__ import annotations

from typing import Any

from agent.checker import PR_TRIAGE_TASK
from agent.loop import BASE_SYSTEM, Recorder, tool_loop
from agent.mcp_client import GitHubMCP, ToolOutput
from agent.modes.base import SCOPED_TOOLS, BreakIt, Card, Mode, RunEnv, pick, unknown_tool


class Composite(Mode):
    number = 6
    title = "Composite tool"
    card = Card(
        fixes="Round trips and payloads: one call does the whole workflow on the server.",
        how="The mock server adds triage_bugs(owner, repo, count) next to the 4 issue tools.",
        limitation="Only the workflows someone built a tool for: 'triage PRs' has no tool.",
    )
    break_its = (BreakIt("Triage the oldest PRs instead (no such tool)", PR_TRIAGE_TASK),)
    composite = True

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        tools = pick(await mcp.tools(), [*SCOPED_TOOLS, "triage_bugs"])
        allowed = {t.name for t in tools}

        async def call(name: str, args: dict[str, Any]) -> ToolOutput:
            return await mcp.call(name, args) if name in allowed else unknown_tool(name)

        return await tool_loop(env.llm, BASE_SYSTEM, task, rec, lambda _turn: tools, call)
