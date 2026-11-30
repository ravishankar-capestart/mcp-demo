"""Mode 3: routing. A short router call picks one sub-agent; each sub-agent has its own toolset."""

from __future__ import annotations

from typing import Any

from agent.checker import LINK_TASK
from agent.loop import BASE_SYSTEM, Recorder, tool_loop, user_message
from agent.mcp_client import GitHubMCP, ToolOutput
from agent.modes.base import BreakIt, Card, Mode, RunEnv, pick, unknown_tool

TOOLSETS = {
    "issues": ["list_issues", "get_issue", "add_issue_comment", "update_issue", "search_issues", "get_issue_comments"],
    "prs": [
        "list_pull_requests",
        "get_pull_request",
        "search_pull_requests",
        "get_pull_request_files",
        "get_pull_request_status",
        "create_and_submit_pull_request_review",
    ],
    "ci": [
        "list_workflows",
        "list_workflow_runs",
        "get_workflow_run",
        "list_workflow_jobs",
        "get_job_logs",
        "rerun_failed_jobs",
    ],
}

ROUTER_SYSTEM = (
    "You route GitHub requests to exactly one specialist agent: 'issues' (issues, bugs, comments, labels), "
    "'prs' (pull requests, reviews) or 'ci' (GitHub Actions, workflow runs, build failures). "
    "Reply with only the agent name."
)


def parse_route(text: str) -> str:
    lowered = text.lower()
    for name in ("issues", "prs", "ci"):
        if name in lowered.split() or lowered.strip(" .'\"`") == name:
            return name
    return "issues"


class Routing(Mode):
    number = 3
    title = "Routing"
    card = Card(
        fixes="Each agent sees a small tool set, chosen per request.",
        how="A short router call picks the Issues, PRs or CI sub-agent.",
        limitation="A request that spans two agents cannot be done by either one.",
    )
    break_its = (BreakIt("Cross-domain request (needs two agents)", LINK_TASK),)

    async def execute(self, task: str, mcp: GitHubMCP, env: RunEnv, rec: Recorder, break_it: bool) -> str:
        reply = await env.llm.generate(ROUTER_SYSTEM, [user_message(task)], None)
        rec.llm(reply, "Router call")
        route = parse_route(reply.text)
        rec.note(f"Router picked the '{route}' agent")
        tools = pick(await mcp.tools(), TOOLSETS[route])
        allowed = {t.name for t in tools}

        async def call(name: str, args: dict[str, Any]) -> ToolOutput:
            return await mcp.call(name, args) if name in allowed else unknown_tool(name)

        system = f"{BASE_SYSTEM} You are the '{route}' specialist agent."
        return await tool_loop(env.llm, system, task, rec, lambda _turn: tools, call)
