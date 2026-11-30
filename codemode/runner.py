"""Runs inside the sandbox (standard library only).

Protocol (JSON lines):
  stdin, first line:   {"stubs": "<source of the github module>", "code": "<model's script>"}
  stdout -> host:      {"type": "call", "id": n, "tool": "...", "args": {...}}
  stdin  <- host:      {"id": n, "ok": true, "result": "<tool text>"} or {"id": n, "ok": false, "error": "..."}
  stdout, last line:   {"type": "done", "stdout": "<what the script printed>", "error": "<traceback>" | null}

The script's own print() goes to a buffer, so only protocol frames reach the real stdout.
"""

import contextlib
import io
import json
import sys
import traceback
import types

MAX_STDOUT = 100_000

_frames = sys.stdout
_requests = sys.stdin


class ToolError(Exception):
    """A tool call failed (the message is the server's error)."""


def _send(frame):
    _frames.write(json.dumps(frame) + "\n")
    _frames.flush()


def _make_call():
    counter = [0]

    def _call(tool, args):
        counter[0] += 1
        _send(
            {"type": "call", "id": counter[0], "tool": tool, "args": {k: v for k, v in args.items() if v is not None}}
        )
        line = _requests.readline()
        if not line:
            raise ToolError("bridge closed")
        reply = json.loads(line)
        if not reply.get("ok"):
            raise ToolError(reply.get("error") or "tool call failed")
        result = reply.get("result")
        try:
            return json.loads(result)
        except (TypeError, ValueError):
            return result

    return _call


def _script_traceback():
    """Keep only the frames from the model's script and the github module."""
    etype, value, tb = sys.exc_info()
    frames = [f for f in traceback.extract_tb(tb) if f.filename in ("<script>", "github.py")]
    lines = ["Traceback (most recent call last):\n", *traceback.format_list(frames)]
    lines += traceback.format_exception_only(etype, value)
    return "".join(lines)


def main():
    job = json.loads(_requests.readline())
    github = types.ModuleType("github")
    github.__dict__.update({"_call": _make_call(), "ToolError": ToolError})
    exec(compile(job["stubs"], "github.py", "exec"), github.__dict__)  # noqa: S102 - generated stubs, inside the sandbox
    sys.modules["github"] = github

    buffer = io.StringIO()
    error = None
    sys.stdin = io.StringIO("")  # the script cannot read the protocol channel
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        try:
            exec(compile(job["code"], "<script>", "exec"), {"__name__": "__main__"})  # noqa: S102 - running the script is the job
        except BaseException:  # noqa: BLE001 - also SystemExit from the script
            error = _script_traceback()
    _send({"type": "done", "stdout": buffer.getvalue()[:MAX_STDOUT], "error": error})


if __name__ == "__main__":
    main()
