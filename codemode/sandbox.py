"""Run a Code Mode script in a throwaway Docker container and relay its tool calls to the bridge.

Backends:
  docker  (default) no network, read-only filesystem, no capabilities, memory/CPU/pid limits,
          20 s wall clock. The container is removed afterwards.
  local   plain subprocess on this machine. NOT a sandbox: rehearsal and tests only.

CLI:  uv run python -m codemode.sandbox build    # build the image once before the demo
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from codemode.bridge import Bridge

HERE = Path(__file__).resolve().parent
IMAGE = "mcp-demo-sandbox:latest"
TIMEOUT_SECONDS = 20
MAX_OUTPUT_CHARS = 4000


@dataclass
class ExecResult:
    stdout: str
    error: str | None
    timed_out: bool = False


def image_exists() -> bool:
    found = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, check=False)
    return found.returncode == 0


def build_image() -> None:
    subprocess.run(
        ["docker", "build", "-t", IMAGE, "-f", str(HERE / "sandbox.Dockerfile"), str(HERE)],
        check=True,
    )


def docker_command(name: str) -> list[str]:
    return [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,size=16m",
        "--memory",
        "256m",
        "--memory-swap",
        "256m",
        "--cpus",
        "1",
        "--pids-limit",
        "64",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65534:65534",
        IMAGE,
    ]


def cap_output(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [output truncated: {len(text) - limit} more characters]"


class Sandbox:
    def __init__(self, backend: str = "docker", timeout: float = TIMEOUT_SECONDS) -> None:
        if backend not in ("docker", "local"):
            raise ValueError(f"unknown sandbox backend: {backend}")
        self.backend = backend
        self.timeout = timeout

    def ensure_ready(self) -> None:
        if self.backend == "docker" and not image_exists():
            build_image()

    async def run(self, code: str, stubs_source: str, bridge: Bridge) -> ExecResult:
        name = f"mcp-sbx-{uuid.uuid4().hex[:10]}"
        if self.backend == "docker":
            command = docker_command(name)
        else:
            command = [sys.executable, "-I", "-u", str(HERE / "runner.py")]
        proc = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=4 * 1024 * 1024,
        )
        assert proc.stdin and proc.stdout and proc.stderr
        stdin, stdout = proc.stdin, proc.stdout

        async def converse() -> dict | None:
            stdin.write((json.dumps({"stubs": stubs_source, "code": code}) + "\n").encode())
            await stdin.drain()
            while True:
                line = await stdout.readline()
                if not line:
                    return None
                frame = json.loads(line)
                if frame.get("type") == "done":
                    return frame
                if frame.get("type") == "call":
                    reply = await bridge.handle(frame)
                    stdin.write((json.dumps(reply) + "\n").encode())
                    await stdin.drain()

        try:
            frame = await asyncio.wait_for(converse(), self.timeout)
        except TimeoutError:
            await self._kill(proc, name)
            return ExecResult("", f"Timed out after {self.timeout:.0f} seconds.", timed_out=True)
        except (json.JSONDecodeError, ConnectionError) as exc:
            await self._kill(proc, name)
            return ExecResult("", f"Sandbox protocol error: {exc}")
        if frame is None:
            stderr = (await proc.stderr.read()).decode(errors="replace")
            await self._kill(proc, name)
            return ExecResult("", "The sandbox stopped without a result (out of memory or killed?)\n" + stderr[-1000:])
        with contextlib.suppress(ProcessLookupError):
            stdin.close()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(proc.wait(), 5)
        return ExecResult(cap_output(frame.get("stdout") or ""), frame.get("error"))

    async def _kill(self, proc: asyncio.subprocess.Process, name: str) -> None:
        if self.backend == "docker":
            killer = await asyncio.create_subprocess_exec(
                "docker", "kill", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
            )
            await killer.wait()
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(proc.wait(), 5)


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build_image()
        print(f"Built {IMAGE}")
    else:
        print("usage: python -m codemode.sandbox build")
