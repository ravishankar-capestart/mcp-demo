"""Keyword search over the tool catalog, used by Tool search (mode 2) and Code Mode (mode 7)."""

from __future__ import annotations

import re

from agent.mcp_client import ToolSpec

_STOP = {
    "a",
    "an",
    "the",
    "to",
    "for",
    "in",
    "of",
    "on",
    "and",
    "or",
    "with",
    "my",
    "me",
    "i",
    "all",
    "get",
    "tool",
    "tools",
}


def _words(text: str) -> set[str]:
    out = set()
    for word in re.findall(r"[a-z]+", text.lower().replace("_", " ")):
        if word in _STOP:
            continue
        out.add(word[:-1] if len(word) > 3 and word.endswith("s") else word)
    return out


def search_tools(tools: list[ToolSpec], query: str, limit: int = 5) -> list[ToolSpec]:
    wanted = _words(query)
    scored = []
    for index, tool in enumerate(tools):
        score = 3 * len(wanted & _words(tool.name)) + len(wanted & _words(tool.description))
        if score:
            scored.append((-score, index, tool))
    return [tool for _, _, tool in sorted(scored)[:limit]]


SEARCH_SPEC = ToolSpec(
    "search_tools",
    "Search the GitHub tool catalog by keywords (for example 'list issues' or 'comment on issue'). "
    "Returns matching tool names and descriptions; the matching tools become callable on your next turn.",
    {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "A few keywords for what you need"}},
        "required": ["query"],
    },
)
