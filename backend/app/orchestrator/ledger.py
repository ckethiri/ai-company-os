"""The shared ledger — sole communication channel between agents.

Single JSON file (tasks.json) plus two append-only markdown logs
(decisions.md, findings.md). One Ledger instance per run, guarded by an
asyncio.Lock since all access happens within one event loop.
"""
import json
import os
from dataclasses import dataclass, field, asdict
from typing import Optional
import asyncio


@dataclass
class Task:
    id: str
    title: str
    owner: str  # role name, e.g. "frontend_dev"
    depends_on: list[str] = field(default_factory=list)
    status: str = "pending"  # pending|in_progress|done|dropped|reassigned
    attempt: int = 1
    model: str = ""
    output_ref: Optional[str] = None
    instance_id: Optional[str] = None  # e.g. "frontend_dev#2" — which pool member is/was on this
    history: list = field(default_factory=list)  # full per-attempt record — see Ledger.append_attempt


class Ledger:
    def __init__(self, run_dir: str, run_id: str, brief: str):
        self.run_dir = run_dir
        self.run_id = run_id
        self.brief = brief
        self.status = "kickoff"
        self.team_shape: dict = {}
        self.tasks: dict[str, Task] = {}
        self.chat: list[dict] = []
        self.total_cost: float = 0.0
        self._lock = asyncio.Lock()
        os.makedirs(run_dir, exist_ok=True)
        self._decisions_path = os.path.join(run_dir, "decisions.md")
        self._findings_path = os.path.join(run_dir, "findings.md")
        self._tasks_path = os.path.join(run_dir, "tasks.json")
        self._chat_path = os.path.join(run_dir, "chat.jsonl")
        open(self._decisions_path, "a").close()
        open(self._findings_path, "a").close()
        if os.path.exists(self._chat_path):
            # Re-hydrates chat history on server restart / re-instantiation
            # (Phase 15 relies on this for reloading past projects from
            # disk) — not just for a fresh in-memory instance.
            with open(self._chat_path) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self.chat.append(json.loads(line))
        else:
            open(self._chat_path, "a").close()
        if os.path.exists(self._tasks_path):
            # Re-hydrates status/team_shape/tasks from a previous run of
            # this same project — this plus the chat reload above is what
            # lets CompanyRuntime reconstruct past projects after a server
            # restart instead of losing them (per "don't delete projects
            # which are built").
            with open(self._tasks_path) as f:
                saved = json.load(f)
            self.brief = saved.get("brief", brief)
            self.status = saved.get("status", "kickoff")
            self.team_shape = saved.get("team_shape", {})
            self.total_cost = saved.get("total_cost_usd", 0.0)
            for t in saved.get("tasks", []):
                self.tasks[t["id"]] = Task(**t)

    async def record_decision(self, author: str, text: str):
        async with self._lock:
            with open(self._decisions_path, "a") as f:
                f.write(f"## {author}\n{text}\n\n")

    async def record_finding(self, task_id: str, attempt: int, verdict: str, reason: str):
        async with self._lock:
            with open(self._findings_path, "a") as f:
                f.write(f"### task={task_id} attempt={attempt} verdict={verdict}\n{reason}\n\n")

    async def set_team_shape(self, shape: dict):
        async with self._lock:
            self.team_shape = shape
            self._flush()

    async def add_tasks(self, tasks: list[Task]):
        async with self._lock:
            for t in tasks:
                self.tasks[t.id] = t
            self._flush()

    async def update_task(self, task_id: str, **fields):
        async with self._lock:
            t = self.tasks[task_id]
            for k, v in fields.items():
                setattr(t, k, v)
            self._flush()

    async def append_attempt(self, task_id: str, record: dict):
        """Appends one attempt's full detail (dev summary, files, QA verdict)
        — this is what backs the task detail drill-down page. `update_task`
        can't do this via setattr since it's a list append, not a field
        replace."""
        async with self._lock:
            self.tasks[task_id].history.append(record)
            self._flush()

    async def set_status(self, status: str):
        async with self._lock:
            self.status = status
            self._flush()

    async def add_cost(self, amount: float):
        """Persists accrued API-equivalent cost so it survives a server
        restart — without this, a reloaded historical project would show
        $0 despite real cost having been spent building it."""
        async with self._lock:
            self.total_cost += amount
            self._flush()

    async def record_chat(self, kind: str, from_display: str, to_display: Optional[str], text: str, task_id: Optional[str] = None):
        """Persists one chat-feed message so it survives navigation away
        from the project page and server restarts — SSE alone only reaches
        subscribers live, in-memory-only state was the gap that made the
        feed go empty on navigation."""
        entry = {"kind": kind, "from": from_display, "to": to_display, "text": text, "taskId": task_id}
        async with self._lock:
            self.chat.append(entry)
            with open(self._chat_path, "a") as f:
                f.write(json.dumps(entry) + "\n")

    def _flush(self):
        payload = {
            "run_id": self.run_id,
            "brief": self.brief,
            "status": self.status,
            "team_shape": self.team_shape,
            "total_cost_usd": self.total_cost,
            "tasks": [asdict(t) for t in self.tasks.values()],
        }
        with open(self._tasks_path, "w") as f:
            json.dump(payload, f, indent=2)

    def snapshot(self) -> dict:
        return {
            "run_id": self.run_id,
            "brief": self.brief,
            "status": self.status,
            "team_shape": self.team_shape,
            "total_cost_usd": self.total_cost,
            "tasks": [asdict(t) for t in self.tasks.values()],
        }
