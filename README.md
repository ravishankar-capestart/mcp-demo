# MCP to Code Mode: the demo app

One bug-triage task, run in eight modes (a baseline, six fixes and Code Mode) on Claude, with
the tokens, calls and time for each shown side by side. Built from
`docs/Demo App Plan MCP Fixes to Code Mode with Gemini.md`, with Claude in place of Gemini.

> Task (fixed): *Find the open bugs in `demo-org/api`, comment 'Triage: needs owner' on the 5
> oldest, and tell me what you did.*

## Setup

```bash
uv sync                                   # Python 3.11+, installs everything
cp .env.example .env                      # add ANTHROPIC_API_KEY
uv run python -m codemode.sandbox build   # build the Code Mode sandbox image once (needs Docker)
uv run streamlit run app.py
```

The model defaults to `claude-opus-5-5` at `medium` effort, falling back to `claude-sonnet-5-5`
when the main model is overloaded or rate limited. Change them in `.env` (`CLAUDE_MODEL`,
`CLAUDE_FALLBACK_MODEL`, `CLAUDE_EFFORT`) or in the sidebar. Runs cost real money: a baseline
run sends roughly 100k input tokens. For cheap rehearsals, set the model to `claude-haiku-5-5`.

## Rehearse and record the backup

```bash
uv run python rehearse.py --repeat 3 --break-its   # real Claude; writes results/backup.json
uv run python rehearse.py --scripted --out /tmp/dry.json   # dry run, no API key needed
```

In the UI, **Load backup** puts the recorded runs on the scoreboard if the network fails.
`--pause` spaces runs out if you hit rate limits.

## The modes

| # | Mode | What changes | Break it |
|---|------|--------------|----------|
| 0 | Baseline | All ~90 tool specs every call, raw JSON results in the history | none |
| 1 | Scope tools | Only `list_issues`, `get_issue`, `add_issue_comment`, `update_issue` | CI question: no Actions tools |
| 2 | Tool search | One `search_tools(query)` meta-tool; matches added on the next call | Vague request finds the wrong tools |
| 3 | Routing | Router call picks the Issues, PRs or CI sub-agent | Bug→PR linking needs two agents |
| 4 | Prompt caching | Baseline plus `cache_control`, fixed system prompt, sorted tools | Tool order reshuffled every call: cache misses |
| 5 | Compact results | Server-side filters + trimmer keeping `number`, `title`, `created_at` | "Summarise the bug reports": bodies trimmed |
| 6 | Composite tool | Server adds `triage_bugs(owner, repo, count)` | "Triage the oldest PRs": no such tool |
| 7 | Code Mode | `search_tools` + `execute_python`; script runs in Docker, calls go through the bridge | Reruns the break-its of modes 1, 3 and 6 |

Each run records LLM calls, input/output/cached tokens (from Claude's `usage` data), tool
calls, tool-result tokens that entered the context (estimated at about 4 characters per token),
wall-clock time, and a correctness check against the mock server's state.

## Layout

```text
app.py                  Streamlit UI: stepper, live trace, context viewer, code panel, scoreboard
rehearse.py             run all modes N times, save results/backup.json
agent/
  llm.py                Claude wrapper: manual tool use, usage, retries, fallback model, refusal fallback
  loop.py               shared agent loop, RunResult and metrics
  mcp_client.py         one MCP client (stdio); fresh mock server per run; hides admin_* tools
  checker.py            did the right 5 issues get the comment?
  tool_search.py        keyword search over the tool catalog (modes 2 and 7)
  modes/                baseline, scope, search, routing, caching, compact, composite, codemode
mock_github/
  server.py             MCPServer (the FastMCP successor in mcp 2.x): issues, PRs, CI + stubs
  catalog.py            ~75 stub tool definitions; tools denied in Code Mode
  data.py               100 seeded issues (8 open bugs), 20 PRs, CI runs with a failed nightly
codemode/
  stubs.py              generates the `github` Python module from the tools' input schemas
  bridge.py             allowlist + call budget, forwards to the MCP client
  runner.py             runs inside the container
  sandbox.py            Docker runner (+ local backend for rehearsal) and image build
  sandbox.Dockerfile
results/                runs.json (every run, gitignored) and backup.json (offline backup)
tests/                  pytest suite with a scripted stand-in for Claude
```

## Deviations from the plan

- **Claude instead of Gemini.** The model layer (`agent/llm.py`) uses the Anthropic SDK with a
  hand-written tool-use loop. Claude caches only when asked, so mode 4 sets `cache_control`;
  the other modes don't. "Input tokens" counts the whole context of each call (uncached +
  cache reads + cache writes); "cached tokens" is the part read from the cache. Requests also
  opt in to Claude's server-side refusal fallback (`fallbacks: "default"`).
- **FastMCP → MCPServer.** In `mcp` 2.x FastMCP was renamed `mcp.server.mcpserver.MCPServer`; same API.
- **Bridge over stdio, not HTTP.** The container runs with `--network none` and no exception:
  the script's tool calls travel as JSON lines over the container's stdin/stdout to the bridge
  on the host. It is a tighter sandbox than opening a route to a local HTTP port, and it works
  on Docker Desktop for macOS. The bridge still enforces the allowlist (destructive tools such as
  `delete_file` and `merge_pull_request` are refused) and a 50-call budget.
- **Sandbox limits:** `--network none --read-only --cap-drop ALL --memory 256m --cpus 1
  --pids-limit 64`, non-root user, 20-second wall clock, printed output capped at 4,000 characters.
- **Two hidden harness tools** (`admin_reset`, `admin_state`) on the mock server reset the state
  and feed the checker. The model never sees them and the bridge refuses them.
- **Real GitHub mode** launches `ghcr.io/github/github-mcp-server` with
  `GITHUB_PERSONAL_ACCESS_TOKEN`. Edit the task to name your throwaway repo; the checker does not
  run there, and modes 1, 3, 5 and 6 depend on the mock server's tool names.

## Tests

```bash
uv run pytest            # 47 tests: mock server, checker, every mode, Code Mode sandbox (Docker), UI
uv run ruff check .
```

The tests use `tests/fake_llm.py`, a scripted model, so they need no API key. A Docker test
checks that the sandbox completes the task and has no network.
