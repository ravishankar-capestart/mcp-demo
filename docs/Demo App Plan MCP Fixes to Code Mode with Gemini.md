# Demo App Plan: MCP Fixes to Code Mode with Gemini

Nov 29, 2026 · @Ravishankar

Build one small Python app that runs the same bug-triage task in eight modes (a baseline, six fixes and Code Mode) on Gemini's free tier, and shows the tokens, calls and time for each side by side, so the audience watches the cost fall step by step.

## Goal and storyline

The demo makes the deck's argument visible: every run uses the same task, the same data and the same model, and only the strategy changes.

**The task (fixed for every run):** "Find the open bugs in `demo-org/api`, comment 'Triage: needs owner' on the 5 oldest, and tell me what you did."

**The storyline on stage:**

1. **Baseline:** run it the traditional way and show the bill, plus exactly what was stuffed into the model's context.
2. **Fixes 1 to 6:** switch on one fix at a time. Each run shows what got better and, just as important, what that fix cannot do.
3. **Code Mode:** run it last. The chart drops to a sliver, and the audience sees the 15-line script the model wrote.

**Success criteria:** every mode finishes the task correctly; the comparison chart updates live after each run; the whole demo runs in under 15 minutes on the free tier.

## Tech stack

Everything is free and runs on a laptop: Gemini's free API tier for the model, a local mock GitHub MCP server for safe, repeatable data, and Streamlit for the UI.

| Layer | Choice | Why |
| --- | --- | --- |
| LLM | Gemini API free tier via Google AI Studio, model `gemini-3.8-flash` (fallback `gemini-3.5-flash-lite`) | Free for input and output; Flash is built for tool use. Each response reports token counts |
| LLM SDK | `google-genai` (Python), manual function calling | The SDK can run MCP tools automatically, but the demo needs its own loop to count every call and token |
| MCP | `mcp` Python SDK as the client; `FastMCP` for the mock server | Standard MCP over stdio, same as the real GitHub server |
| Data (default) | Mock GitHub MCP server: \~90 tool definitions and 100 seeded issues, 8 labelled `bug` | Offline, repeatable, no risk of commenting on real repos |
| Data (optional) | Official GitHub MCP server against a throwaway repo you own | Proves it works for real, as a final flourish |
| Sandbox | Docker container, `--network none`, CPU, memory and time limits | Runs the model's code in Code Mode safely |
| UI | Streamlit | One Python file, live updates, built-in charts |

Two free-tier rules to respect. Free-tier prompts may be used by Google to improve its products, so use only fake data. And free-tier rate limits are low and vary by model and project, so check them in AI Studio before the session; the plan below keeps each run to a handful of calls. Model names change often: confirm the current free models on the [Gemini pricing page](https://aistudio.google.com/docs/pricing) the week of the demo.

## Architecture

The UI drives one agent engine; each mode is a strategy plugged into it, and all of them reach the same MCP server through one MCP client.

&#91;embedded content: Demo app architecture · Code Mode adds the sandbox and bridge\]

Modes 0 to 6 talk to the MCP client directly. Only Code Mode uses the left column: the engine hands the model's script to the sandbox, and the script's tool calls reach the MCP client only through the bridge.

## Demo modes

Each mode is one strategy class with the same interface, `run(task) -> RunResult`, so switching modes changes nothing else. Each fix also gets a second, "break it" prompt that shows its limitation live.

| # | Mode | What changes in the code | What the audience sees | "Break it" prompt |
| --- | --- | --- | --- | --- |
| 0 | Baseline | All \~90 tool specs sent every call; raw results appended to history | Biggest bill; the context viewer shows tens of thousands of tokens of specs and issue JSON | none |
| 1 | Scope tools | Agent config lists 4 tools: `list_issues`, `get_issue`, `add_issue_comment`, `update_issue` | Spec tokens per call drop sharply | "Why did last night's CI run fail?" The agent has no Actions tools |
| 2 | Tool search | Model starts with one tool, `search_tools(query)`; matches are added to the next call | Small context, but one extra round trip | Vague request where search returns the wrong tools |
| 3 | Routing | A short router call picks the Issues, PRs or CI sub-agent, each with its own toolset | Each agent sees a small tool set | "Link each open bug to the PR that fixed it" (needs two agents) |
| 4 | Prompt caching | Baseline with a fixed tool order; report cached tokens from the response | Cost per call falls if cached tokens are reported; context size does not | Change the tool list mid-session and the cache misses |
| 5 | Compact results | Server-side filters (`state`, `labels`, `per_page`) plus a client trimmer keeping `number`, `title`, `created_at` | Result tokens drop sharply | "Summarise the bug reports": the bodies were trimmed away |
| 6 | Composite tool | Mock server adds `triage_bugs(repo, count)` | One tool call, tiny payload | "Triage the oldest PRs instead": no such tool exists |
| 7 | Code Mode | Model gets `search_tools` and `execute_python`; script runs in the sandbox, calls go through the bridge | About 2 LLM calls, small payloads, the generated script on screen | Run the "break it" prompts from modes 1, 3 and 6: it handles them with new scripts |

**Metrics recorded for every run:**

- LLM calls, input tokens, output tokens and cached tokens (summed from each response's usage data)
- Tool calls, and tokens of tool results that entered the model's context
- Wall-clock time
- Correct or not: a checker confirms the right 5 issues got the comment in the mock server's state

For mode 4, confirm before the demo that your chosen free model reports cached tokens. If it does not, show the context size staying flat and explain the saving instead of claiming a number.

## UI design

One Streamlit page with three areas: a mode stepper on the left, the live run in the middle, and a comparison chart that grows with every run.

**Left sidebar: the mode stepper**

- Modes 0 to 7 as a vertical list, with Next and Back buttons for presenting.
- A short card for the selected mode: what it fixes, how, and its limitation, in three lines. This is the speaking prompt.
- Toggles: mock or real GitHub, and model name.

**Middle: the run**

- Task box, pre-filled with the triage task, plus a button to load the mode's "break it" prompt.
- **Run** button.
- A live trace: one row per step, either an LLM call (input and output tokens) or a tool call (tool name, result size in tokens). The rows make round trips countable at a glance.
- **Context viewer** (expander): exactly what was sent to Gemini on the largest call: system prompt, tool specs, history. This is the moment the audience *sees* the data pipe.
- In Code Mode, a code panel shows the script the model wrote, and its printed output.
- The final answer, with a green or red badge from the correctness checker.

**Bottom: the scoreboard**

- Metric tiles for the current run: LLM calls, input tokens, tool-result tokens, seconds.
- A bar chart of input tokens per mode for every run so far, plus a table with all metrics. Results are saved to a JSON file, so a pre-recorded set can be loaded if the network fails.

## Build steps

Build in seven steps, each ending in something you can run; the baseline and the metrics come first because every later mode is measured against them.

1. **Project skeleton and keys.** Create the repo layout below, a `.env` with `GEMINI_API_KEY` from Google AI Studio, and confirm one plain Gemini call works and reports token usage.
2. **Mock GitHub MCP server.** With FastMCP, write the 4 real issue tools against an in-memory store of 100 seeded issues (8 labelled `bug`), plus about 85 realistic stub tools for PRs, Actions, repos and search, so the spec size matches the real server. Add `triage_bugs` behind a flag for mode 6, and a `reset()` for a clean state before each run.
3. **Baseline agent loop and metrics.** Connect with the `mcp` client, convert MCP tool schemas into Gemini function declarations, run the loop by hand, and record every call into a `RunResult`. Add the correctness checker.
4. **Fixes 1 to 6.** One strategy file each. They are small: a tool filter, a search meta-tool, a router prompt, a fixed tool order plus cached-token reporting, a result trimmer, and the composite-tool flag.
5. **Code Mode.** Generate Python stubs from each tool's input schema; build the bridge as a small local HTTP endpoint that checks an allowlist and forwards to the MCP client; run scripts in a throwaway Docker container with `--network none` except a route to the bridge, plus memory, CPU and 20-second limits. Return stdout, tracebacks and a size-capped output.
6. **Streamlit UI.** Wire the stepper, trace, context viewer, code panel and scoreboard to the strategies.
7. **Rehearse and record.** Run all 8 modes plus the break-it prompts three times, check rate-limit headroom, and save a results file as the offline backup.

```text
mcp-demo/
  app.py               # Streamlit UI
  agent/
    loop.py            # shared Gemini loop + metrics
    modes/             # baseline.py, scope.py, search.py, routing.py,
                       # caching.py, compact.py, composite.py, codemode.py
    checker.py         # did the right 5 issues get commented?
  mock_github/server.py  # FastMCP server, seed data, stub tools
  codemode/
    stubs.py           # generated from tool schemas
    bridge.py          # allowlist + forward to MCP client
    sandbox.Dockerfile
  results/             # saved runs for the offline backup
```

## Risks and fallbacks

The biggest live risk is the free tier's rate limits, so every run is kept short and a recorded backup is ready.

| Risk | Effect on stage | Fallback |
| --- | --- | --- |
| Free-tier rate limit (HTTP 429) | A run stalls mid-demo | Space runs out, retry with backoff, switch to the fallback model, or load the saved results file |
| Model output varies between runs | A fix looks better or worse than expected | Temperature 0, the same seed data every run, and quote the rehearsal averages |
| Code Mode script errors | Traceback instead of an answer | Return the traceback to the model for one retry; show it as a teaching moment |
| Prompt caching not reported on the free model | Mode 4 shows no saving | Present it as "same context size, lower price on paid tiers" without inventing numbers |
| Real GitHub mode posts to a real repo | Unwanted comments | Use mock data by default; real mode only against a throwaway repo you own |
| Free-tier data used for product improvement | Privacy | Fake data only, no real customer or company content |
| Docker unavailable on the demo laptop | Code Mode cannot run | Pre-record the Code Mode run; mention the sandbox requirement as a point in itself |

## Live demo script

About 15 minutes, switching to the app after the deck's "Possible fixes" slide and returning to the deck for the Code Mode architecture.

1. **Baseline (2 min).** Run it. Open the context viewer and scroll through the tool specs and issue JSON: "this is the data pipe". Point at the input-token tile.
2. **Scope tools (1.5 min).** Run it and show the drop. Then the break-it prompt about CI: "cheaper, but it lost capability".
3. **Tool search (1.5 min).** Run it. Count the extra row in the trace: the round trip it costs.
4. **Routing (1.5 min).** Run it, then the cross-domain break-it prompt.
5. **Prompt caching (1 min).** Run it. Show cached tokens if reported, and the context size staying the same.
6. **Compact results (1.5 min).** Run it. Result tokens fall. Break it with "summarise the bug reports".
7. **Composite tool (1 min).** One call, tiny payload. Break it with the PR variant: "nobody built that tool".
8. **Back to the deck (2 min)** for the Code Mode slides.
9. **Code Mode (3 min).** Run it. Show the script it wrote, the 2-call trace and the chart. Then rerun the three break-it prompts: it writes a new script for each.
10. **Close on the scoreboard:** the full chart across all 8 modes, then the "When to use what" slide.
