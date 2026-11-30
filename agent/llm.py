"""Claude wrapper: a manual tool-use loop step, usage reporting, retries and a fallback model.

We do not use the SDK's tool runner: the demo needs its own loop so it can count every
LLM call, every tool call and every token.

Token accounting: Claude reports uncached input (`input_tokens`) separately from cached
input (`cache_read_input_tokens`, `cache_creation_input_tokens`). Usage.input_tokens here is
the sum of all three, i.e. the full context size of the call, so modes compare fairly;
Usage.cached_tokens is the part served from the cache.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from agent.mcp_client import ToolSpec

DEFAULT_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
FALLBACK_MODEL = os.environ.get("CLAUDE_FALLBACK_MODEL", "claude-sonnet-5-5")
DEFAULT_EFFORT = os.environ.get("CLAUDE_EFFORT", "medium")
MAX_TOKENS = 16000
REQUEST_TIMEOUT = 120.0  # seconds; a stuck call fails instead of hanging the demo
REFUSAL_FALLBACK_BETA = "server-side-fallback-2026-07-01"

Message = dict[str, Any]


@dataclass
class Usage:
    input_tokens: int = 0  # full context: uncached + cache reads + cache writes
    output_tokens: int = 0  # includes thinking
    cached_tokens: int = 0  # served from the prompt cache
    cache_write_tokens: int = 0  # written to the prompt cache


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMReply:
    content: list[Any]  # assistant content blocks, appended to history unchanged
    tool_calls: list[ToolCall]
    text: str
    usage: Usage
    model: str
    stop_reason: str | None = None
    request: dict[str, Any] = field(default_factory=dict)  # what was sent, for the context viewer


class LLM(Protocol):
    model: str

    async def generate(
        self, system: str, messages: list[Message], tools: list[ToolSpec] | None, cache: bool = False
    ) -> LLMReply: ...


def clean_schema(schema: Any) -> Any:
    """Tidy an MCP JSON schema: drop titles, collapse Optional[X] (anyOf X|null) to X."""
    if isinstance(schema, list):
        return [clean_schema(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key in ("title", "additionalProperties", "$schema"):
            continue
        if key == "properties" and isinstance(value, dict):
            out[key] = {name: clean_schema(prop) for name, prop in value.items()}
            continue
        out[key] = clean_schema(value)
    variants = out.get("anyOf")
    if isinstance(variants, list):
        non_null = [v for v in variants if v.get("type") != "null"]
        if len(non_null) == 1:
            del out["anyOf"]
            out = {**non_null[0], **out}
    if out.get("default", 0) is None:
        del out["default"]
    return out


def tool_params(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [{"name": t.name, "description": t.description, "input_schema": clean_schema(t.input_schema)} for t in tools]


def _plain(block: Any) -> Any:
    return block.model_dump(mode="json", exclude_none=True) if hasattr(block, "model_dump") else block


def request_snapshot(model: str, system: str, messages: list[Message], tools: list[ToolSpec] | None) -> dict[str, Any]:
    return {
        "model": model,
        "system_instruction": system,
        "tools": tool_params(tools or []),
        "contents": [{"role": m["role"], "content": _plain_content(m["content"])} for m in messages],
    }


def _plain_content(content: Any) -> Any:
    return [_plain(b) for b in content] if isinstance(content, list) else content


def usage_from(raw: Any) -> Usage:
    uncached = raw.input_tokens or 0
    read = getattr(raw, "cache_read_input_tokens", 0) or 0
    write = getattr(raw, "cache_creation_input_tokens", 0) or 0
    return Usage(uncached + read + write, raw.output_tokens or 0, read, write)


def reply_from(response: Any, request: dict[str, Any]) -> LLMReply:
    calls = [ToolCall(b.id, b.name, dict(b.input or {})) for b in response.content if b.type == "tool_use"]
    text = "".join(b.text for b in response.content if b.type == "text")
    if response.stop_reason == "refusal":
        text = text or "(Claude declined this request.)"
    return LLMReply(
        list(response.content), calls, text, usage_from(response.usage), response.model, response.stop_reason, request
    )


class ClaudeLLM:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        fallback: str | None = FALLBACK_MODEL,
        effort: str = DEFAULT_EFFORT,
        max_retries: int = 4,
    ) -> None:
        # Credentials: ANTHROPIC_API_KEY, or an `ant auth login` profile.
        self.client = anthropic.AsyncAnthropic(timeout=REQUEST_TIMEOUT, max_retries=max_retries)
        self.model = model
        self.fallback = fallback
        self.effort = effort

    async def _create(
        self, model: str, system: str, messages: list[Message], tools: list[ToolSpec] | None, cache: bool
    ) -> Any:
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": messages,
            "output_config": {"effort": self.effort},
            # Server-side refusal fallback: a declined request is re-run on a suitable model.
            "betas": [REFUSAL_FALLBACK_BETA],
            "fallbacks": "default",
        }
        if tools:
            params["tools"] = tool_params(tools)
        if cache:
            # Auto-caching: caches the whole prefix up to the last cacheable block (tools, system, history).
            params["cache_control"] = {"type": "ephemeral"}
        return await self.client.beta.messages.create(**params)

    async def generate(
        self, system: str, messages: list[Message], tools: list[ToolSpec] | None, cache: bool = False
    ) -> LLMReply:
        models = [self.model] + ([self.fallback] if self.fallback and self.fallback != self.model else [])
        last_error: Exception | None = None
        for model in models:
            try:
                # The SDK itself retries 408/409/429/5xx (incl. 529 overloaded) with backoff.
                response = await self._create(model, system, messages, tools, cache)
            except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError) as exc:
                last_error = exc
                continue  # still failing after the SDK's retries: try the fallback model
            return reply_from(response, request_snapshot(model, system, messages, tools))
        raise RuntimeError(f"Claude kept failing (rate limit or overload?): {last_error}")
