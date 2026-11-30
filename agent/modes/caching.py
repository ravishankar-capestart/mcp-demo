"""Mode 4: prompt caching. Baseline plus Claude's prompt cache on a stable prefix.

Claude caches only when asked: every call sets cache_control, so the prefix (tools, then
system prompt, then history) is written to the cache once and read back on later calls at
about a tenth of the price. Caching is a prefix match, so the tool list is sorted and the
system prompt fixed. "Break it" reshuffles the tool order on every call: the tools come
first in the prefix, so every call misses and writes a new cache entry instead.
"""

from __future__ import annotations

import random

from agent.loop import BASE_SYSTEM, Recorder, tool_loop
from agent.mcp_client import GitHubMCP, ToolSpec
from agent.modes.base import BreakIt, Card, Mode, RunEnv


class Caching(Mode):
    number = 4
    title = "Prompt caching"
    card = Card(
        fixes="Price per call: repeated prefix tokens are billed as cached.",
        how="Baseline plus cache_control, with a fixed system prompt and sorted tools.",
        limitation="The context is just as big; change the tool list and the cache misses.",
    )
    break_its = (BreakIt("Change the tool order on every call (cache miss)"),)

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        tools = sorted(await mcp.tools(), key=lambda t: t.name)

        def tools_for(turn: int) -> list[ToolSpec]:
            if not break_it:
                return tools
            shuffled = list(tools)
            random.Random(turn).shuffle(shuffled)
            return shuffled

        if break_it:
            rec.note("Tool order reshuffled on every call: the cached prefix no longer matches")
        return await tool_loop(env.llm, BASE_SYSTEM, task, rec, tools_for, mcp.call, cache=True)
