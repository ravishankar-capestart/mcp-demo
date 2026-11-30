"""Rehearsal: run every mode (and optionally its break-it prompts) N times; save the offline backup.

  uv run python rehearse.py                    # all 8 modes once, real Claude
  uv run python rehearse.py --repeat 3 --break-its
  uv run python rehearse.py --scripted         # dry run with the scripted model (no API key)

Writes results/backup.json (the UI's "Load backup") and prints averages per mode.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before the imports below, which read CLAUDE_MODEL

from agent.llm import DEFAULT_EFFORT, DEFAULT_MODEL, FALLBACK_MODEL, ClaudeLLM
from agent.loop import TASK, RunResult
from agent.modes import MODES, RunEnv

OUT = Path(__file__).parent / "results" / "backup.json"


async def rehearse(args: argparse.Namespace) -> list[RunResult]:
    if args.scripted:
        from tests.fake_llm import ScriptedLLM

        llm = ScriptedLLM()
    else:
        llm = ClaudeLLM(args.model, FALLBACK_MODEL, args.effort)
    env = RunEnv(llm, sandbox=args.sandbox)
    runs: list[RunResult] = []
    for round_number in range(1, args.repeat + 1):
        for mode in MODES:
            jobs = [(TASK, False)]
            if args.break_its:
                jobs += [(b.prompt or TASK, True) for b in mode.break_its]
            for task, break_it in jobs:
                result = await mode.run(task, env, break_it)
                runs.append(result)
                m = result.metrics()
                print(
                    f"[{round_number}] {m['mode']:<40} in={m['input tokens']:>7,}  calls={m['LLM calls']}  "
                    f"tools={m['tool calls']:>2}  {m['seconds']:>5}s  correct={m['correct']}"
                    + (f"  ERROR {result.error}" if result.error else "")
                )
                if args.pause and not args.scripted:
                    await asyncio.sleep(args.pause)  # stay under the requests-per-minute limit
    return runs


def summary(runs: list[RunResult]) -> None:
    print("\nAverages (default task only):")
    for mode in MODES:
        mine = [r for r in runs if r.mode == mode.number and not r.break_it]
        if mine:
            avg = statistics.mean(r.input_tokens for r in mine)
            ok = sum(r.correct is True for r in mine)
            print(f"  {mode.number} {mode.title:<16} input tokens {avg:>9,.0f}   correct {ok}/{len(mine)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--break-its", action="store_true", help="also run each mode's break-it prompts")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--effort", choices=["low", "medium", "high"], default=DEFAULT_EFFORT)
    parser.add_argument("--sandbox", choices=["docker", "local"], default="docker")
    parser.add_argument("--pause", type=float, default=0.0, help="seconds between runs (if you hit rate limits)")
    parser.add_argument("--scripted", action="store_true", help="use the scripted model, no API calls")
    parser.add_argument("--out", type=Path, default=OUT, help="where to save the runs")
    args = parser.parse_args()
    runs = asyncio.run(rehearse(args))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps([r.to_dict() for r in runs], indent=1))
    summary(runs)
    print(f"\nSaved {len(runs)} runs to {args.out}")


if __name__ == "__main__":
    main()
