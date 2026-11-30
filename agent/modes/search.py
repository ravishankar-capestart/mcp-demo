"""Mode 2: tool search. The model starts with one meta-tool and loads tools as it finds them."""

from __future__ import annotations

import json
from typing import Any

from agent.checker import VAGUE_TASK
from agent.loop import BASE_SYSTEM, Recorder, tool_loop
from agent.mcp_client import GitHubMCP, ToolOutput, ToolSpec
from agent.modes.base import BreakIt, Card, Mode, RunEnv, unknown_tool
from agent.tool_search import SEARCH_SPEC, search_tools

SYSTEM = BASE_SYSTEM + (
    " You start with only the search_tools tool. Search for the tools you need; the matches become "
    "callable on your next turn."
)


class Search(Mode):
    number = 2
    title = "Tool search"
    card = Card(
        fixes="Spec tokens without hand-picking: tools load only when searched for.",
        how="One meta-tool, search_tools(query); its matches are added to the next call.",
        limitation="An extra round trip, and a vague request finds the wrong tools.",
    )
    break_its = (BreakIt("Vague request", VAGUE_TASK),)

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        catalog = await mcp.tools()
        loaded: dict[str, ToolSpec] = {}

        async def call(name: str, args: dict[str, Any]) -> ToolOutput:
            if name == SEARCH_SPEC.name:
                matches = search_tools(catalog, str(args.get("query", "")))
                loaded.update({t.name: t for t in matches})
                found = [{"name": t.name, "description": t.description} for t in matches]
                return ToolOutput(json.dumps(found) if found else "No matching tools.", False)
            if name in loaded:
                return await mcp.call(name, args)
            return unknown_tool(name)

        return await tool_loop(env.llm, SYSTEM, task, rec, lambda _turn: [SEARCH_SPEC, *loaded.values()], call)
