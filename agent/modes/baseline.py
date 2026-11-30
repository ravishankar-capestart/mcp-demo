"""Mode 0: the traditional way. Every tool spec on every call, raw results into the history."""

from __future__ import annotations

from agent.loop import BASE_SYSTEM, Recorder, tool_loop
from agent.mcp_client import GitHubMCP
from agent.modes.base import Card, Mode, RunEnv


class Baseline(Mode):
    number = 0
    title = "Baseline"
    card = Card(
        fixes="Nothing: this is the bill we start from.",
        how="All ~90 tool specs on every call; raw JSON results appended to the history.",
        limitation="Tens of thousands of tokens per call, most of them never used.",
    )

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        tools = await mcp.tools()
        return await tool_loop(env.llm, BASE_SYSTEM, task, rec, lambda _turn: tools, mcp.call)
