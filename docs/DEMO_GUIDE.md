# Demo guide: how the code works and how to present it

This guide is in two parts. **Part 1** explains the code, so you can answer "how does it
work?" on stage. **Part 2** is the presenter's runbook: setup, the checks the day before,
the live script with what to click and what to say, and what to do when something breaks.

The plan this app implements is `docs/Demo App Plan MCP Fixes to Code Mode with Gemini.md`.
The app uses **Claude** (Anthropic API) in place of Gemini; everything else follows the plan.

---

## Part 1: How the code works

### The idea in one paragraph

One task, *"Find the open bugs in `demo-org/api`, comment 'Triage: needs owner' on the 5
oldest, and tell me what you did"*, is run eight times. Every run uses the same data, the
same model and the same agent loop. The only thing that changes is the **strategy**: which
tools the model sees, and what happens when it calls one. Every run is measured the same
way, so the audience can compare the bills directly.

### The parts and how a run flows

```text
                         app.py (Streamlit UI)  /  rehearse.py (CLI)
                                      │  mode.run(task, env)
                                      ▼
                 agent/modes/<mode>.py   (one strategy per file)
                    │ picks tools, handles calls
                    ▼
                 agent/loop.py  tool_loop()  ◄──►  agent/llm.py  (Claude)
                    │ every call recorded by Recorder → RunResult
                    ▼
                 agent/mcp_client.py  GitHubMCP  ── stdio ──►  mock_github/server.py
                    ▲                                          (fresh process per run)
                    │ only in Code Mode:
   codemode/sandbox.py (Docker) ◄── stdin/stdout ──► codemode/bridge.py (allowlist)
```

A run goes like this:

1. **The UI calls `mode.run(task, env)`** ([agent/modes/base.py](../agent/modes/base.py)).
   `run()` starts a fresh mock GitHub server, resets its data, calls the mode's own
   `execute()`, then asks the checker whether the work was really done. It also times the run
   and catches errors, so a failure shows up on screen instead of crashing the app.
2. **The mode prepares its tools** and hands them to the shared loop. For example,
   Scope passes 4 tools, Baseline passes all 93, and Code Mode passes 2.
3. **The loop runs Claude by hand** ([agent/loop.py](../agent/loop.py), `tool_loop()`). It
   calls the model, runs any function calls it asks for, adds the results to the history and
   repeats until the model answers in plain text, for at most 12 model calls. We run the loop
   ourselves, instead of letting the SDK call tools automatically, so that every call and
   every token can be counted.
4. **The `Recorder` adds up the metrics** as each step happens and sends each step to the UI,
   which is how the live trace fills in row by row.
5. **The checker** ([agent/checker.py](../agent/checker.py)) reads the mock server's state
   and confirms that exactly the 5 right issues got the comment. It checks what was done to
   the data, not what the model claims it did.

### Folder by folder

| Path | What it does |
|------|--------------|
| [app.py](../app.py) | Streamlit page: mode stepper, task box, break-it buttons, live trace, context viewer, code panel, scoreboard. |
| [rehearse.py](../rehearse.py) | Runs every mode (and break-its) N times from the terminal; saves `results/backup.json`. |
| [agent/llm.py](../agent/llm.py) | Claude wrapper. Turns MCP tool schemas into Claude tool definitions (`clean_schema`), reads token usage (input, output, cache reads and writes), lets the SDK retry 429/5xx/529 and then switches to the fallback model. Opts in to Claude's server-side refusal fallback. Times out a stuck call after 120 s. Keeps a snapshot of each request for the context viewer. |
| [agent/loop.py](../agent/loop.py) | The shared loop, the fixed `TASK`, `RunResult` (all metrics for one run), `Step` (one row in the trace) and `Recorder`. |
| [agent/mcp_client.py](../agent/mcp_client.py) | `GitHubMCP`: one MCP client over stdio. Starts the mock server (or the official GitHub server in "real" mode) and hides the `admin_*` tools from the model. |
| [agent/checker.py](../agent/checker.py) | Correctness checks and the break-it prompts. |
| [agent/tool_search.py](../agent/tool_search.py) | Keyword search over tool names and descriptions, used by modes 2 and 7. |
| [agent/modes/](../agent/modes/) | One file per strategy (below). `__init__.py` lists them in demo order. |
| [mock_github/server.py](../mock_github/server.py) | The MCP server. Issue, PR and CI tools work for real against in-memory data; `triage_bugs` only exists when `MOCK_GITHUB_COMPOSITE=1`; `admin_reset` and `admin_state` are for the harness. |
| [mock_github/catalog.py](../mock_github/catalog.py) | About 75 stub tools with realistic names and parameters, so the tool list is as big as the real GitHub server's. Also lists the destructive tools Code Mode refuses. |
| [mock_github/data.py](../mock_github/data.py) | Seed data: 100 issues (8 open bugs; the 5 oldest are #7, #19, #23, #38, #44), 20 PRs (5 open ones say "Fixes #n"), CI runs where last night's run failed on a Postgres timeout. |
| [codemode/stubs.py](../codemode/stubs.py) | Generates a `github` Python module from the tool schemas: one typed function per tool. |
| [codemode/sandbox.py](../codemode/sandbox.py) | Starts the Docker container, passes it the script, relays its tool calls to the bridge, enforces the 20 s limit, caps output at 4,000 characters. |
| [codemode/runner.py](../codemode/runner.py) | Runs inside the container: loads the `github` module, runs the script, captures what it prints. |
| [codemode/bridge.py](../codemode/bridge.py) | The only way out of the sandbox: checks the allowlist and a 50-call budget, then forwards to the MCP client. |
| [tests/](../tests/) | 45 pytest tests. `fake_llm.py` is a scripted model, so the tests need no API key. |

### The eight strategies in code

| # | File | What the code actually does |
|---|------|-----------------------------|
| 0 | [baseline.py](../agent/modes/baseline.py) | Sends every tool on every call; raw results go into the history. |
| 1 | [scope.py](../agent/modes/scope.py) | `pick()` keeps 4 tools; any other tool name is refused. |
| 2 | [search.py](../agent/modes/search.py) | The model starts with only `search_tools`. Each search adds its top 5 matches to `loaded`, which is sent on the next call. |
| 3 | [routing.py](../agent/modes/routing.py) | One extra model call with no tools picks `issues`, `prs` or `ci`; then the loop runs with that agent's 6 tools. |
| 4 | [caching.py](../agent/modes/caching.py) | All tools, sorted by name, with `cache_control` on every call, so Claude writes the prefix (tools, system, history) to its cache once and reads it back afterwards. Break-it reshuffles the tool order each call, so every call misses. |
| 5 | [compact.py](../agent/modes/compact.py) | The 4 scoped tools, a prompt telling the model to use server filters, and `trim()` that keeps only `number`, `title`, `created_at`. |
| 6 | [composite.py](../agent/modes/composite.py) | Starts the server with `composite=True` and adds `triage_bugs` to the 4 tools. |
| 7 | [codemode.py](../agent/modes/codemode.py) | Two tools: `search_tools` (returns Python signatures) and `execute_python`. Tool results stay inside the script; only what it prints goes back to the model. |

### What the numbers mean

| Metric | Where it comes from |
|--------|---------------------|
| LLM calls, input / output / cached tokens | Claude's `usage` on each response, summed. Input is the full context of each call (uncached + cache reads + cache writes); cached is the part read from the cache. Output includes thinking tokens. |
| Tool calls | Every tool call, including those made inside the Code Mode sandbox. |
| Tool-result tokens | Size of tool results that **entered the model's context**, estimated at 4 characters per token. Sandbox calls don't count, because their results never reach the model; that is the point of Code Mode. |
| Seconds | Wall clock for the whole run, including starting the server and the container. |
| Correct | The checker's verdict: yes / no / n/a (no automatic check for that prompt). |

### Code Mode security, in one breath

The model's script runs in a fresh Docker container with **no network at all**
(`--network none`), a read-only filesystem, no Linux capabilities, a non-root user, 256 MB of
memory, 1 CPU, 64 processes and 20 seconds. Its only way out is the `github` module, whose
calls travel as JSON lines over the container's stdin/stdout to the bridge on your laptop.
The bridge refuses anything not on its allowlist, including destructive tools like
`delete_file` and `merge_pull_request`, and stops after 50 calls.

---

## Part 2: Giving the demo

### One-time setup

```bash
cd /Users/ravi/Study/mcp
uv sync                                   # installs Python packages
cp .env.example .env                      # then paste ANTHROPIC_API_KEY
uv run python -m codemode.sandbox build   # builds the sandbox image (Docker Desktop must be running)
uv run pytest -q                          # expect: 47 passed
```

### The week before

- [ ] Choose the model in `.env`: `CLAUDE_MODEL` (default `claude-opus-5-5`),
      `CLAUDE_FALLBACK_MODEL` (default `claude-sonnet-5-5`), `CLAUDE_EFFORT` (default `medium`).
      Runs cost money; a baseline run sends roughly 100k input tokens. Rehearse cheaply with
      `claude-haiku-5-5`, then do the final recording on the model you will present with.
- [ ] Check your organisation's rate limits in the Claude Console.
- [ ] Do one full run in the UI and confirm mode 4 shows **cached tokens** above 0 from its
      second call on.
- [ ] Record the backup:
      `uv run python rehearse.py --repeat 3 --break-its`
      This writes `results/backup.json` and prints averages per mode. Note them down; quote
      these averages if a live number comes out odd.

### On the day

- [ ] Docker Desktop is running. Wi-Fi works (Claude is the only thing that needs the network).
- [ ] `uv run streamlit run app.py`, browser zoomed so the back row can read the tiles.
- [ ] Sidebar: GitHub = **Mock (offline)**, sandbox = **Docker (no network)**.
- [ ] Press **Clear scoreboard** so the chart starts empty.
- [ ] Do one warm-up run of mode 7 off-screen, so Docker is warm, then clear again.

### Screen tour (what the audience will see)

- **Sidebar:** the modes 0 to 7, **← Back / Next →**, and a blue card with *Fixes / How /
  Limit*. The card is your speaking prompt for each mode.
- **Middle:** the task box, **Default task** and **Break it: …** buttons, **▶ Run**, then the
  metric tiles and the live trace. In the trace, *LLM call* rows show tokens in and out,
  *tool → context* rows show how many tokens a result added to the context, and
  *tool in sandbox* rows (Code Mode only) never reach the model.
- **Below the run:** the green or red correctness badge, the final answer, the Code Mode
  script panel, and the **Context viewer** expander (the largest request, split into system
  prompt, tool specs and history).
- **Bottom:** the scoreboard, one bar per run (input tokens) plus a table of every metric.

### Live script (about 15 minutes)

Switch from the deck to the app after the "Possible fixes" slide.

| Time | Mode | Click | Point at / say |
|------|------|-------|----------------|
| 2 min | **0 Baseline** | ▶ Run | When it finishes, open the **Context viewer**: scroll the tool specs (93 tools) and the issue JSON in the history. *"This is the data pipe. We pay for all of it, on every call."* Point at the input-tokens tile. |
| 1.5 min | **1 Scope tools** | Next → ▶ Run | The bar drops sharply. Then **Break it: CI question** → ▶ Run: the agent can't answer because it has no Actions tools. *"Cheaper, but it lost capability."* |
| 1.5 min | **2 Tool search** | Next → ▶ Run | Count the rows in the trace: the extra `search_tools` round trips. *"Small context, but more round trips, and it only finds what you name well."* Optional: **Break it: Vague request**. |
| 1.5 min | **3 Routing** | Next → ▶ Run | First row: *Router call*, then the note naming the agent it picked. Then **Break it: Cross-domain request** → ▶ Run: the issues agent can't see PRs, so the badge goes red. |
| 1 min | **4 Prompt caching** | Next → ▶ Run | The **Cached tokens** tile: most of the input is read from the cache, at about a tenth of the price. *"The context is just as big; we just pay less for the repeated part."* Optional: the break-it reshuffles the tools and the cached tokens drop to 0. |
| 1.5 min | **5 Compact results** | Next → ▶ Run | **Tool-result tokens** tile falls. Then **Break it: Summarise the bug reports** → ▶ Run: the bodies were trimmed away, so it can't summarise. |
| 1 min | **6 Composite tool** | Next → ▶ Run | One tool call, tiny payload. Then **Break it: Triage the oldest PRs** → ▶ Run: *"Nobody built that tool."* |
| 2 min | Back to the deck | | The Code Mode architecture slides. |
| 3 min | **7 Code Mode** | Next → ▶ Run | Show the **script panel**: the short script the model wrote, and its printed output. The trace: a few LLM calls, the *tool in sandbox* rows that never reached the model. The chart drops to a sliver. Then run the three **Break it** buttons (CI, bug→PR links, PR triage): it writes a new script for each. |
| close | Scoreboard | scroll down | The full chart across all modes, then back to the deck's "When to use what" slide. |

Tips:
- Break-it runs are labelled "(break it)" on the scoreboard, so they don't muddle the
  comparison.
- Press **Default task** before running the next mode. Moving to another mode also resets
  the task.
- Runs take a few seconds to about 30 seconds. Talk over the live trace while it fills.

### When something goes wrong

| Symptom | What to do |
|---------|------------|
| A run stalls, or the error mentions 429 / 529 overloaded | The SDK retries 4 times with backoff, then the app tries the fallback model; a stuck call times out after 120 s. If it still fails, wait 30 seconds and run again, or press **Load backup** and present from the recorded runs. |
| Authentication error / "Could not resolve authentication method" | `ANTHROPIC_API_KEY` is missing from `.env` in the `mcp` folder. Fix it and restart Streamlit. |
| A model name error (404 / not found) | Change **Claude model** in the sidebar to a current model ID. |
| Code Mode shows a traceback | The model gets the traceback and usually fixes the script on its next try. Present it as a teaching moment: *"it debugs itself."* |
| Code Mode fails with a Docker error | Start Docker Desktop, then run `uv run python -m codemode.sandbox build`. Last resort: switch the sandbox to **Local (UNSAFE, rehearsal)**, and say out loud that it is not sandboxed. |
| A number looks very different from rehearsal | Model output varies between runs. Quote the rehearsal averages printed by `rehearse.py`. |
| No network at all | **Load backup** shows the recorded runs, with traces, scripts and context, on the scoreboard. |

### Questions the audience may ask

- **"Is this real GitHub?"** No: a local mock MCP server with fake data, so it is safe and the
  same every time. Its tool list matches the size of the real GitHub MCP server. The sidebar
  has a *Real* mode for a throwaway repo you own, using the official server.
- **"Are the token numbers real?"** The LLM numbers come straight from Claude's usage data.
  Tool-result tokens are an estimate (4 characters per token), used only to compare modes.
- **"Isn't running model-written code dangerous?"** Yes, which is why it runs in a locked-down
  container with no network, and every tool call passes an allowlist. That cost is the main
  trade-off of Code Mode: more moving parts to secure.
- **"Why not always use Code Mode?"** It needs a sandbox, a bridge and an allowlist, and adds
  latency for container start-up. For a small fixed workflow, a composite tool or scoped tools
  can be simpler.
