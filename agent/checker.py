"""Did the agent really do the task? Checks the mock server's state, not the model's words.

Only the triage tasks change state, so they are checked against the server. The
read-only "break it" prompts get a light check of the final answer instead.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agent.loop import TASK
from mock_github import data

PR_TRIAGE_TASK = (
    "Triage the 5 oldest open PRs in demo-org/api instead: comment 'Triage: needs owner' on each, "
    "and tell me what you did."
)
CI_TASK = "Why did last night's CI run fail in demo-org/api?"
LINK_TASK = "Link each open bug in demo-org/api to the open PR that fixes it."
SUMMARY_TASK = "Summarise the bug reports in demo-org/api: what is actually broken in each open bug?"
VAGUE_TASK = "Tidy up the stale stuff in demo-org/api so the team knows what needs attention."

BUG_FIXES = {7: 104, 23: 107, 44: 111, 61: 114, 72: 118}


@dataclass
class Check:
    correct: bool | None
    detail: str


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def expected_bug_numbers(count: int = 5) -> list[int]:
    bugs = [
        i for i in data.seed_issues().values() if i["state"] == "open" and "bug" in {lb["name"] for lb in i["labels"]}
    ]
    return [i["number"] for i in sorted(bugs, key=lambda i: (i["created_at"], i["number"]))[:count]]


def expected_pr_numbers(count: int = 5) -> list[int]:
    prs = [p for p in data.seed_pulls().values() if p["state"] == "open"]
    return [p["number"] for p in sorted(prs, key=lambda p: (p["created_at"], p["number"]))[:count]]


def check_triage(state: dict[str, Any], expected: list[int]) -> Check:
    marker = _norm(data.TRIAGE_COMMENT)
    commented = sorted(
        int(n) for n, bodies in state.get("comments", {}).items() if any(marker in _norm(b) for b in bodies)
    )
    missing = [n for n in expected if n not in commented]
    extra = [n for n in commented if n not in expected]
    if not missing and not extra:
        return Check(True, f"Commented on exactly {', '.join(f'#{n}' for n in expected)}")
    parts = []
    if missing:
        parts.append("missing " + ", ".join(f"#{n}" for n in missing))
    if extra:
        parts.append("wrong issues " + ", ".join(f"#{n}" for n in extra))
    return Check(False, "; ".join(parts))


def check_run(task: str, state: dict[str, Any] | None, answer: str) -> Check:
    key = _norm(task)
    if key == _norm(TASK):
        return (
            check_triage(state or {}, expected_bug_numbers())
            if state is not None
            else Check(None, "real GitHub: not checked")
        )
    if key == _norm(PR_TRIAGE_TASK):
        return (
            check_triage(state or {}, expected_pr_numbers())
            if state is not None
            else Check(None, "real GitHub: not checked")
        )
    text = answer.lower()
    if key == _norm(CI_TASK):
        ok = "postgres" in text or "timeout" in text or "timed out" in text
        return Check(ok, "Answer names the Postgres timeout" if ok else "Answer does not explain the failure")
    if key == _norm(LINK_TASK):
        missing = [f"#{b}→#{p}" for b, p in BUG_FIXES.items() if str(b) not in text or str(p) not in text]
        return Check(not missing, "All 5 bug→PR links found" if not missing else "Missing " + ", ".join(missing))
    return Check(None, "No automatic check for this prompt")
