"""Core orchestration: runs one client brief through the full company
lifecycle. Headless — no UI dependency, only event emission for whoever
is listening (SSE endpoint, or a test harness printing to console)."""
import asyncio
import json
import os
import re
import uuid
from typing import Optional

from app.config import ROLES, MAX_QA_ATTEMPTS_BEFORE_CEO_ESCALATION, REASSIGN_AFTER_ATTEMPT
from app.orchestrator.claude_runner import run_agent, ClaudeCallError
from app.orchestrator.ledger import Ledger, Task
from app.orchestrator.events import emit
from app.agents import prompts


def _parse_json_result(text: str, fallback: dict) -> dict:
    """Agents run through the full Claude Code tool-use loop, not a raw
    completion — they sometimes wrap the requested JSON in prose or tool
    narration despite instructions. Try progressively looser extraction
    before giving up; a parse miss should degrade, not crash the run."""
    candidates = [text.strip()]

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        candidates.append(fenced.group(1))

    brace_match = re.search(r"\{.*\}", text, re.DOTALL)
    if brace_match:
        candidates.append(brace_match.group(0))

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue

    return {**fallback, "_raw_text": text[:500], "_parse_failed": True}


class Run:
    def __init__(self, brief: str, runs_root: str):
        self.run_id = str(uuid.uuid4())
        self.brief = brief
        self.run_dir = os.path.join(runs_root, self.run_id)
        self.artifact_dir = os.path.join(self.run_dir, "artifact")
        os.makedirs(self.artifact_dir, exist_ok=True)
        self.ledger = Ledger(self.run_dir, self.run_id, brief)
        self.total_cost = 0.0

    async def _call(self, role: str, task_id: Optional[str], prompt: str, fallback: Optional[dict] = None) -> dict:
        model = ROLES[role].model
        await emit(self.run_id, "agent_started", agent=role, model=model, task_id=task_id)
        result = await run_agent(prompt, model=model, cwd=self.run_dir)
        self.total_cost += result.cost_usd
        status_line = await self._compress(role, result.text)
        await emit(
            self.run_id, "agent_finished", agent=role, model=model, task_id=task_id,
            payload={"status_line": status_line, "cost_usd": result.cost_usd, "duration_ms": result.duration_ms},
        )
        if result.is_error:
            raise ClaudeCallError(f"{role} call errored: {result.text[:500]}")
        parsed = _parse_json_result(result.text, fallback or {})
        if parsed.get("_parse_failed"):
            await emit(
                self.run_id, "decision", agent=role, task_id=task_id,
                payload=f"[parse fallback] {role} response wasn't valid JSON — used defaults",
            )
        return parsed

    async def _compress(self, role: str, raw_text: str) -> str:
        try:
            model = ROLES["chief_of_staff"].model
            result = await run_agent(
                prompts.chief_of_staff_compress_prompt(role, raw_text), model=model, cwd=self.run_dir, timeout_s=30,
            )
            self.total_cost += result.cost_usd
            return result.text.strip()
        except ClaudeCallError:
            return raw_text[:100]

    async def run(self):
        # 1. CEO kickoff — team shape decision (Opus)
        kickoff = await self._call(
            "ceo", None, prompts.ceo_kickoff_prompt(self.brief),
            fallback={
                "team_shape": {"frontend_dev": True, "backend_dev": False, "security_reviewer": False},
                "reason": "defaulted to frontend-only after an unparseable CEO response",
                "architecture_note": "n/a",
            },
        )
        await self.ledger.set_team_shape(kickoff["team_shape"])
        await self.ledger.record_decision(
            "CEO/Architect (kickoff)",
            f"Team shape: {kickoff['team_shape']} — {kickoff['reason']}\n{kickoff['architecture_note']}",
        )
        await emit(self.run_id, "decision", agent="ceo", payload=kickoff["reason"])
        await emit(self.run_id, "team_shape", payload=kickoff["team_shape"])
        await self.ledger.set_status("planning")

        # 2. Delivery Manager decomposition (Sonnet)
        decomposition = await self._call(
            "delivery_manager", None,
            prompts.delivery_manager_decompose_prompt(self.brief, kickoff["team_shape"]),
            fallback={"tasks": []},
        )
        tasks = [Task(id=t["id"], title=t["title"], owner=t["owner"]) for t in decomposition["tasks"]]
        await self.ledger.add_tasks(tasks)
        await self.ledger.set_status("executing")
        for t in tasks:
            await emit(self.run_id, "task_status", task_id=t.id, payload={"status": "pending", "owner": t.owner, "title": t.title})

        # 3. Parallel execution with bounded QA escalation loop per task.
        # return_exceptions=True so one task's hard failure (e.g. a CLI
        # timeout) can't cancel its sibling tasks via gather's default
        # fail-fast behavior — each task already catches its own errors
        # in _execute_task, this is a last-resort backstop.
        await asyncio.gather(*(self._execute_task(t) for t in tasks), return_exceptions=True)

        # 4. CEO final approval (Opus)
        await self.ledger.set_status("qa")
        summary_lines = "\n".join(
            f"- {t.title} ({t.owner}): {t.status}" for t in self.ledger.tasks.values()
        )
        final = await self._call(
            "ceo", None,
            prompts.ceo_final_summary_prompt(self.brief, summary_lines, self.total_cost),
            fallback={"approved": True, "summary": "Final CEO summary was unparseable; see decisions.md and tasks.json for raw results."},
        )
        await self.ledger.record_decision("CEO (final approval)", final["summary"])
        await self.ledger.set_status("done")
        await emit(self.run_id, "run_complete", payload={"approved": final["approved"], "summary": final["summary"], "total_cost_usd": self.total_cost})
        return final

    async def _execute_task(self, task: Task):
        try:
            await self._execute_task_inner(task)
        except Exception as e:
            # A hard failure here (CLI timeout, unexpected error) must not
            # vanish silently — without this, the whole run would hang at
            # "in_progress" forever with no signal to the dashboard.
            await self.ledger.update_task(task.id, status="failed")
            await self.ledger.record_decision(
                "System (task failure)", f"Task '{task.title}' failed with an unrecoverable error: {e}",
            )
            await emit(self.run_id, "task_status", task_id=task.id, payload={"status": "failed", "error": str(e)})

    async def _execute_task_inner(self, task: Task):
        feedback = None
        current_owner = task.owner
        for attempt in range(1, MAX_QA_ATTEMPTS_BEFORE_CEO_ESCALATION + 1):
            await self.ledger.update_task(
                task.id, status="in_progress", attempt=attempt, owner=current_owner,
                model=ROLES[current_owner].model,
            )
            await emit(self.run_id, "task_status", task_id=task.id, payload={"status": "in_progress", "attempt": attempt, "owner": current_owner})

            dev_result = await self._call(
                current_owner, task.id,
                prompts.dev_task_prompt(current_owner, self.brief, task.title, feedback),
                fallback={"summary": "", "files_written": []},
            )
            files = dev_result.get("files_written", [])

            qa_result = await self._call(
                "qa", task.id,
                prompts.qa_review_prompt(self.brief, task.title, files),
                fallback={"pass": False, "reason": "QA response was unparseable — failing safe and retrying"},
            )
            await self.ledger.record_finding(task.id, attempt, "pass" if qa_result["pass"] else "fail", qa_result["reason"])
            await emit(self.run_id, "qa_verdict", task_id=task.id, payload=qa_result)

            if qa_result["pass"]:
                await self.ledger.update_task(task.id, status="done", output_ref=",".join(files))
                await emit(self.run_id, "task_status", task_id=task.id, payload={"status": "done"})
                return

            feedback = qa_result["reason"]
            if attempt == REASSIGN_AFTER_ATTEMPT:
                await self.ledger.update_task(task.id, status="reassigned")
                await emit(
                    self.run_id, "reassignment", task_id=task.id,
                    payload={"reason": f"2nd rejection — reassigning to a fresh {current_owner} instance", "role": current_owner},
                )
                # "fresh instance" — next claude -p call has no memory of the prior attempt,
                # only the finding, so this is genuinely a new instance, not a label.

        # exhausted attempts without a pass — forced CEO escalation
        await self.ledger.update_task(task.id, status="rejected")
        await self.ledger.record_decision(
            "CEO (escalation)",
            f"Task '{task.title}' failed QA {MAX_QA_ATTEMPTS_BEFORE_CEO_ESCALATION} times. Dropping from scope.",
        )
        await emit(self.run_id, "task_status", task_id=task.id, payload={"status": "rejected", "escalated": True})
