"""One MCP client for every mode: starts the GitHub MCP server over stdio and calls its tools.

Each run gets a fresh server process, so every run starts from the seeded state.
Tools named admin_* are for the harness (reset, checker) and never reach the model.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

from mcp import Client, StdioServerParameters
from mcp.client.stdio import get_default_environment

ROOT = Path(__file__).resolve().parent.parent
ADMIN_PREFIX = "admin_"


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolOutput:
    text: str
    is_error: bool


def mock_server_params(composite: bool = False) -> StdioServerParameters:
    env = get_default_environment() | {"PYTHONPATH": str(ROOT), "MOCK_GITHUB_COMPOSITE": "1" if composite else "0"}
    return StdioServerParameters(command=sys.executable, args=["-m", "mock_github.server"], env=env, cwd=str(ROOT))


def real_server_params() -> StdioServerParameters:
    """The official GitHub MCP server in Docker. Use only against a throwaway repo you own."""
    token = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN")
    if not token:
        raise RuntimeError("Set GITHUB_PERSONAL_ACCESS_TOKEN in .env to use the real GitHub MCP server.")
    env = get_default_environment() | {"GITHUB_PERSONAL_ACCESS_TOKEN": token}
    return StdioServerParameters(
        command="docker",
        args=["run", "-i", "--rm", "-e", "GITHUB_PERSONAL_ACCESS_TOKEN", "ghcr.io/github/github-mcp-server"],
        env=env,
    )


class GitHubMCP:
    """Async context manager around an MCP client session."""

    def __init__(self, source: str = "mock", composite: bool = False) -> None:
        self.source = source
        params = mock_server_params(composite) if source == "mock" else real_server_params()
        self._client = Client(params, read_timeout_seconds=60)
        self._tools: list[ToolSpec] | None = None

    async def __aenter__(self) -> Self:
        await self._client.__aenter__()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._client.__aexit__(*exc)

    async def tools(self) -> list[ToolSpec]:
        """Every tool the model may see, in the server's order."""
        if self._tools is None:
            listing = await self._client.list_tools()
            self._tools = [
                ToolSpec(t.name, t.description or "", dict(t.input_schema))
                for t in listing.tools
                if not t.name.startswith(ADMIN_PREFIX)
            ]
        return self._tools

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolOutput:
        if name.startswith(ADMIN_PREFIX):
            return ToolOutput(f"Unknown tool: {name}", True)
        result = await self._client.call_tool(name, arguments)
        text = "\n".join(getattr(part, "text", "") for part in result.content)
        return ToolOutput(text, bool(result.is_error))

    async def admin(self, name: str) -> Any:
        """Harness-only call (mock server): admin_reset or admin_state."""
        if self.source != "mock":
            return None
        result = await self._client.call_tool(ADMIN_PREFIX + name, {})
        return json.loads(result.content[0].text)
