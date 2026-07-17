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
python3 scripts/test_structured_intake.py    # P0 requirements reach every prompt
python3 scripts/test_discovery_round.py      # P1 pause/answer/skip/no-pause paths
python3 scripts/test_proposal_approval.py    # P2 approve/revise/timeout-auto-approve
python3 scripts/test_change_request.py       # P3 change requests against a done project
python3 scripts/test_budget_ceiling.py       # P4 budget-ceiling descoping
python3 scripts/test_client_agent.py         # Client Agent: discovery/proposal/one bounded follow-up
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

A first follow-up strategic pass then shipped **QA/staffing/DAG/resume**
improvements: QA now runs real validation commands instead of guessing
(`node --check`/`py_compile`/HTML parse) and must cite the output; a
contractor with a strong track record (tasks completed, first-attempt QA
pass rate — tracked on `EmployeeInstance`) gets promoted to full-time
instead of released, with an HR chat announcement; the flat task-card list
became `TaskGraph.jsx`, a real topologically-laid-out dependency graph; a
project left `interrupted` by a server restart can be resumed via the
dashboard instead of freezing forever. Plus a **Delete** button in the All
Projects tab, and the delivered-artifact preview opens in a new tab
instead of a small embedded iframe.

A second strategic pass then rebuilt **how projects get scoped and
approved**, since a single text box is nothing like how a real company
takes on client work:

- **Structured intake.** The single brief input became an expandable form
  (target audience, must-haves, out-of-scope, design notes, deadline,
  budget ceiling) — every field optional, all folded into the CEO/
  Architect/Delivery Manager prompts via `company/prompts.py
  format_requirements`.
- **Discovery round.** A new `account_manager` role reads the brief and
  asks 0-4 clarifying questions ONLY when genuinely ambiguous, pausing the
  project at `awaiting_client`; the client's answers get folded into
  `requirements` permanently.
- **Proposal sign-off.** Every project with real tasks pauses at
  `awaiting_approval` before any building starts, showing the task list
  and architecture note; one bounded revision is supported; auto-approves
  after a timeout (`PROPOSAL_APPROVAL_TIMEOUT_S`) so an absent client never
  hangs a project forever.
- **Change requests.** A `done`/`interrupted` project can be reopened via
  `Project.request_change()` — the Delivery Manager scopes new tasks
  against the EXISTING architecture/files (not a rebuild from scratch),
  builds/QAs just those, and re-finalizes. Every change is permanently
  recorded in that project's own `ledger.change_requests`. (Deliberately
  NOT supported on a project that's actively mid-build right now — same
  reasoning as "you queue a scope change, you don't interrupt an engineer
  mid-task.")
- **Budget enforcement.** A task not yet started gets descoped once
  accrued cost crosses the client's stated `budget_ceiling`; a task
  already mid-build finishes normally (`Project._budget_exceeded()`).
  Reference-file attachments (the other half of this pass's original
  scope) were explicitly cut as the lowest-ROI, most cuttable item.
- **Client Agent (auto-pilot).** An opt-in per-project checkbox
  ("Simulate client") lets an AI play the client instead of a real human:
  it answers discovery questions, approves/revises the proposal, and — the
  proactive half — reviews the delivered project once and MAY request
  exactly one follow-up change (never a second one; bounded the same way
  every other self-serve loop here is bounded). It is NOT a roster/
  `Company` role (no cap, no scheduler, no cross-project sharing —
  `project.py`'s `CLIENT_AGENT` is a plain stand-in, not an
  `EmployeeInstance`); it's stateless per call, grounded only in that
  project's own brief/requirements, exactly like every other agent here.
  Every simulated message is labeled `"the client (simulated)"` in the
  chat feed — never confused with a real human's decision — and the
  dashboard shows an "AUTO-PILOT" badge on any such project.

A baseline/comparison mode (single-Opus-instance vs. the full company, to
quantify the "org beats solo model" thesis with real numbers) was
deliberately **not** built — it was judged not worth the token cost for
this project's remaining time budget.
