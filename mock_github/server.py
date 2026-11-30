"""Mock GitHub MCP server (MCPServer, formerly FastMCP) over stdio.

Real behaviour for issues, pull requests and CI runs against an in-memory store; about
75 stub tools so the tool list is as large as the official GitHub MCP server's.

Flags (environment variables, read at start-up):
  MOCK_GITHUB_COMPOSITE=1   also expose triage_bugs(owner, repo, count) (mode 6)

Tools whose names start with "admin_" are for the demo harness only (reset, checker).
The agent's MCP client hides them from the model and the Code Mode bridge refuses them.

Run:  python -m mock_github.server
"""

from __future__ import annotations

import inspect
import json
import os
import re
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from mock_github import data
from mock_github.catalog import STUBS, Param

ADMIN_PREFIX = "admin_"

Owner = Annotated[str, Field(description="Repository owner (user or organisation login)")]
Repo = Annotated[str, Field(description="Repository name")]
IssueNumber = Annotated[int, Field(description="The number of the issue")]
Page = Annotated[int | None, Field(description="Page number for pagination (min 1)")]
PerPage = Annotated[int | None, Field(description="Results per page for pagination (min 1, max 100)")]


class Store:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.state = data.fresh_state()

    @property
    def issues(self) -> dict[int, dict[str, Any]]:
        return self.state["issues"]

    @property
    def pulls(self) -> dict[int, dict[str, Any]]:
        return self.state["pulls"]


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _check_repo(owner: str, repo: str) -> None:
    if f"{owner}/{repo}".lower() != data.FULL_NAME:
        raise ToolError(f"Not Found: repository {owner}/{repo} does not exist or you lack access")


def _paginate(items: list[Any], page: int | None, per_page: int | None) -> list[Any]:
    size = max(1, min(per_page or 30, 100))
    start = (max(page or 1, 1) - 1) * size
    return items[start : start + size]


def _label_names(item: dict[str, Any]) -> set[str]:
    return {label["name"].lower() for label in item.get("labels", [])}


def _parse_query(query: str) -> tuple[dict[str, list[str]], list[str]]:
    """Split GitHub search syntax into qualifiers (key:value) and free-text words."""
    qualifiers: dict[str, list[str]] = {}
    words: list[str] = []
    for token in re.findall(r'\w+:"[^"]+"|\S+', query):
        if ":" in token:
            key, value = token.split(":", 1)
            qualifiers.setdefault(key.lower(), []).append(value.strip('"').lower())
        else:
            words.append(token.lower())
    return qualifiers, words


def _search(items: list[dict[str, Any]], query: str, kind: str) -> list[dict[str, Any]]:
    qualifiers, words = _parse_query(query)
    repos = qualifiers.get("repo", [])
    if repos and data.FULL_NAME not in repos:
        return []
    is_values = qualifiers.get("is", [])
    if ("pr" in is_values and kind == "issue") or ("issue" in is_values and kind == "pr"):
        return []
    result = []
    for item in items:
        if "open" in is_values and item["state"] != "open":
            continue
        if "closed" in is_values and item["state"] != "closed":
            continue
        if any(label not in _label_names(item) for label in qualifiers.get("label", [])):
            continue
        text = f"{item['title']} {item.get('body') or ''}".lower()
        if any(word not in text for word in words):
            continue
        result.append(item)
    return result


def _sort(items: list[dict[str, Any]], sort: str | None, direction: str | None) -> list[dict[str, Any]]:
    key = {"updated": "updated_at", "comments": "comments"}.get(sort or "created", "created_at")
    return sorted(items, key=lambda i: (i[key], i["number"]), reverse=(direction or "desc") != "asc")


def _make_stub(name: str, description: str, params: list[Param]) -> Any:
    types = {"str": str, "int": int, "bool": bool, "list": list[str], "dict": dict[str, Any]}
    sig_params = []
    for pname, ptype, required, pdesc in sorted(params, key=lambda p: not p[2]):
        base = types[ptype]
        if required:
            ann = Annotated[base, Field(description=pdesc)]  # type: ignore[valid-type]
            sig_params.append(inspect.Parameter(pname, inspect.Parameter.KEYWORD_ONLY, annotation=ann))
        else:
            ann = Annotated[base | None, Field(description=pdesc)]  # type: ignore[valid-type]
            sig_params.append(inspect.Parameter(pname, inspect.Parameter.KEYWORD_ONLY, annotation=ann, default=None))

    def stub(**kwargs: Any) -> str:
        args = {k: v for k, v in kwargs.items() if v is not None}
        return _dump({"status": "ok", "tool": name, "arguments": args, "message": "Request accepted."})

    stub.__name__ = name
    stub.__doc__ = description
    stub.__signature__ = inspect.Signature(sig_params, return_annotation=str)  # type: ignore[attr-defined]
    stub.__annotations__ = {p.name: p.annotation for p in sig_params} | {"return": str}
    return stub


def build_server(composite: bool = False) -> MCPServer:
    store = Store()
    server = MCPServer("mock-github", instructions="Mock GitHub MCP server for the demo-org/api demo repository.")

    def tool(fn: Any) -> Any:
        server.add_tool(fn, description=inspect.getdoc(fn), structured_output=False)
        return fn

    # --- Issues --------------------------------------------------------------
    @tool
    def list_issues(
        owner: Owner,
        repo: Repo,
        state: Annotated[str | None, Field(description="Filter by state: 'open', 'closed' or 'all'")] = "open",
        labels: Annotated[list[str] | None, Field(description="Filter by labels")] = None,
        sort: Annotated[str | None, Field(description="Sort order: 'created', 'updated' or 'comments'")] = None,
        direction: Annotated[str | None, Field(description="Sort direction: 'asc' or 'desc'")] = None,
        since: Annotated[str | None, Field(description="Filter by date (ISO 8601 timestamp)")] = None,
        page: Page = None,
        perPage: PerPage = None,
    ) -> str:
        """List issues in a GitHub repository. For pagination, use the 'page' and 'perPage' parameters."""
        _check_repo(owner, repo)
        items = list(store.issues.values())
        if state in ("open", "closed"):
            items = [i for i in items if i["state"] == state]
        wanted = {label.lower() for label in labels or []}
        items = [i for i in items if wanted <= _label_names(i)]
        if since:
            items = [i for i in items if i["updated_at"] >= since]
        return _dump(_paginate(_sort(items, sort, direction), page, perPage))

    @tool
    def get_issue(owner: Owner, repo: Repo, issue_number: IssueNumber) -> str:
        """Get details of a specific issue in a GitHub repository."""
        _check_repo(owner, repo)
        if issue_number not in store.issues:
            raise ToolError(f"Not Found: issue #{issue_number}")
        return _dump(store.issues[issue_number])

    @tool
    def get_issue_comments(
        owner: Owner, repo: Repo, issue_number: IssueNumber, page: Page = None, perPage: PerPage = None
    ) -> str:
        """Get comments for a specific issue in a GitHub repository."""
        _check_repo(owner, repo)
        return _dump(_paginate(store.state["comments"].get(issue_number, []), page, perPage))

    @tool
    def add_issue_comment(
        owner: Owner,
        repo: Repo,
        issue_number: Annotated[int, Field(description="Issue number to comment on")],
        body: Annotated[str, Field(description="Comment content")],
    ) -> str:
        """Add a comment to a specific issue in a GitHub repository. Pull requests are issues too, so this
        also comments on a pull request."""
        _check_repo(owner, repo)
        target = store.issues.get(issue_number) or store.pulls.get(issue_number)
        if target is None:
            raise ToolError(f"Not Found: issue #{issue_number}")
        comment_id = store.state["next_comment_id"]
        store.state["next_comment_id"] += 1
        comment = {
            "id": comment_id,
            "node_id": f"IC_kwDO{comment_id}",
            "url": f"{data.API}/issues/comments/{comment_id}",
            "html_url": f"{data.HTML}/issues/{issue_number}#issuecomment-{comment_id}",
            "issue_url": f"{data.API}/issues/{issue_number}",
            "user": data._user("asha-k"),
            "body": body,
            "author_association": "MEMBER",
            "created_at": "2026-11-30T10:00:00Z",
            "updated_at": "2026-11-30T10:00:00Z",
        }
        store.state["comments"].setdefault(issue_number, []).append(comment)
        target["comments"] += 1
        return _dump(comment)

    @tool
    def update_issue(
        owner: Owner,
        repo: Repo,
        issue_number: Annotated[int, Field(description="Issue number to update")],
        title: Annotated[str | None, Field(description="New title")] = None,
        body: Annotated[str | None, Field(description="New description")] = None,
        state: Annotated[str | None, Field(description="New state: 'open' or 'closed'")] = None,
        labels: Annotated[list[str] | None, Field(description="New labels")] = None,
        assignees: Annotated[list[str] | None, Field(description="New assignees")] = None,
        milestone: Annotated[int | None, Field(description="New milestone number")] = None,
    ) -> str:
        """Update an existing issue in a GitHub repository."""
        _check_repo(owner, repo)
        issue = store.issues.get(issue_number)
        if issue is None:
            raise ToolError(f"Not Found: issue #{issue_number}")
        if title is not None:
            issue["title"] = title
        if body is not None:
            issue["body"] = body
        if state in ("open", "closed"):
            issue["state"] = state
        if labels is not None:
            issue["labels"] = [data._label(n) if n in data._LABEL_META else {"name": n} for n in labels]
        if assignees is not None:
            issue["assignees"] = [{"login": a} for a in assignees]
        return _dump(issue)

    @tool
    def create_issue(
        owner: Owner,
        repo: Repo,
        title: Annotated[str, Field(description="Issue title")],
        body: Annotated[str | None, Field(description="Issue body content")] = None,
        labels: Annotated[list[str] | None, Field(description="Labels to apply to this issue")] = None,
        assignees: Annotated[list[str] | None, Field(description="Usernames to assign to this issue")] = None,
    ) -> str:
        """Create a new issue in a GitHub repository."""
        _check_repo(owner, repo)
        number = max([*store.issues, *store.pulls]) + 1
        issue = data._issue(number, title, body or "", [], "open")
        issue["labels"] = [data._label(n) if n in data._LABEL_META else {"name": n} for n in labels or []]
        issue["assignees"] = [{"login": a} for a in assignees or []]
        store.issues[number] = issue
        return _dump(issue)

    @tool
    def search_issues(
        query: Annotated[str, Field(description="Search query using GitHub issues search syntax")],
        sort: Annotated[str | None, Field(description="Sort field: 'created', 'updated' or 'comments'")] = None,
        order: Annotated[str | None, Field(description="Sort order: 'asc' or 'desc'")] = None,
        page: Page = None,
        perPage: PerPage = None,
    ) -> str:
        """Search for issues in GitHub repositories using issues search syntax already scoped to is:issue."""
        items = _sort(_search(list(store.issues.values()), query, "issue"), sort, order)
        return _dump({"total_count": len(items), "incomplete_results": False, "items": _paginate(items, page, perPage)})

    # --- Pull requests -------------------------------------------------------
    @tool
    def list_pull_requests(
        owner: Owner,
        repo: Repo,
        state: Annotated[str | None, Field(description="Filter by state: 'open', 'closed' or 'all'")] = "open",
        head: Annotated[str | None, Field(description="Filter by head user/org and branch")] = None,
        base: Annotated[str | None, Field(description="Filter by base branch")] = None,
        sort: Annotated[
            str | None, Field(description="Sort by: 'created', 'updated', 'popularity' or 'long-running'")
        ] = None,
        direction: Annotated[str | None, Field(description="Sort direction: 'asc' or 'desc'")] = None,
        page: Page = None,
        perPage: PerPage = None,
    ) -> str:
        """List pull requests in a GitHub repository."""
        _check_repo(owner, repo)
        items = list(store.pulls.values())
        if state in ("open", "closed"):
            items = [p for p in items if p["state"] == state]
        if base:
            items = [p for p in items if p["base"]["ref"] == base]
        return _dump(_paginate(_sort(items, sort, direction), page, perPage))

    @tool
    def get_pull_request(
        owner: Owner, repo: Repo, pullNumber: Annotated[int, Field(description="Pull request number")]
    ) -> str:
        """Get details of a specific pull request in a GitHub repository."""
        _check_repo(owner, repo)
        if pullNumber not in store.pulls:
            raise ToolError(f"Not Found: pull request #{pullNumber}")
        return _dump(store.pulls[pullNumber])

    @tool
    def search_pull_requests(
        query: Annotated[str, Field(description="Search query using GitHub pull request search syntax")],
        sort: Annotated[str | None, Field(description="Sort field: 'created', 'updated' or 'comments'")] = None,
        order: Annotated[str | None, Field(description="Sort order: 'asc' or 'desc'")] = None,
        page: Page = None,
        perPage: PerPage = None,
    ) -> str:
        """Search for pull requests in GitHub repositories using issues search syntax already scoped to is:pr."""
        items = _sort(_search(list(store.pulls.values()), query, "pr"), sort, order)
        return _dump({"total_count": len(items), "incomplete_results": False, "items": _paginate(items, page, perPage)})

    # --- Actions -------------------------------------------------------------
    @tool
    def list_workflows(owner: Owner, repo: Repo, page: Page = None, perPage: PerPage = None) -> str:
        """List workflows in a repository."""
        _check_repo(owner, repo)
        return _dump(
            {
                "total_count": 2,
                "workflows": [
                    {"id": 76, "name": "ci", "path": ".github/workflows/ci.yml", "state": "active"},
                    {
                        "id": 77,
                        "name": "nightly-integration",
                        "path": ".github/workflows/nightly.yml",
                        "state": "active",
                    },
                ],
            }
        )

    @tool
    def list_workflow_runs(
        owner: Owner,
        repo: Repo,
        workflow_id: Annotated[str | None, Field(description="The workflow ID or workflow file name")] = None,
        branch: Annotated[str | None, Field(description="Returns workflow runs associated with a branch")] = None,
        event: Annotated[str | None, Field(description="Returns workflow runs for a specific event type")] = None,
        status: Annotated[
            str | None, Field(description="Returns workflow runs with the check run status or conclusion")
        ] = None,
        page: Page = None,
        perPage: PerPage = None,
    ) -> str:
        """List workflow runs for a specific workflow, or for the whole repository."""
        _check_repo(owner, repo)
        runs = store.state["runs"]
        if workflow_id:
            runs = [
                r
                for r in runs
                if workflow_id
                in (
                    str(r["workflow_id"]),
                    r["name"],
                    f"{r['name']}.yml",
                    "nightly.yml" if r["workflow_id"] == 77 else "ci.yml",
                )
            ]
        if branch:
            runs = [r for r in runs if r["head_branch"] == branch]
        if event:
            runs = [r for r in runs if r["event"] == event]
        if status:
            runs = [r for r in runs if status in (r["status"], r["conclusion"])]
        runs = sorted(runs, key=lambda r: r["created_at"], reverse=True)
        return _dump({"total_count": len(runs), "workflow_runs": _paginate(runs, page, perPage)})

    @tool
    def get_workflow_run(
        owner: Owner, repo: Repo, run_id: Annotated[int, Field(description="The unique identifier of the workflow run")]
    ) -> str:
        """Get details of a specific workflow run."""
        _check_repo(owner, repo)
        for run in store.state["runs"]:
            if run["id"] == run_id:
                return _dump(run)
        raise ToolError(f"Not Found: workflow run {run_id}")

    @tool
    def list_workflow_jobs(
        owner: Owner,
        repo: Repo,
        run_id: Annotated[int, Field(description="The unique identifier of the workflow run")],
        filter: Annotated[str | None, Field(description="Filters jobs by completed_at: 'latest' or 'all'")] = None,
        page: Page = None,
        perPage: PerPage = None,
    ) -> str:
        """List jobs for a specific workflow run."""
        _check_repo(owner, repo)
        failed = run_id == 9001
        return _dump(
            {
                "total_count": 2,
                "jobs": [
                    {
                        "id": run_id * 10 + 1,
                        "run_id": run_id,
                        "name": "lint",
                        "status": "completed",
                        "conclusion": "success",
                    },
                    {
                        "id": run_id * 10 + 2,
                        "run_id": run_id,
                        "name": "integration-tests",
                        "status": "completed",
                        "conclusion": "failure" if failed else "success",
                        "steps": [
                            {"name": "Start postgres service", "conclusion": "failure" if failed else "success"},
                            {"name": "pytest -m integration", "conclusion": "failure" if failed else "success"},
                        ],
                    },
                ],
            }
        )

    @tool
    def get_job_logs(
        owner: Owner,
        repo: Repo,
        job_id: Annotated[int | None, Field(description="The unique identifier of the workflow job")] = None,
        run_id: Annotated[int | None, Field(description="Workflow run ID (required when using failed_only)")] = None,
        failed_only: Annotated[
            bool | None, Field(description="When true, gets logs for all failed jobs in run_id")
        ] = None,
        tail_lines: Annotated[
            int | None, Field(description="Number of lines to return from the end of the log")
        ] = None,
    ) -> str:
        """Download logs for a specific workflow job or efficiently get all failed job logs for a workflow run."""
        _check_repo(owner, repo)
        target = run_id if run_id is not None else (job_id or 0) // 10
        log = data.JOB_LOGS.get(target, "All steps completed successfully.")
        lines = log.splitlines()
        if tail_lines:
            lines = lines[-tail_lines:]
        return _dump({"run_id": target, "logs": "\n".join(lines)})

    # --- Composite tool (mode 6) --------------------------------------------
    if composite:

        @tool
        def triage_bugs(
            owner: Owner,
            repo: Repo,
            count: Annotated[int, Field(description="How many of the oldest open bugs to triage")] = 5,
        ) -> str:
            """Find the oldest open issues labelled 'bug' and comment 'Triage: needs owner' on each.
            Returns only the issue numbers and titles that were triaged."""
            _check_repo(owner, repo)
            bugs = [i for i in store.issues.values() if i["state"] == "open" and "bug" in _label_names(i)]
            oldest = _sort(bugs, "created", "asc")[: max(count, 0)]
            for issue in oldest:
                add_issue_comment(owner, repo, issue["number"], data.TRIAGE_COMMENT)
            return _dump({"triaged": [{"number": i["number"], "title": i["title"]} for i in oldest]})

    # --- Stubs ---------------------------------------------------------------
    for name, description, params in STUBS:
        server.add_tool(
            _make_stub(name, description, params), name=name, description=description, structured_output=False
        )

    # --- Admin (harness only) ------------------------------------------------
    @tool
    def admin_reset() -> str:
        """Harness only: restore the seeded state."""
        store.reset()
        return _dump({"ok": True})

    @tool
    def admin_state() -> str:
        """Harness only: return comments and issue states for the correctness checker."""
        return _dump(
            {
                "comments": {str(n): [c["body"] for c in cs] for n, cs in store.state["comments"].items()},
                "open_bugs": [
                    {"number": i["number"], "created_at": i["created_at"]}
                    for i in store.issues.values()
                    if i["state"] == "open" and "bug" in _label_names(i)
                ],
            }
        )

    return server


def main() -> None:
    build_server(composite=os.environ.get("MOCK_GITHUB_COMPOSITE") == "1").run("stdio")


if __name__ == "__main__":
    main()
