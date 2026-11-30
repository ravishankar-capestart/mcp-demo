"""The shared agent loop and the metrics every mode records.

All modes run the same hand-written loop: call Claude, run the tool calls it asks for,
append the results to the history, repeat until it answers in plain text. Modes change
only which tools the model sees and what happens when a tool is called.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from agent.llm import LLM, LLMReply, Message
from agent.mcp_client import ToolOutput, ToolSpec

TASK = "Find the open bugs in demo-org/api, comment 'Triage: needs owner' on the 5 oldest, and tell me what you did."

BASE_SYSTEM = (
    "You are a GitHub assistant acting for the user. Use the tools to do the work; never invent data. "
    "The repository owner is 'demo-org' and the repository name is 'api' unless the user says otherwise. "
    "When you are done, reply with a short summary of what you did."
)

MAX_TURNS = 12


def estimate_tokens(text: str) -> int:
    """Rough token count (about 4 characters per token) for tool results entering the context."""
    return math.ceil(len(text) / 4) if text else 0


@dataclass
class Step:
    kind: str  # "llm" | "tool" | "bridge" | "note"
    name: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    result_tokens: int = 0
    detail: str = ""
    error: bool = False


@dataclass
class CodeRun:
    code: str
    output: str
    error: str | None
    tool_calls: int
    timed_out: bool = False


@dataclass
class RunResult:
    mode: int
    mode_title: str
    task: str
    model: str = ""
    break_it: bool = False
    steps: list[Step] = field(default_factory=list)
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    tool_calls: int = 0
    tool_result_tokens: int = 0
    seconds: float = 0.0
    answer: str = ""
    correct: bool | None = None
    check_detail: str = ""
    context: dict[str, Any] | None = None
    context_tokens: int = 0
    code_runs: list[CodeRun] = field(default_factory=list)
    error: str | None = None
    started_at: float = field(default_factory=time.time)

    @property
    def label(self) -> str:
        return f"{self.mode} {self.mode_title}" + (" (break it)" if self.break_it else "")

    def metrics(self) -> dict[str, Any]:
        return {
            "mode": self.label,
            "LLM calls": self.llm_calls,
            "input tokens": self.input_tokens,
            "output tokens": self.output_tokens,
            "cached tokens": self.cached_tokens,
            "tool calls": self.tool_calls,
            "tool-result tokens": self.tool_result_tokens,
            "seconds": round(self.seconds, 1),
            "correct": {True: "yes", False: "no", None: "n/a"}[self.correct],
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> RunResult:
        raw = dict(raw)
        raw["steps"] = [Step(**s) for s in raw.get("steps", [])]
        raw["code_runs"] = [CodeRun(**c) for c in raw.get("code_runs", [])]
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in raw.items() if k in known})


StepCallback = Callable[[Step, RunResult], None]


class Recorder:
    """Adds up the metrics for one run and reports each step as it happens."""

    def __init__(self, result: RunResult, on_step: StepCallback | None = None) -> None:
        self.result = result
        self.on_step = on_step

    def _emit(self, step: Step) -> None:
        self.result.steps.append(step)
        if self.on_step:
            self.on_step(step, self.result)

    def llm(self, reply: LLMReply, purpose: str = "") -> None:
        r = self.result
        u = reply.usage
        r.model = reply.model
        r.llm_calls += 1
        r.input_tokens += u.input_tokens
        r.output_tokens += u.output_tokens
        r.cached_tokens += u.cached_tokens
        if u.input_tokens >= r.context_tokens:
            r.context_tokens = u.input_tokens
            r.context = reply.request
        asked = ", ".join(call.name for call in reply.tool_calls)
        detail = f"asks for: {asked}" if asked else "final answer"
        self._emit(
            Step("llm", purpose or "Claude call", u.input_tokens, u.output_tokens, u.cached_tokens, detail=detail)
        )

    def tool(self, name: str, args: dict[str, Any], output: ToolOutput, entered_context: bool = True) -> None:
        r = self.result
        r.tool_calls += 1
        tokens = estimate_tokens(output.text)
        if entered_context:
            r.tool_result_tokens += tokens
        self._emit(
            Step(
                "tool" if entered_context else "bridge",
                name,
                result_tokens=tokens,
                detail=_short_args(args),
                error=output.is_error,
            )
        )

    def note(self, text: str) -> None:
        self._emit(Step("note", text))


def _short_args(args: dict[str, Any], limit: int = 120) -> str:
    text = json.dumps(args, ensure_ascii=False)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def user_message(text: str) -> Message:
    return {"role": "user", "content": text}


Executor = Callable[[str, dict[str, Any]], Awaitable[ToolOutput]]


async def tool_loop(
    llm: LLM,
    system: str,
    task: str,
    rec: Recorder,
    tools_for_turn: Callable[[int], list[ToolSpec]],
    execute: Executor,
    max_turns: int = MAX_TURNS,
    cache: bool = False,
) -> str:
    """Run the model until it answers without asking for a tool.

    The history is append-only: each assistant turn is appended exactly as returned
    (thinking blocks included), followed by one user message holding every tool result.
    """
    messages: list[Message] = [user_message(task)]
    for turn in range(max_turns):
        reply = await llm.generate(system, messages, tools_for_turn(turn) or None, cache=cache)
        rec.llm(reply)
        messages.append({"role": "assistant", "content": reply.content})
        if not reply.tool_calls:
            if reply.stop_reason == "refusal":
                rec.note("Claude declined the request (refusal)")
            return reply.text
        results = []
        for call in reply.tool_calls:
            output = await execute(call.name, call.input)
            rec.tool(call.name, call.input, output)
            results.append(
                {"type": "tool_result", "tool_use_id": call.id, "content": output.text, "is_error": output.is_error}
            )
        messages.append({"role": "user", "content": results})
    rec.note(f"Stopped after {max_turns} model calls")
    return "(stopped: too many steps)"
