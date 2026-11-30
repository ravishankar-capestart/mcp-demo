"""Seed data for the mock GitHub server: 100 issues (8 open bugs), 20 PRs and CI runs.

Everything is fake and deterministic, so every demo run starts from the same state.
The issue objects copy the shape of GitHub's REST payloads (urls, user, reactions...)
because that verbosity is exactly what fills the model's context in the baseline.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from typing import Any

OWNER = "demo-org"
REPO = "api"
FULL_NAME = f"{OWNER}/{REPO}"
API = f"https://api.github.com/repos/{FULL_NAME}"
HTML = f"https://github.com/{FULL_NAME}"
TRIAGE_COMMENT = "Triage: needs owner"

_START = datetime(2025, 3, 3, 9, 15, tzinfo=UTC)

USERS = ["asha-k", "devmurali", "priya-s", "jkowalski", "lena-m", "omar-h", "tkato", "rfernandes"]

# number -> (title, body). These are the 8 open issues labelled "bug".
BUGS: dict[int, tuple[str, str]] = {
    7: (
        "500 on POST /v2/orders when the cart is empty",
        (
            "Steps: create a session, call POST /v2/orders with an empty cart.\n"
            "Expected: 422 with a validation error. Actual: 500, stack trace shows "
            "ZeroDivisionError in pricing.apply_discounts (average item price)."
        ),
    ),
    19: (
        "Rate limiter counts CORS preflight OPTIONS requests",
        (
            "Browsers send an OPTIONS preflight before each POST, so web clients hit the "
            "100 req/min limit at 50 real requests. The limiter middleware runs before the "
            "CORS middleware. Seen in production on the dashboard."
        ),
    ),
    23: (
        "Pagination skips records when items share the same created_at",
        (
            "GET /v2/invoices?cursor=... uses created_at alone as the cursor. Two invoices "
            "created in the same millisecond: the second is never returned. Needs a "
            "(created_at, id) tie-breaker."
        ),
    ),
    38: (
        "Webhook retries fire twice after a 30s timeout",
        (
            "When a subscriber times out, the retry worker and the original request both "
            "re-enqueue the delivery. Customers receive duplicate order.paid events. "
            "Idempotency key is generated per attempt instead of per event."
        ),
    ),
    44: (
        "Refund endpoint ignores partial refund amount",
        (
            "POST /v2/refunds with amount=500 on a 2000 order refunds the full 2000. The "
            "amount field is parsed but not passed to the payment provider client."
        ),
    ),
    61: (
        "Timezone bug: daily report cut-off uses server time, not UTC",
        (
            "Reports generated at 00:30 IST include the previous day's late orders twice. "
            "report_window() calls datetime.now() without tz."
        ),
    ),
    72: (
        "API returns 200 with empty body when auth token is expired",
        (
            "Expired JWTs should return 401. The auth middleware catches ExpiredSignatureError "
            "and returns None, which the handler serialises as an empty 200."
        ),
    ),
    90: (
        "Memory grows unbounded in /v2/exports worker",
        (
            "The export worker keeps every generated CSV row in a list before streaming. "
            "Exports over 200k rows OOM-kill the pod. Should stream with a generator."
        ),
    ),
}

_OTHER_TITLES = [
    ("enhancement", "Add idempotency keys to POST /v2/payments"),
    ("enhancement", "Support filtering orders by multiple statuses"),
    ("documentation", "Document the webhook signature algorithm"),
    ("question", "How do I rotate API keys without downtime?"),
    ("enhancement", "Return Retry-After header on 429 responses"),
    ("documentation", "Fix typos in the pagination guide"),
    ("enhancement", "Add OpenAPI examples for refunds"),
    ("chore", "Upgrade FastAPI to the latest minor version"),
    ("enhancement", "Expose order totals in the summary endpoint"),
    ("question", "Is there a sandbox environment for partners?"),
    ("chore", "Remove the deprecated /v1/customers routes"),
    ("enhancement", "Allow webhook subscriptions per event type"),
    ("documentation", "Explain error codes in the API reference"),
    ("enhancement", "Bulk endpoint for updating inventory"),
    ("chore", "Split the monolithic settings module"),
]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _user(login: str) -> dict[str, Any]:
    uid = 9000 + USERS.index(login)
    return {
        "login": login,
        "id": uid,
        "node_id": f"MDQ6VXNlcj{uid}",
        "avatar_url": f"https://avatars.githubusercontent.com/u/{uid}?v=4",
        "html_url": f"https://github.com/{login}",
        "url": f"https://api.github.com/users/{login}",
        "type": "User",
        "site_admin": False,
    }


_LABEL_META = {
    "bug": ("d73a4a", "Something isn't working"),
    "enhancement": ("a2eeef", "New feature or request"),
    "documentation": ("0075ca", "Improvements or additions to documentation"),
    "question": ("d876e3", "Further information is requested"),
    "chore": ("ededed", "Maintenance"),
    "needs-triage": ("fbca04", "Not yet triaged"),
}


def _label(name: str) -> dict[str, Any]:
    color, desc = _LABEL_META[name]
    return {
        "id": 4000 + list(_LABEL_META).index(name),
        "node_id": f"LA_kwDO{name}",
        "url": f"{API}/labels/{name}",
        "name": name,
        "color": color,
        "default": name in ("bug", "enhancement", "documentation", "question"),
        "description": desc,
    }


def _issue(number: int, title: str, body: str, labels: list[str], state: str) -> dict[str, Any]:
    created = _START + timedelta(days=number * 2, hours=number % 7)
    updated = created + timedelta(days=3)
    author = USERS[number % len(USERS)]
    return {
        "url": f"{API}/issues/{number}",
        "repository_url": API,
        "labels_url": f"{API}/issues/{number}/labels{{/name}}",
        "comments_url": f"{API}/issues/{number}/comments",
        "events_url": f"{API}/issues/{number}/events",
        "html_url": f"{HTML}/issues/{number}",
        "id": 2100000000 + number,
        "node_id": f"I_kwDOAbCd{number:04d}",
        "number": number,
        "title": title,
        "user": _user(author),
        "labels": [_label(n) for n in labels],
        "state": state,
        "locked": False,
        "assignee": None,
        "assignees": [],
        "milestone": None,
        "comments": 0,
        "created_at": _iso(created),
        "updated_at": _iso(updated),
        "closed_at": _iso(updated) if state == "closed" else None,
        "author_association": "MEMBER",
        "state_reason": "completed" if state == "closed" else None,
        "body": body,
        "reactions": {
            "url": f"{API}/issues/{number}/reactions",
            "total_count": number % 4,
            "+1": number % 4,
            "-1": 0,
            "laugh": 0,
            "hooray": 0,
            "confused": 0,
            "heart": 0,
            "rocket": 0,
            "eyes": 0,
        },
        "timeline_url": f"{API}/issues/{number}/timeline",
        "performed_via_github_app": None,
    }


def seed_issues() -> dict[int, dict[str, Any]]:
    issues: dict[int, dict[str, Any]] = {}
    other = 0
    for number in range(1, 101):
        if number in BUGS:
            title, body = BUGS[number]
            issues[number] = _issue(number, title, body, ["bug"], "open")
            continue
        label, title = _OTHER_TITLES[other % len(_OTHER_TITLES)]
        other += 1
        body = (
            f"{title}.\n\nContext: raised in the weekly API sync. "
            "Acceptance criteria to be agreed with the platform team."
        )
        state = "closed" if number % 3 == 0 else "open"
        issues[number] = _issue(number, f"{title} (#{number})", body, [label], state)
    return issues


def seed_pulls() -> dict[int, dict[str, Any]]:
    """20 PRs numbered 101-120. Five open PRs fix open bugs ("Fixes #n")."""
    fixes = {104: 7, 107: 23, 111: 44, 114: 61, 118: 72}
    titles = [
        "Bump pydantic",
        "Refactor pricing module",
        "Add request ID middleware",
        "Guard empty carts in order creation",
        "Cache customer lookups",
        "Speed up CI",
        "Add (created_at, id) cursor tie-breaker",
        "Lint fixes",
        "Add export metrics",
        "Docs: webhook signatures",
        "Pass partial refund amount to provider",
        "Retry-After on 429",
        "Upgrade FastAPI",
        "Use UTC in report windows",
        "Remove /v1/customers",
        "Bulk inventory endpoint",
        "Typed settings",
        "Return 401 for expired tokens",
        "Structured logging",
        "Release 2.14.0",
    ]
    pulls: dict[int, dict[str, Any]] = {}
    for i, number in enumerate(range(101, 121)):
        created = _START + timedelta(days=120 + i * 3, hours=i % 5)
        merged = number % 4 == 0 and number not in fixes
        state = "closed" if merged else "open"
        author = USERS[(i + 3) % len(USERS)]
        body = f"Fixes #{fixes[number]}\n\nAdds a regression test." if number in fixes else "See commits."
        pulls[number] = {
            "url": f"{API}/pulls/{number}",
            "id": 1800000000 + number,
            "html_url": f"{HTML}/pull/{number}",
            "number": number,
            "state": state,
            "locked": False,
            "title": titles[i],
            "user": _user(author),
            "body": body,
            "labels": [],
            "draft": False,
            "created_at": _iso(created),
            "updated_at": _iso(created + timedelta(days=1)),
            "closed_at": _iso(created + timedelta(days=2)) if merged else None,
            "merged_at": _iso(created + timedelta(days=2)) if merged else None,
            "head": {"ref": f"feature/pr-{number}", "sha": f"{number:040x}"[-40:]},
            "base": {"ref": "main"},
            "author_association": "MEMBER",
            "comments": 0,
            "review_comments": 0,
            "additions": 20 + i * 7,
            "deletions": 4 + i,
            "changed_files": 1 + i % 6,
        }
    return pulls


def seed_runs() -> list[dict[str, Any]]:
    """Recent workflow runs. Last night's nightly integration run failed on a DB timeout."""
    base = datetime(2026, 11, 29, 1, 0, tzinfo=UTC)
    runs = []
    for i in range(6):
        when = base - timedelta(days=i)
        failed = i == 0
        runs.append(
            {
                "id": 9001 - i,
                "name": "nightly-integration",
                "workflow_id": 77,
                "event": "schedule",
                "status": "completed",
                "conclusion": "failure" if failed else "success",
                "head_branch": "main",
                "head_sha": f"{9001 - i:040x}"[-40:],
                "run_number": 412 - i,
                "created_at": _iso(when),
                "updated_at": _iso(when + timedelta(minutes=14)),
                "html_url": f"{HTML}/actions/runs/{9001 - i}",
            }
        )
    runs.append(
        {
            "id": 9100,
            "name": "ci",
            "workflow_id": 76,
            "event": "pull_request",
            "status": "completed",
            "conclusion": "success",
            "head_branch": "feature/pr-118",
            "head_sha": "a" * 40,
            "run_number": 1290,
            "created_at": _iso(base + timedelta(hours=8)),
            "updated_at": _iso(base + timedelta(hours=8, minutes=6)),
            "html_url": f"{HTML}/actions/runs/9100",
        }
    )
    return runs


JOB_LOGS = {
    9001: (
        "2026-11-29T01:09:12Z ============ FAILURES ============\n"
        "2026-11-29T01:09:12Z ___ test_refund_partial_amount ___\n"
        '2026-11-29T01:09:12Z psycopg.OperationalError: connection to server at "db" (10.0.3.4), '
        "port 5432 failed: timeout expired\n"
        "2026-11-29T01:09:12Z The postgres service container did not become healthy within 60s "
        "(health check 'pg_isready' failed 12 times).\n"
        "2026-11-29T01:09:13Z 1 failed, 412 passed in 532.18s\n"
        "2026-11-29T01:09:13Z ##[error]Process completed with exit code 1."
    ),
}


def fresh_state() -> dict[str, Any]:
    return {
        "issues": seed_issues(),
        "pulls": seed_pulls(),
        "runs": seed_runs(),
        "comments": {},  # number -> list of comment dicts
        "next_comment_id": 5_000_000,
    }


def clone(obj: Any) -> Any:
    return copy.deepcopy(obj)
