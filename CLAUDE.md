# AI Company OS

## What this is

A hackathon project that demonstrates an AI-run software company: no human
employees, only a human client. A hierarchy of Claude models (Opus for
executives, Sonnet for engineers, Haiku for utility roles) plays every
role in a software company — CEO, Architect, Delivery Manager, Frontend
Dev, Backend Dev, QA, UI/UX Designer, HR, Chief of Staff — and builds real
software from a one-line client brief, staffing itself elastically as
work comes in. The thesis: a well-designed AI *organization* (roles,
hand-offs, review, escalation) can outperform a single powerful model
working alone, while staying cheap, by matching model tier to task
difficulty.

No Anthropic API key is used anywhere. Every "agent" is a subprocess call
to the `claude` CLI in headless mode (`claude -p ...`), riding whatever
Claude Code / Claude subscription authentication is already on this
machine.

**If you are a friend picking this up for the first time**, read this
whole file before touching code — it's written so a fresh Claude Code
session in this repo has full working context without you having to
re-explain the project. `docs/architecture.md` has the detailed
phase-by-phase build history if you want the full "why" behind a specific
piece.

## Prerequisites

- The `claude` CLI installed and authenticated (`claude auth login` or
  equivalent) — the backend shells out to it directly, no API key needed.
- Python 3.11+, Node 18+.

## Running it

```bash
# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.api.main:app --port 8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev   # http://localhost:5173
```

Submitting a brief through the UI spawns real `claude -p` calls — a full
run takes 1-3 minutes and has a real API-equivalent cost. Don't spam
submissions while testing; use the mocked test scripts below for anything
that doesn't need a real agent call.

## How it actually works

- **Shared company, not one-company-per-brief.** `app/company/runtime.py`
  (`CompanyRuntime`) owns one `Company` (roster) and one `Scheduler`
  shared across every submitted project. An idle Frontend Dev who
  finishes Project A immediately becomes available for Project B.
- **Two-tier employment** (`app/company/roster.py`): full-time staff are
  pre-instantiated at startup and never fired; contractors are hired on
  demand only when cross-project workload genuinely exceeds current
  headcount (`app/company/scheduler.py`'s bounded hiring rule), and
  released after a 45s idle grace period — *unless* their track record
  earns them a promotion to full-time instead (see P2 below).
- **The ledger is the only channel agents communicate through**
  (`app/orchestrator/ledger.py`) — every agent call is stateless; all
  context comes from what's embedded in the prompt, sourced from the
  ledger's JSON/markdown files, never from conversation history.
- **Self-healing by design, no dead-end "FAILED" states**: a failed task
  attempt is retried, then reassigned to a fresh instance of the same
  role after the 2nd rejection, then dropped from scope (a documented CEO
  decision) after the 3rd. Nothing waits on a human to unstick it.
- **Everything persists across server restarts.** `ledger/projects/`
  holds one directory per project, never deleted automatically — a
  restarted server reloads every project from disk. Projects interrupted
  mid-run get marked `interrupted` (in-memory only) and can be resumed
  via the dashboard's "Resume project" button, which re-executes only the
  unfinished tasks rather than restarting from scratch.

## Standing rules for anyone (human or Claude) working in this repo

- **Never `rm -rf` anything under `ledger/projects/`** — that's real,
  permanent build history the project owner cares about. The app has its
  own explicit, user-initiated **Delete** button in the All Projects tab
  for when a project genuinely should go away; use that path (or its
  `DELETE /company/projects/{id}` endpoint), not a raw filesystem delete,
  and only when the human operating the app asks for it.
- Prefer the **mocked regression tests** in `backend/scripts/test_*.py`
  over real `claude -p` runs while iterating — they exercise the full
  `Project`/`CompanyRuntime` pipeline with a fake `run_agent`, zero API
  cost, and catch most orchestration bugs (see "Testing" below).
- The tests' `fake_run_agent` mocks must accept `(prompt, model, cwd,
  timeout_s=..., on_step=None, allowed_tools=None)` — every time
  `run_agent`'s/`_call`'s real signature changes, update all
  `fake_run_agent` definitions to match, or they fail with a
  `TypeError` that gets silently swallowed by `Project.run()`'s own
  backstop and just looks like an empty result.

## Testing

```bash
cd backend && source .venv/bin/activate
python3 scripts/test_company_e2e.py          # shared-pool concurrency, HR narration
python3 scripts/test_qa_skip.py              # CEO-decided no-QA path is honored
python3 scripts/test_bad_owner_regression.py # bad task ownership degrades, doesn't hang
python3 scripts/test_scheduler.py            # hire/claim/release/grace-period logic
python3 scripts/test_promotion.py            # strong contractor -> full-time promotion
python3 scripts/test_resume.py               # interrupted project resumes correctly
```

All fully mocked at the `run_agent` boundary — no real cost, no `claude`
CLI calls made.

## Directory layout

```
ai-company-os/
  backend/
    app/
      agents/prompts.py       # role-agnostic prompt templates (dev/QA/etc.)
      company/                # the shared-company model — see below
        roles.py              # ROLE_POOLS: model, cap, structural vs. on-demand
        roster.py              # Company: the roster + performance tracking
        scheduler.py           # Scheduler: claim/hire/release, promotion logic
        project.py             # Project: one brief's lifecycle
        runtime.py             # CompanyRuntime: the shared singleton
        prompts.py             # company-model-specific prompts (kickoff, HR, ...)
      orchestrator/
        claude_runner.py       # wraps `claude -p` subprocess calls
        ledger.py               # Task/Ledger — the sole inter-agent channel
        engine.py               # OLDER single-project engine, kept as fallback
      api/main.py              # FastAPI app, all REST + SSE endpoints
    scripts/test_*.py          # mocked regression tests, zero API cost
  frontend/src/
    CompanyHome.jsx            # roster + live projects + brief submission
    AllProjects.jsx            # full permanent project history + delete
    ProjectDashboard.jsx       # org chart, task DAG, chat feed, cost, artifact
    TaskGraph.jsx              # dependency-DAG visualization (SVG)
    TaskDetail.jsx             # per-task attempt history, live tool-call steps
  ledger/
    projects/                 # one dir per project — NEVER auto-deleted
    runs/                     # old single-run engine's output (gitignored)
  docs/architecture.md         # full phase-by-phase build history/rationale
  demo/                        # rehearsal video + screenshots
```

## Current status

Core build (phases 1-17) is complete and working end-to-end: shared
company roster, elastic contractor hiring, dependency-aware task DAG,
conversational chat feed, live tool-call execution steps, self-healing
retry/reassign/drop, full persistence across restarts.

On top of that, a follow-up strategic pass (P1-P4) has also shipped:

- **P1 — QA that actually executes.** QA no longer just reads files and
  guesses; it runs real validation commands (`node --check`,
  `python3 -m py_compile`, an HTML parse check) and must cite the real
  output in its verdict.
- **P2 — Performance-informed staffing.** Per-instance track record
  (tasks completed, first-attempt QA pass rate) is tracked on each
  `EmployeeInstance`; a contractor with a strong record gets promoted to
  full-time instead of released, with an HR chat announcement. Surfaced
  in the roster UI.
- **P3 — Real DAG visualization.** The flat task-card list was replaced
  with `TaskGraph.jsx`, a real topologically-laid-out dependency graph
  with SVG connectors.
- **P4 — Resume interrupted projects.** A project left `interrupted` by a
  server restart can be resumed via the dashboard, re-executing only its
  unfinished tasks instead of freezing forever.

Two more small UX additions on top of that: a **Delete** button in the
All Projects tab (refuses to delete a still-running project), and the
delivered-artifact preview now opens in a new browser tab instead of a
small embedded iframe.

A baseline/comparison mode (single-Opus-instance vs. the full company, to
quantify the "org beats solo model" thesis with real numbers) was
deliberately **not** built — it was judged not worth the token cost for
this project's remaining time budget.
