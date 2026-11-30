"""Mode 7: Code Mode. The model writes one Python script; the sandbox runs it against the tools.

The model sees two tools: search_tools (returns Python signatures) and execute_python.
Tool results go to the script, not into the model's context; only what the script prints
comes back. Every tool call still goes through the bridge's allowlist.
"""

from __future__ import annotations

import asyncio
from typing import Any

from agent.checker import CI_TASK, LINK_TASK, PR_TRIAGE_TASK
from agent.loop import CodeRun, Recorder, tool_loop
from agent.mcp_client import GitHubMCP, ToolOutput, ToolSpec
from agent.modes.base import BreakIt, Card, Mode, RunEnv, unknown_tool
from agent.tool_search import search_tools
from codemode.bridge import Bridge
from codemode.sandbox import MAX_OUTPUT_CHARS, Sandbox
from codemode.stubs import describe, generate_module
from mock_github.catalog import DENIED_IN_CODE_MODE

SYSTEM = f"""You are a GitHub assistant acting for the user. You work by writing Python.
1. Call search_tools to find the functions you need. It returns signatures from the `github` module.
2. Call execute_python with ONE script that does the whole job: `import github`, call the functions with
   keyword arguments, and filter, sort and loop in Python. Functions return parsed JSON (dicts and lists)
   and raise github.ToolError on failure.
3. Only what the script prints comes back to you (at most {MAX_OUTPUT_CHARS} characters), so print a short
   summary of what you found and did, never raw data dumps.
The script runs in a sandbox with no network or files; the github module is its only way out.
If the script fails you get the traceback: fix it and run again.
The repository owner is 'demo-org' and the repository name is 'api' unless the user says otherwise.
When you are done, reply with a short summary of what you did."""

SEARCH = ToolSpec(
    "search_tools",
    "Search the github module by keywords (for example 'list issues', 'comment', 'workflow logs'). "
    "Returns Python signatures and descriptions.",
    {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "A few keywords"}},
        "required": ["query"],
    },
)

EXECUTE = ToolSpec(
    "execute_python",
    "Run a Python script in the sandbox. `import github` to call GitHub tools. Returns what the script prints, "
    "or the traceback if it fails.",
    {
        "type": "object",
        "properties": {"code": {"type": "string", "description": "The full Python script"}},
        "required": ["code"],
    },
)


class CodeMode(Mode):
    number = 7
    title = "Code Mode"
    card = Card(
        fixes="Specs, payloads and round trips: data stays in the sandbox, only the summary comes back.",
        how="search_tools + execute_python; the script runs in Docker and calls tools through the bridge.",
        limitation="Needs a sandbox, a bridge and an allowlist: more moving parts to secure.",
    )
    break_its = (
        BreakIt("Mode 1's CI question", CI_TASK),
        BreakIt("Mode 3's cross-domain request", LINK_TASK),
        BreakIt("Mode 6's PR triage", PR_TRIAGE_TASK),
    )

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        sandbox = Sandbox(env.sandbox)
        if env.sandbox == "docker":
            rec.note("Preparing the Docker sandbox image (first run only builds it)")
            await asyncio.to_thread(sandbox.ensure_ready)
        else:
            rec.note("WARNING: local backend runs model code without a sandbox (rehearsal only)")

        tools = [t for t in await mcp.tools() if t.name not in DENIED_IN_CODE_MODE]
        stubs = generate_module(tools)

        def on_bridge_call(name: str, args: dict[str, Any], output: ToolOutput) -> None:
            rec.tool(name, args, output, entered_context=False)

        bridge = Bridge(mcp, {t.name for t in tools}, on_bridge_call)

        async def call(name: str, args: dict[str, Any]) -> ToolOutput:
            if name == SEARCH.name:
                matches = search_tools(tools, str(args.get("query", "")), limit=8)
                return ToolOutput("\n".join(describe(t) for t in matches) or "No matching functions.", False)
            if name == EXECUTE.name:
                code = str(args.get("code", ""))
                before = bridge.calls
                result = await sandbox.run(code, stubs, bridge)
                rec.result.code_runs.append(
                    CodeRun(code, result.stdout, result.error, bridge.calls - before, result.timed_out)
                )
                text = result.stdout if not result.error else f"{result.stdout}\n--- error ---\n{result.error}"
                return ToolOutput(text.strip() or "(the script printed nothing)", bool(result.error))
            return unknown_tool(name)

        return await tool_loop(env.llm, SYSTEM, task, rec, lambda _turn: [SEARCH, EXECUTE], call)
