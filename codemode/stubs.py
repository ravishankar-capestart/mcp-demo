"""Generate the `github` Python module from the MCP tools' input schemas.

Each tool becomes a typed function whose body forwards to `_call(tool, args)`. The sandbox
runner injects `_call`, which sends the request to the bridge and returns parsed JSON.
"""

from __future__ import annotations

import keyword
from typing import Any

from agent.llm import clean_schema
from agent.mcp_client import ToolSpec

_TYPES = {"string": "str", "integer": "int", "number": "float", "boolean": "bool", "array": "list", "object": "dict"}


def _py_type(schema: dict[str, Any]) -> str:
    return _TYPES.get(str(schema.get("type")), "Any")


def _py_name(name: str) -> str:
    return f"{name}_" if keyword.iskeyword(name) or not name.isidentifier() else name


def _params(tool: ToolSpec) -> list[tuple[str, str, str, bool]]:
    """(python name, schema name, python type, required), required first."""
    schema = clean_schema(tool.input_schema)
    required = set(schema.get("required", []))
    props = schema.get("properties", {})
    params = [(_py_name(n), n, _py_type(p), n in required) for n, p in props.items()]
    return sorted(params, key=lambda p: not p[3])


def signature(tool: ToolSpec) -> str:
    parts = [f"{py}: {t}" if req else f"{py}: {t} | None = None" for py, _, t, req in _params(tool)]
    return f"github.{tool.name}({', '.join(parts)})"


def describe(tool: ToolSpec) -> str:
    """One search result: the signature plus the first sentence of the description."""
    first = tool.description.strip().split("\n")[0]
    return f"{signature(tool)}\n    {first}"


def generate_module(tools: list[ToolSpec]) -> str:
    lines = [
        '"""GitHub tools. Each function calls the MCP server through the bridge and returns parsed JSON."""',
        "from typing import Any",
        "",
    ]
    for tool in tools:
        params = _params(tool)
        sig = ", ".join(f"{py}: {t}" if req else f"{py}: {t} | None = None" for py, _, t, req in params)
        mapping = ", ".join(f"{name!r}: {py}" for py, name, _, _ in params)
        doc = tool.description.replace('"""', "'''").strip()
        lines += [
            f"def {tool.name}({sig}) -> Any:",
            f'    """{doc}"""',
            f"    return _call({tool.name!r}, {{{mapping}}})",
            "",
        ]
    return "\n".join(lines)
