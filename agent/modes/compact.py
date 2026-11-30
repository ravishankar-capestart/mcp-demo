"""Mode 5: compact results. Server-side filters plus a client trimmer on every result."""

from __future__ import annotations

import json
from typing import Any

from agent.checker import SUMMARY_TASK
from agent.loop import BASE_SYSTEM, Recorder, tool_loop
from agent.mcp_client import GitHubMCP, ToolOutput
from agent.modes.base import SCOPED_TOOLS, BreakIt, Card, Mode, RunEnv, pick, unknown_tool

KEEP = ("number", "title", "created_at")

SYSTEM = BASE_SYSTEM + (
    " Use the server-side filters (state, labels, sort, direction, perPage) so the server returns only "
    "what you need. Results are trimmed to number, title and created_at."
)


def trim(value: Any) -> Any:
    """Keep only number, title and created_at from issue-like objects; leave other values alone."""
    if isinstance(value, list):
        return [trim(v) for v in value]
    if isinstance(value, dict):
        if "number" in value:
            return {k: value[k] for k in KEEP if k in value}
        if "items" in value and isinstance(value["items"], list):
            return {"total_count": value.get("total_count"), "items": trim(value["items"])}
        if "body" in value and "id" in value:  # a new comment: just confirm it
            return {"id": value["id"], "created": True}
    return value


def trim_text(text: str) -> str:
    try:
        return json.dumps(trim(json.loads(text)), separators=(",", ":"))
    except ValueError:
        return text


class Compact(Mode):
    number = 5
    title = "Compact results"
    card = Card(
        fixes="Result tokens: only the fields the task needs enter the context.",
        how="Server-side filters (state, labels, perPage) plus a trimmer keeping number, title, created_at.",
        limitation="Whatever was trimmed is gone: ask about the bug bodies and it cannot answer.",
    )
    break_its = (BreakIt("Summarise the bug reports (bodies trimmed)", SUMMARY_TASK),)

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        tools = pick(await mcp.tools(), SCOPED_TOOLS)
        allowed = {t.name for t in tools}

        async def call(name: str, args: dict[str, Any]) -> ToolOutput:
            if name not in allowed:
                return unknown_tool(name)
            output = await mcp.call(name, args)
            return output if output.is_error else ToolOutput(trim_text(output.text), False)

        return await tool_loop(env.llm, SYSTEM, task, rec, lambda _turn: tools, call)
