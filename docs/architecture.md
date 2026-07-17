# Architecture — AI Company OS

## Phase 6+: shared-company model (supersedes single-run model below for new work)

The original design (rest of this doc) spawned one isolated set of active
roles per submitted brief — effectively N separate companies. Per user
feedback, the real model is **one company, one shared employee pool,
multiple projects competing for the same people**: an idle Frontend Dev
who finishes work on Project A immediately becomes available to pick up
queued work on Project B.

- `app/company/roles.py` — `ROLE_POOLS`: each role has a `model`, a `cap`
  (max concurrent instances), and `structural` (pre-instantiated at
  startup vs. hired on demand). Structural roles — CEO, Architect,
  Delivery Manager, Chief of Staff, HR — are capped at 1 and always exist,
  since every project needs kickoff/decomposition/staffing regardless of
  what it asks for. Non-structural roles — Frontend Dev (cap 2), Backend
  Dev (cap 3), QA (cap 1), UI/UX Designer (cap 1) — start at **zero**
  instances and are hired only when project workload demands it. This is
  the literal implementation of "use employees based on requirement."

- `app/company/roster.py` — `Company`: the roster itself.
  `EmployeeInstance` is `idle` or `busy(project_id, task_id)`.
  `hire(role)` adds an instance up to cap (raises `HiringLimitReached`
  beyond it). `claim(role, project_id, task_id)` assigns the first idle
  instance of a role to a project's task; `release()` returns it to idle.
  Verified in `scripts/test_roster.py` — pre-instantiation, cap
  enforcement, and claim/release cycles all covered without spawning any
  `claude -p` calls (pure data-model test).

- `app/company/scheduler.py` — `Scheduler`: event-driven (no polling).
  `request_employee(role, project_id, task_id)` claims an idle instance
  immediately if one exists; otherwise hires one more (if the bounded rule
  fires and cap allows) or queues behind other pending requests for that
  role via an `asyncio.Future`. `release_employee()` returns an instance
  to idle and immediately resolves the oldest queued request for that
  role (FIFO), if any.

  Bounded hiring rule: `total_demand = busy_count + queue_depth + 1` for
  the incoming request; hire one more instance if `total_demand >
  active_count` and the role's cap isn't reached. Comparing against queue
  depth alone (an earlier bug caught by `scripts/test_scheduler.py`)
  ignored currently-busy instances — a 2nd simultaneous request for a
  role with exactly 1 (busy) instance never cleared the threshold and
  queued forever instead of hiring a 2nd. Fixed and verified: hire-on-demand,
  cap enforcement (2 frontend / 3 backend), and FIFO release-to-next-queued
  all covered with zero `claude -p` calls.

- `app/company/project.py` — `Project`: one client brief's lifecycle
  against the shared roster. CEO kickoff (team shape — which roles, not
  headcount) → **Architect blueprint** (a genuinely separate call/role now,
  not merged into CEO — produces the technical approach the Delivery
  Manager decomposes against) → Delivery Manager decomposition
  (dependency-aware: tasks list `depends_on`, and `_execute_task` awaits
  an `asyncio.Event` per dependency before requesting an employee) → task
  execution via `scheduler.request_employee`/`release_employee` → CEO
  final approval. `app/company/runtime.py` — `CompanyRuntime`: the
  singleton holding one `Company`, one `Scheduler`, and a `projects` dict;
  `submit_project()` is fire-and-forget, wraps `Project.run()` with its
  own failure backstop.

  Self-healing, per explicit user feedback that a no-human company can't
  have a dead-end "FAILED" state waiting on a human: (1) every `claude -p`
  call retries a couple of times before degrading to a safe fallback dict
  — most transient CLI hiccups never reach the task-attempt loop; (2) a
  task attempt that still fails is treated exactly like a QA rejection —
  retried, reassigned to a fresh pool instance after the 2nd failure; (3)
  only after exhausting attempts is a task **dropped** from scope, as a
  documented CEO decision, never a "failure" requiring human intervention.

  Two real bugs caught by testing before this was considered done:
  (a) the `architect` role existed in the roster but was never actually
  called — CEO kickoff still did all the reasoning inline, silently
  defeating the entire point of separating the roles; fixed by giving
  Architect its own blueprint call between kickoff and decomposition.
  (b) `_execute_task` ran QA unconditionally regardless of the CEO's
  `team_shape.qa` decision — caught via a real end-to-end smoke test where
  the CEO explicitly reasoned "nothing warranting dedicated QA" and the
  code ran (and permanently hired) QA anyway. Fixed to honor the flag,
  with a regression test (`scripts/test_qa_skip.py`) forcing `qa: false`
  and asserting QA is never claimed.

  HR narrates each hire with a short onboarding line (Haiku — the job
  doesn't need Sonnet-level reasoning), fired via the scheduler's
  `on_hire` callback as a background task so narration latency never
  blocks the actual hire/claim path.

  New API surface, additive alongside the untouched old `/runs` endpoints:
  `POST /company/projects`, `GET /company/projects`,
  `GET /company/projects/{id}`, `GET /company/projects/{id}/artifact-files`,
  `GET /company/projects/{id}/events` (SSE), `GET /company/roster`,
  `GET /company/events` (company-wide channel, currently hire events only).

  Verified with `scripts/test_company_e2e.py` (2 concurrent projects,
  fully mocked at the `run_agent` boundary, zero cost — proves pool
  sharing, Architect actually firing, HR narration) and one real smoke
  test through the live API with actual `claude -p` calls.

- **Phase 9 — task detail page.** `Task.history` (in `ledger.py`) now
  persists every attempt's full detail: which instance built it, dev
  summary, files written, which QA instance reviewed it, verdict, and
  reason. `Ledger.append_attempt()` appends (a plain field-replace via
  `update_task` can't do list appends). New endpoint
  `GET /company/projects/{id}/tasks/{task_id}` serves one task's full
  record. Frontend: added `react-router-dom`; the dashboard (renamed
  `ProjectDashboard.jsx`, repointed from `/runs` to `/company/projects`)
  now makes task cards clickable, routing to a dedicated `TaskDetail.jsx`
  page — a real page per the earlier decision, not a modal, since Phase 11
  builds out full multi-page navigation anyway. Verified with Playwright:
  submit → click a task card → attempt history renders with real data →
  back link returns to the dashboard, zero console errors.

  **A live bug caught mid-verification, not by inspection:** the org
  chart during a real run showed the Delivery Manager had assigned a
  whole task to `owner: "qa"` — treating QA as a build role instead of
  the automatic per-task reviewer it actually is. `dev_task_prompt("qa",
  ...)` had no scope entry for that role and raised `KeyError`, and
  because `_execute_task` had no outer try/except (that safety wrapper
  existed in the old single-project engine but was dropped when this was
  rewritten for the company model), the task froze at `in_progress`
  forever with empty history — invisible, and worse than a visible
  failure, since any dependent task would've hung on it indefinitely too.
  Fixed at three layers: (1) the decompose prompt now explicitly lists
  only buildable roles and says QA is never a task owner; (2)
  `dev_task_prompt` degrades to a generic scope for an unrecognized role
  instead of raising; (3) `_execute_task` regained an outer try/except
  that lands any exception in a terminal `dropped` state and always
  signals the per-task done-event, so dependents can never hang forever
  on a task that failed in a way nothing anticipated. All three covered
  by `scripts/test_bad_owner_regression.py`, which deliberately forces a
  qa-owned task and asserts it reaches a terminal state rather than
  freezing.

- **Phase 10 — conversational decision feed.** Reworked from a flat
  third-person status log into explicit **from → to** exchanges. Every
  `_call` now carries a `to_display` (who the result is conceptually
  addressed to — dev reports to QA, QA replies to the dev who built it,
  CEO briefs "the team" at kickoff and "the client" at final approval,
  Architect hands its blueprint to the Delivery Manager), and the
  Chief-of-Staff compression prompt (`chief_of_staff_message_prompt`)
  rewrites raw agent output as a first-person chat message instead of a
  third-person summary. `display_name(role, instance_id)` produces
  friendly labels ("Frontend Developer #2") for both the feed and HR's
  onboarding messages (previously showed the raw internal id). Frontend:
  new `ChatMessage` component renders each feed item as a bubble with a
  from→to header and a task-id chip, color-coded by kind (decision /
  message / qa-pass / qa-reject / reassignment / hire).

  Verified with a real run before considering it done, not just visual
  inspection: captured the live SSE stream and read the actual
  from_display/to_display/text on every event to confirm the phrasing
  reads like genuine team chat, not generic filler (e.g. Delivery Manager
  → the team: *"Frontend spinning up index.html with Feed Test heading
  and a styled button. Let's move."*). That same verification surfaced a
  real redundancy: kickoff/blueprint/final-approval each produced BOTH a
  verbose "decision" feed message and a casual compressed one for the
  same event, working directly against the "easier to follow" goal this
  phase was for. Fixed by dropping the decision-event feed message for
  those three call sites (the compressed conversational one already
  covers them; `decisions.md` still keeps the full text either way) while
  keeping it for the two cases with no corresponding agent call (a task
  dropped from scope). One CSS bug caught before shipping: the chat
  bubble's wrapper class (`chat-message`) collided with the literal kind
  value `"message"`, which would have made the generic color rule
  silently override the more specific decision/qa/reassignment colors for
  everything — renamed the wrapper to `chat-item`.

- **Phase 11 — multi-page frontend.** Three real routes now:
  `/` (`CompanyHome.jsx` — roster + project list + brief submission, polls
  `GET /company/roster` and `GET /company/projects` every 3s), `/projects/:id`
  (`ProjectDashboard.jsx` — unchanged org chart/task DAG/chat/cost/artifact
  panels, but now reached by navigation rather than only by fresh
  submission), and `/projects/:id/tasks/:taskId` (`TaskDetail.jsx`, from
  Phase 9, now correctly links back to the project instead of home).

  Reaching the dashboard by URL instead of only immediately after
  submitting required a real fix, not just a route add: SSE only streams
  events from subscribe-time onward, so a project reached via the list (or
  a page reload) would show empty tasks until the next live event
  happened to arrive. Added a `hydrate` reducer action that fetches
  `GET /company/projects/:id` on mount and populates tasks/status/team
  shape/cost before the SSE subscription takes over. Known, accepted gap:
  the chat feed can't be reconstructed this way (the snapshot has no
  message history), so revisiting an in-progress/finished project shows
  correct task state but an empty feed until new events arrive — fine for
  the common flow (submit → immediately observe), a real limitation for
  the secondary one (browse an old project from the list).

  The roster panel doubles as the "self-organizing" proof point at the
  company level: an active instance shows which project it's working on
  as a clickable link, and idle vs. "not yet hired" instances are visually
  distinguished — makes the shared-pool/dynamic-hiring behavior legible
  without having to explain it.

  Verified end-to-end in a real browser: home loads roster+empty list →
  submit → lands on `/projects/:id` with the correct brief heading →
  back link returns home with the project now listed and the CEO shown
  actively working on it → clicking the project card re-enters the
  dashboard (exercising hydration, not fresh submission) → task card
  click-through still works → task detail's back link returns to the
  project, not home. Zero console errors.

All eleven phases of the roadmap are now complete.

- **Old single-run engine (`app/orchestrator/engine.py`) is kept
  untouched as a known-working fallback** until the new scheduler-driven
  path is proven — per the phased build plan, don't rip out what already
  demos reliably while building the replacement.

## Execution mechanism

No Anthropic API key. Every "agent call" is a subprocess invocation of the
`claude` CLI in headless mode:

```
claude -p "<full prompt with embedded context>" \
  --model <sonnet|opus|haiku> \
  --output-format json \
  --dangerously-skip-permissions
```

Each call is stateless — no `--continue`/`--resume`. All context an agent
needs is embedded in its prompt, sourced from the ledger. This matches the
"ledger as sole communication channel" design: no agent ever needs
conversation history, only the current state of the ledger.

Concurrency confirmed safe via spike (2026-07-16): 3 concurrent `claude -p`
calls with mixed models (sonnet x2, haiku x1) completed cleanly, no
auth/session conflicts, real wall-clock speedup vs serial execution.

`--dangerously-skip-permissions` is required for unattended headless
execution — safe here because agents only write to the local ledger/repo
directory, never touch the host system beyond the project sandbox. If this
demo runs somewhere less trusted, swap to `--allowedTools` scoped to
Read/Write/Edit within the project dir.

Cost caveat: the CLI's `total_cost_usd` reflects API-equivalent pricing, not
actual Team-plan billing. Dashboard must label this "API-equivalent cost,"
not "cost."

## Ledger

Single directory (`/ledger`), three files, JSON/markdown, read by every
agent instead of replaying conversation history:

- `decisions.md` — append-only log of CEO-level decisions (kickoff scope +
  architecture note, team-shape call, final approval). Human-readable prose.
- `tasks.json` — the task DAG. Single source of truth for task state.
- `findings.md` — append-only QA findings, tagged by task id + attempt.

### tasks.json shape

```json
{
  "run_id": "uuid",
  "brief": "client's original request",
  "status": "kickoff | planning | executing | qa | done",
  "team_shape": {
    "frontend_dev": true,
    "backend_dev": true,
    "security_reviewer": false,
    "reason": "internal tool, no external user input surface"
  },
  "tasks": [
    {
      "id": "t1",
      "title": "Build landing page hero section",
      "owner": "frontend_dev",
      "depends_on": [],
      "status": "pending | in_progress | done | rejected | reassigned",
      "attempt": 1,
      "model": "sonnet",
      "output_ref": "artifact/frontend/index.html"
    }
  ]
}
```

## Escalation contract (bounded — not open negotiation)

1. QA rejects a task attempt → writes a finding with a concrete reason.
2. Delivery Manager reads the finding, reassigns the **same task** back to
   the **same role** with the finding appended as feedback (attempt + 1).
3. If a task is rejected a 2nd time → Delivery Manager reassigns to a
   **fresh instance** of that role (new subprocess call, no memory of the
   prior attempt except the finding) — this is the visible "reassignment"
   wow-moment.
4. If a task is rejected a 3rd time → forced escalation to CEO, who either
   simplifies the requirement or drops the task with a documented reason.

This guarantees termination in at most 3 QA cycles per task — no
open-ended agent-to-agent negotiation.

## Model routing

| Role | Model | Invocation frequency |
|---|---|---|
| CEO/Architect | opus | 2x per run (kickoff, final approval) + escalations |
| Delivery Manager | sonnet | every decomposition/reassignment decision |
| Frontend Dev | sonnet | per assigned task |
| Backend Dev | sonnet | per assigned task |
| QA/Reviewer | sonnet | per completed task |
| Chief of Staff | haiku | per event, compresses raw output → status line |

## Event stream (orchestrator → dashboard)

In-memory asyncio queue, drained by an SSE endpoint (`GET /events`).
Event types: `agent_started`, `agent_finished`, `decision`, `task_status`,
`qa_verdict`, `reassignment`, `run_complete`. Each event carries
`ts, agent, model, task_id, payload`. The Chief of Staff (haiku) converts
verbose agent output into the one-line `payload` shown in the feed —
Sonnet/Opus agents never spend tokens formatting for the UI.

## Directory layout

```
ai-company-os/
  backend/
    app/
      agents/        # prompt templates per role
      orchestrator/   # claude_runner.py, ledger.py, engine.py, escalation.py
      api/            # FastAPI app, SSE endpoint
    tests/
  frontend/           # React dashboard
  ledger/             # runtime output (gitignored per-run, schema is docs)
  docs/
```
