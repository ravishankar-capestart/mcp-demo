import json

from mcp import Client

from agent.checker import expected_bug_numbers
from mock_github.server import build_server


async def call(client: Client, name: str, args: dict) -> object:
    result = await client.call_tool(name, args)
    return json.loads(result.content[0].text)


async def test_lists_about_ninety_tools_without_the_composite_tool():
    async with Client(build_server()) as client:
        names = [t.name for t in (await client.list_tools()).tools if not t.name.startswith("admin_")]
    assert 85 <= len(names) <= 100
    assert "triage_bugs" not in names
    assert {"list_issues", "get_issue", "add_issue_comment", "update_issue"} <= set(names)


async def test_composite_flag_adds_triage_bugs():
    async with Client(build_server(composite=True)) as client:
        names = [t.name for t in (await client.list_tools()).tools]
        result = await call(client, "triage_bugs", {"owner": "demo-org", "repo": "api", "count": 5})
    assert "triage_bugs" in names
    assert [i["number"] for i in result["triaged"]] == expected_bug_numbers()


async def test_server_side_filters_return_the_oldest_open_bugs():
    async with Client(build_server()) as client:
        issues = await call(
            client,
            "list_issues",
            {
                "owner": "demo-org",
                "repo": "api",
                "labels": ["bug"],
                "sort": "created",
                "direction": "asc",
                "perPage": 5,
            },
        )
    assert [i["number"] for i in issues] == [7, 19, 23, 38, 44]


async def test_eight_open_bugs_are_seeded():
    async with Client(build_server()) as client:
        state = await call(client, "admin_state", {})
    assert len(state["open_bugs"]) == 8


async def test_unknown_repository_returns_a_readable_error():
    async with Client(build_server()) as client:
        result = await client.call_tool("get_issue", {"owner": "demo-org", "repo": "web", "issue_number": 1})
    assert result.is_error
    assert "Not Found" in result.content[0].text


async def test_reset_clears_comments():
    async with Client(build_server()) as client:
        await call(client, "add_issue_comment", {"owner": "demo-org", "repo": "api", "issue_number": 7, "body": "hi"})
        await call(client, "admin_reset", {})
        state = await call(client, "admin_state", {})
    assert state["comments"] == {}


async def test_search_issues_understands_qualifiers():
    async with Client(build_server()) as client:
        found = await call(client, "search_issues", {"query": "repo:demo-org/api is:open label:bug refund"})
    assert [i["number"] for i in found["items"]] == [44]
