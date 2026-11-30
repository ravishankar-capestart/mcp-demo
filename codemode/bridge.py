"""The bridge: the only way the sandboxed script reaches the MCP server.

It checks every call against an allowlist and a call budget, forwards allowed calls to the
MCP client, and reports each one to the recorder. The tool results go back to the script,
never into the model's context.

Transport: the sandbox has no network at all (`--network none`), so instead of an HTTP
endpoint the bridge speaks JSON lines over the container's stdin/stdout. Same job as the
plan's "local HTTP endpoint", with no network route to open.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agent.mcp_client import GitHubMCP, ToolOutput

MAX_CALLS = 50

OnCall = Callable[[str, dict[str, Any], ToolOutput], None]


class Bridge:
    def __init__(
        self, mcp: GitHubMCP, allowed: set[str], on_call: OnCall | None = None, max_calls: int = MAX_CALLS
    ) -> None:
        self.mcp = mcp
        self.allowed = allowed
        self.on_call = on_call
        self.max_calls = max_calls
        self.calls = 0

    async def handle(self, frame: dict[str, Any]) -> dict[str, Any]:
        request_id = frame.get("id")
        tool = frame.get("tool")
        args = frame.get("args")
        if not isinstance(tool, str) or tool not in self.allowed:
            return {"id": request_id, "ok": False, "error": f"Tool '{tool}' is not allowed in Code Mode."}
        if not isinstance(args, dict):
            return {"id": request_id, "ok": False, "error": "Arguments must be a JSON object."}
        if self.calls >= self.max_calls:
            return {"id": request_id, "ok": False, "error": f"Call budget of {self.max_calls} tool calls used up."}
        self.calls += 1
        output = await self.mcp.call(tool, args)
        if self.on_call:
            self.on_call(tool, args, output)
        if output.is_error:
            return {"id": request_id, "ok": False, "error": output.text}
        return {"id": request_id, "ok": True, "result": output.text}
