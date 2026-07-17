# AI Company OS

An AI-run software company: no human employees, only a human client. A
hierarchy of Claude models (Opus for executives, Sonnet for engineers,
Haiku for utility roles) plays every role — CEO, Architect, Delivery
Manager, Frontend Dev, Backend Dev, QA, UI/UX Designer, HR, Chief of
Staff — and builds real software from a one-line brief, staffing itself
elastically as work comes in.

No Anthropic API key required — every agent is a `claude -p` subprocess
call riding your existing Claude Code / Claude subscription auth.

**If you're using Claude Code in this repo, read [`CLAUDE.md`](CLAUDE.md)
first** — it has the full architecture, standing rules, and current
status written specifically so a fresh Claude session has complete
context without you re-explaining anything.

## Quickstart

Prerequisites: the `claude` CLI installed and authenticated, Python 3.11+,
Node 18+.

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

Open http://localhost:5173, submit a brief, and watch the company build
it live — org chart, task dependency graph, team chat feed, cost meter,
and the delivered artifact, all in real time.

Submitting a brief spawns real `claude -p` calls (1-3 min per run, real
API-equivalent cost) — for iterating on the code itself without that
cost, use the zero-cost mocked tests in `backend/scripts/test_*.py`.

## More

- [`CLAUDE.md`](CLAUDE.md) — architecture, design principles, standing
  rules, current status (start here if you're using Claude Code)
- [`docs/architecture.md`](docs/architecture.md) — detailed phase-by-phase
  build history and the reasoning behind each design decision
- `demo/` — a rehearsal video and screenshots of a full run
