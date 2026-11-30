"""A scripted stand-in for Claude so the whole pipeline runs in tests without an API key.

It plays a sensible agent for the triage task in every mode: it reads the tools it was
given and the results so far, and asks for the next tool calls. With cache=True it
reports the tools + system prompt as cached whenever they match the previous call.
"""

from __future__ import annotations

import json
import re
from typing import Any

from agent.llm import LLMReply, Message, ToolCall, Usage, request_snapshot, tool_params
from agent.loop import estimate_tokens
from agent.mcp_client import ToolSpec

TRIAGE_SCRIPT = """
import github
bugs = github.list_issues(owner="demo-org", repo="api", state="open", labels=["bug"],
                          sort="created", direction="asc", perPage=100)
oldest = sorted(bugs, key=lambda i: i["created_at"])[:5]
for issue in oldest:
    github.add_issue_comment(owner="demo-org", repo="api", issue_number=issue["number"],
                             body="Triage: needs owner")
print("Commented on", [i["number"] for i in oldest])
"""

LIST_ARGS = {
    "owner": "demo-org",
    "repo": "api",
    "state": "open",
    "labels": ["bug"],
    "sort": "created",
    "direction": "asc",
    "perPage": 5,
}


def _responses(messages: list[Message]) -> list[dict[str, Any]]:
    """Every tool result so far, as {"name": tool name, "content": result text}."""
    names: dict[str, str] = {}
    out = []
    for message in messages:
        if not isinstance(message["content"], list):
            continue
        for block in message["content"]:
            if block.get("type") == "tool_use":
                names[block["id"]] = block["name"]
            elif block.get("type") == "tool_result":
                out.append({"name": names.get(block["tool_use_id"], "?"), "content": block["content"]})
    return out


class ScriptedLLM:
    def __init__(self, script: str = TRIAGE_SCRIPT, router_answer: str = "issues") -> None:
        self.model = "scripted"
        self.script = script
        self.router_answer = router_answer
        self.calls = 0
        self._last_prefix: str | None = None

    def decide(
        self, system: str, messages: list[Message], tools: list[ToolSpec] | None
    ) -> tuple[str, list[tuple[str, dict[str, Any]]]]:
        if tools is None and system.startswith("You route"):
            return self.router_answer, []
        names = {t.name for t in tools or []}
        done = _responses(messages)
        last = done[-1]["name"] if done else None

        if "execute_python" in names:
            if not done:
                return "", [("search_tools", {"query": "list issues comment"})]
            if last == "search_tools":
                return "", [("execute_python", {"code": self.script})]
            return "I commented 'Triage: needs owner' on the 5 oldest open bugs.", []

        if "triage_bugs" in names:
            if not done:
                return "", [("triage_bugs", {"owner": "demo-org", "repo": "api", "count": 5})]
            return "Triaged the 5 oldest bugs.", []

        if "list_issues" not in names:  # tool search: load what we need first
            if not done:
                return "", [("search_tools", {"query": "list issues"})]
            return "", [("search_tools", {"query": "add issue comment"})]

        if "add_issue_comment" not in names:
            return "", [("search_tools", {"query": "add issue comment"})]

        if last in (None, "search_tools"):
            return "", [("list_issues", LIST_ARGS)]
        if last == "list_issues":
            payload = done[-1].get("content", "[]")
            numbers = [int(n) for n in re.findall(r'"number":\s*(\d+)', payload)][:5]
            return "", [
                (
                    "add_issue_comment",
                    {"owner": "demo-org", "repo": "api", "issue_number": n, "body": "Triage: needs owner"},
                )
                for n in numbers
            ]
        return "Commented 'Triage: needs owner' on the 5 oldest open bugs.", []

    async def generate(
        self, system: str, messages: list[Message], tools: list[ToolSpec] | None, cache: bool = False
    ) -> LLMReply:
        self.calls += 1
        text, calls = self.decide(system, messages, tools)
        request = request_snapshot(self.model, system, messages, tools)
        tool_calls = [ToolCall(f"toolu_{self.calls}_{i}", n, a) for i, (n, a) in enumerate(calls)]
        content: list[dict[str, Any]] = [
            {"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in tool_calls
        ] or [{"type": "text", "text": text}]
        prefix = json.dumps(tool_params(tools or [])) + system
        cached = estimate_tokens(prefix) if cache and prefix == self._last_prefix else 0
        self._last_prefix = prefix
        usage = Usage(estimate_tokens(json.dumps(request)), 30, cached)
        stop = "tool_use" if tool_calls else "end_turn"
        return LLMReply(content, tool_calls, text, usage, self.model, stop, request)
