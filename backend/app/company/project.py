"""A single client project running against the shared company roster.

Self-healing by design — per user feedback, a no-human company can't have
a dead-end "FAILED" state waiting on a human to fix it:
  1. Each individual `claude -p` call retries a couple of times on its own
     (timeout, CLI error, bad JSON) before degrading to a safe fallback —
     most transient failures never even reach the task-attempt loop.
  2. If a task attempt still fails outright, it's treated exactly like a
     QA rejection: retried, then reassigned to a fresh pool instance after
     the 2nd failure — the same bounded mechanism as a real QA rejection.
  3. Only after exhausting all attempts is a task dropped from scope — and
     that's a documented CEO scope decision ("didn't clear QA after N
     tries by different people, moving on"), not a failure state.
"""
import asyncio
import os
from typing import Optional

from app.agents import prompts as role_prompts
from app.company import prompts as company_prompts
from app.company.roles import ROLE_POOLS
from app.company.scheduler import Scheduler
from app.orchestrator.claude_runner import run_agent, ClaudeCallError, DEFAULT_ALLOWED_TOOLS
from app.orchestrator.engine import _parse_json_result
from app.orchestrator.events import emit
from app.orchestrator.ledger import Ledger, Task

MAX_QA_ATTEMPTS = 3
REASSIGN_AFTER_ATTEMPT = 2
MAX_CALL_RETRIES = 2
# QA gets no Write/Edit (it reviews, it doesn't fix) but real execute access
# so it can actually run a validation command instead of just reading files
# and guessing — see qa_review_prompt in app/agents/prompts.py.
QA_ALLOWED_TOOLS = "Read,Bash(node:*),Bash(python3:*),Bash(npm:*)"


def display_name(role: str, instance_id: Optional[str] = None) -> str:
    label = ROLE_POOLS[role].display_name
    if instance_id and "#" in instance_id:
        return f"{label} #{instance_id.split('#')[1]}"
    return label


class Project:
    def __init__(self, brief: str, project_id: str, projects_root: str, scheduler: Scheduler):
        self.project_id = project_id
        self.scheduler = scheduler
        self.project_dir = os.path.join(projects_root, project_id)
        self.artifact_dir = os.path.join(self.project_dir, "artifact")
        os.makedirs(self.artifact_dir, exist_ok=True)
        self.ledger = Ledger(self.project_dir, project_id, brief)
        # If this project already existed on disk (reloaded after a server
        # restart — see CompanyRuntime._reload_projects_from_disk), the
        # ledger's own __init__ already pulled in the real brief/team_shape
        # from tasks.json; mirror that here rather than trusting the
        # possibly-stale `brief` argument.
        self.brief = self.ledger.brief
        self._task_done_events: dict[str, asyncio.Event] = {}
        self.team_shape: dict = self.ledger.team_shape
        # Live tool-call steps per task, most-recent attempt only — reset at
        # the start of each attempt, read by the task detail endpoint while
        # a task is in_progress, and folded into the attempt's permanent
        # history record once dev+QA both finish (see _execute_task_inner).
        self._live_steps: dict[str, list[dict]] = {}

    @property
    def total_cost(self) -> float:
        # Delegates to the ledger so cost survives a server restart —
        # a plain instance attribute would reset to 0 for reloaded
        # historical projects despite real money having been spent.
        return self.ledger.total_cost

    async def _call(
        self, instance, task_id: Optional[str], prompt: str, fallback: dict,
        to_display: str = "the team", step_kind: str = "dev",
        allowed_tools: str = DEFAULT_ALLOWED_TOOLS,
    ) -> dict:
        from_display = display_name(instance.role, instance.instance_id)
        last_error = None

        async def _on_step(tool_name: str, summary: str):
            step = {"tool": tool_name, "summary": summary, "kind": step_kind}
            self._live_steps.setdefault(task_id, []).append(step)
            await emit(self.project_id, "execution_step", task_id=task_id, payload=step)

        on_step = _on_step if task_id else None

        for _ in range(MAX_CALL_RETRIES):
            await emit(
                self.project_id, "agent_started", agent=instance.role, model=instance.model,
                task_id=task_id, payload={"instance_id": instance.instance_id, "from_display": from_display, "to_display": to_display},
            )
            try:
                result = await run_agent(
                    prompt, model=instance.model, cwd=self.project_dir, on_step=on_step, allowed_tools=allowed_tools,
                )
            except ClaudeCallError as e:
                last_error = e
                await emit(
                    self.project_id, "agent_finished", agent=instance.role, model=instance.model, task_id=task_id,
                    payload={
                        "status_line": f"call failed, retrying: {e}", "cost_usd": 0, "duration_ms": 0,
                        "instance_id": instance.instance_id, "from_display": from_display, "to_display": to_display,
                    },
                )
                continue

            await self.ledger.add_cost(result.cost_usd)
            status_line = await self._compress(from_display, to_display, result.text)
            await emit(
                self.project_id, "agent_finished", agent=instance.role, model=instance.model, task_id=task_id,
                payload={
                    "status_line": status_line, "cost_usd": result.cost_usd,
                    "duration_ms": result.duration_ms, "instance_id": instance.instance_id,
                    "from_display": from_display, "to_display": to_display,
                },
            )
            await self.ledger.record_chat("message", from_display, to_display, status_line, task_id)
            if result.is_error:
                last_error = ClaudeCallError(f"{instance.role} call errored: {result.text[:500]}")
                continue
            return _parse_json_result(result.text, fallback)

        # exhausted per-call retries — degrade to fallback rather than raising.
        # This is the first line of self-healing: most transient CLI hiccups
        # never propagate as far as the task-attempt loop below.
        return {**fallback, "_call_failed": True, "_error": str(last_error)}

    async def _compress(self, from_display: str, to_display: str, raw_text: str) -> str:
        try:
            result = await run_agent(
                company_prompts.chief_of_staff_message_prompt(from_display, to_display, raw_text),
                model=ROLE_POOLS["chief_of_staff"].model, cwd=self.project_dir, timeout_s=30,
            )
            await self.ledger.add_cost(result.cost_usd)
            return result.text.strip()
        except ClaudeCallError:
            return raw_text[:100]

    async def run(self):
        await self._guarded(self._run_inner())

    async def resume(self):
        """Re-drives a project that was interrupted mid-run by a server
        restart (see CompanyRuntime._reload_projects_from_disk). Nothing
        about a dead process's in-flight `claude -p` call can be recovered
        — only its results-so-far (persisted in tasks.json) — so this picks
        up from the ledger's saved state rather than replaying history."""
        await self._guarded(self._resume_inner())

    async def _guarded(self, coro):
        try:
            await coro
        except Exception as e:
            # Last-resort backstop — should be unreachable given the retry/
            # self-heal layers below, but a project must never just vanish.
            await self.ledger.set_status("done")
            backstop_text = f"Project completed with an internal issue rather than stalling: {e}"
            await self.ledger.record_decision("System", backstop_text)
            await self.ledger.record_chat("reassignment", "System", "the team", backstop_text)
            await emit(
                self.project_id, "run_complete",
                payload={"approved": False, "summary": f"Completed with an internal issue: {e}", "total_cost_usd": self.total_cost},
            )

    async def _resume_inner(self):
        if not self.ledger.tasks:
            # Interrupted before decomposition ever finished — there's
            # nothing partial to pick up, just start clean from kickoff.
            await self._run_inner()
            return

        self._task_done_events = {t.id: asyncio.Event() for t in self.ledger.tasks.values()}
        for t in self.ledger.tasks.values():
            if t.status in ("done", "dropped"):
                self._task_done_events[t.id].set()
            elif t.status in ("in_progress", "reassigned"):
                # Whatever process owned this attempt is gone — nothing is
                # actually working on it anymore, so it's pending work
                # again, not a live call to wait on.
                await self.ledger.update_task(t.id, status="pending")

        pending_tasks = [t for t in self.ledger.tasks.values() if t.status not in ("done", "dropped")]
        done_count = sum(1 for t in self.ledger.tasks.values() if t.status == "done")
        await self.ledger.set_status("executing")
        resume_text = (
            f"Resuming after an interruption — {done_count} task(s) already done, "
            f"{len(pending_tasks)} still need work."
        )
        await self.ledger.record_decision("System (resume)", resume_text)
        await emit(
            self.project_id, "decision", agent="ceo",
            payload={"text": resume_text, "from_display": display_name("ceo"), "to_display": "the team"},
        )
        await self.ledger.record_chat("decision", display_name("ceo"), "the team", resume_text)
        for t in pending_tasks:
            await emit(self.project_id, "task_status", task_id=t.id, payload={"status": "pending", "owner": t.owner, "title": t.title, "depends_on": t.depends_on})

        await asyncio.gather(*(self._execute_task(t) for t in pending_tasks), return_exceptions=True)
        await self._finalize()

    async def _run_inner(self):
        # 1. CEO kickoff — a shared, cap=1 resource, so kickoffs across
        # concurrent projects naturally serialize (one CEO can't think about
        # two things at once) while engineering work below parallelizes.
        ceo = await self.scheduler.request_employee("ceo", self.project_id, "kickoff")
        kickoff = await self._call(
            ceo, None, company_prompts.ceo_kickoff_prompt(self.brief),
            fallback={
                "team_shape": {"frontend_dev": True, "backend_dev": False, "qa": True, "ui_ux_designer": False},
                "reason": "defaulted to frontend+QA only after an unparseable CEO response",
            },
            to_display="the team",
        )
        self.scheduler.release_employee(ceo)

        self.team_shape = kickoff["team_shape"]
        await self.ledger.set_team_shape(kickoff["team_shape"])
        await self.ledger.record_decision(
            "CEO (kickoff)", f"Team shape: {kickoff['team_shape']} — {kickoff['reason']}",
        )
        # No separate "decision" chat message here — the compressed
        # agent_finished message from this same _call already covers it
        # conversationally; emitting both read as duplicates in the feed.
        # decisions.md still keeps the full uncompressed text either way.
        await emit(self.project_id, "team_shape", payload=kickoff["team_shape"])
        await self.ledger.set_status("planning")

        # 2. Architect blueprint — a distinct role/call from the CEO now,
        # per user feedback that the two shouldn't be merged.
        architect = await self.scheduler.request_employee("architect", self.project_id, "blueprint")
        blueprint = await self._call(
            architect, None, company_prompts.architect_blueprint_prompt(self.brief, kickoff["team_shape"]),
            fallback={"architecture_note": "No blueprint available — proceeding with Delivery Manager's judgment.", "key_decisions": []},
            to_display=display_name("delivery_manager"),
        )
        self.scheduler.release_employee(architect)

        await self.ledger.record_decision("Architect (blueprint)", blueprint["architecture_note"])
        # Same reasoning as the kickoff above — agent_finished already
        # carries this conversationally, no separate decision message needed.

        # 3. Delivery Manager decomposition — retry if it comes back with a
        # well-formed but EMPTY task list. This is a real failure mode
        # caught live: not a parse error (the per-call retry in `_call`
        # only catches those), just an unhelpful-but-valid response. Left
        # unhandled, the project would silently sail through to "done"
        # having built nothing, while the CEO's final summary still reads
        # as if it succeeded — a worse outcome than a visible failure.
        decomposition = {"tasks": []}
        for _decompose_attempt in range(3):
            dm = await self.scheduler.request_employee("delivery_manager", self.project_id, "decompose")
            decomposition = await self._call(
                dm, None, company_prompts.delivery_manager_decompose_prompt(self.brief, kickoff["team_shape"], blueprint["architecture_note"]),
                fallback={"tasks": []},
                to_display="the team",
            )
            self.scheduler.release_employee(dm)
            if decomposition.get("tasks"):
                break

        if not decomposition.get("tasks"):
            no_tasks_text = "Couldn't produce a task breakdown after 3 attempts — this project will complete with zero deliverables. Flagging for review."
            await self.ledger.record_decision("System (degenerate decomposition)", no_tasks_text)
            await emit(
                self.project_id, "decision", agent="delivery_manager",
                payload={"text": no_tasks_text, "from_display": display_name("delivery_manager"), "to_display": display_name("ceo")},
            )
            await self.ledger.record_chat("decision", display_name("delivery_manager"), display_name("ceo"), no_tasks_text)

        tasks = [
            Task(id=t["id"], title=t["title"], owner=t["owner"], depends_on=t.get("depends_on", []))
            for t in decomposition["tasks"]
        ]
        await self.ledger.add_tasks(tasks)
        self._task_done_events = {t.id: asyncio.Event() for t in tasks}
        await self.ledger.set_status("executing")
        for t in tasks:
            await emit(self.project_id, "task_status", task_id=t.id, payload={"status": "pending", "owner": t.owner, "title": t.title, "depends_on": t.depends_on})

        # 4. Execute all tasks — dependency-ordered, scheduled against the
        # SHARED company pool (this is what lets a 2nd project's tasks
        # interleave with this one on the same Frontend Dev instances).
        await asyncio.gather(*(self._execute_task(t) for t in tasks), return_exceptions=True)

        # 5. CEO final approval
        await self._finalize()

    async def _finalize(self):
        ceo2 = await self.scheduler.request_employee("ceo", self.project_id, "final-approval")
        summary_lines = "\n".join(f"- {t.title} ({t.owner}): {t.status}" for t in self.ledger.tasks.values())
        final = await self._call(
            ceo2, None, role_prompts.ceo_final_summary_prompt(self.brief, summary_lines, self.total_cost),
            fallback={"approved": True, "summary": "Final CEO summary was unparseable; see decisions.md and tasks.json for raw results."},
            to_display="the client",
        )
        self.scheduler.release_employee(ceo2)

        await self.ledger.record_decision("CEO (final approval)", final["summary"])
        await self.ledger.set_status("done")
        await emit(
            self.project_id, "run_complete",
            payload={
                "approved": final["approved"], "summary": final["summary"], "total_cost_usd": self.total_cost,
                "from_display": display_name("ceo"), "to_display": "the client",
            },
        )

    async def _execute_task(self, task: Task):
        try:
            await self._execute_task_inner(task)
        except Exception as e:
            # Without this, an exception anywhere in the attempt loop below
            # (a bad role assignment, a KeyError, anything unanticipated)
            # kills this task's coroutine silently — return_exceptions=True
            # on the outer gather stops it from taking down the whole
            # project, but the task itself would be left frozen at
            # "in_progress" forever with no history, and any dependent task
            # would hang on _task_done_events indefinitely. That's worse
            # than a visible failure. Always land the task in a terminal
            # state and always signal the done-event.
            await self.ledger.update_task(task.id, status="dropped")
            await self.ledger.record_decision(
                "CEO (scope decision)", f"Task '{task.title}' hit an unrecoverable internal error and was dropped from scope: {e}",
            )
            drop_error_text = f"Dropping '{task.title}' from scope after an internal error: {e}"
            await emit(
                self.project_id, "decision", agent="ceo", task_id=task.id, payload={
                    "text": drop_error_text, "from_display": display_name("ceo"), "to_display": "the team",
                },
            )
            await self.ledger.record_chat("decision", display_name("ceo"), "the team", drop_error_text, task.id)
            await emit(self.project_id, "task_status", task_id=task.id, payload={"status": "dropped", "error": str(e)})
            self._task_done_events[task.id].set()

    async def _execute_task_inner(self, task: Task):
        for dep_id in task.depends_on:
            await self._task_done_events[dep_id].wait()

        feedback = None
        for attempt in range(1, MAX_QA_ATTEMPTS + 1):
            instance = await self.scheduler.request_employee(task.owner, self.project_id, task.id)
            await self.ledger.update_task(
                task.id, status="in_progress", attempt=attempt, owner=task.owner,
                model=instance.model, instance_id=instance.instance_id,
            )
            await emit(
                self.project_id, "task_status", task_id=task.id,
                payload={"status": "in_progress", "attempt": attempt, "owner": task.owner, "instance_id": instance.instance_id},
            )
            self._live_steps[task.id] = []  # fresh attempt, fresh step trace

            dev_to = display_name("qa") if self.team_shape.get("qa", True) else display_name("delivery_manager")
            dev_result = await self._call(
                instance, task.id, role_prompts.dev_task_prompt(task.owner, self.brief, task.title, feedback),
                fallback={"summary": "", "files_written": []}, to_display=dev_to, step_kind="dev",
            )
            self.scheduler.release_employee(instance)
            files = dev_result.get("files_written", [])

            qa_instance_id = None
            if self.team_shape.get("qa", True):
                qa_instance = await self.scheduler.request_employee("qa", self.project_id, task.id)
                qa_instance_id = qa_instance.instance_id
                qa_result = await self._call(
                    qa_instance, task.id, role_prompts.qa_review_prompt(self.brief, task.title, files),
                    fallback={"pass": False, "reason": "QA call failed after retries — treating as a retryable rejection, not a dead end"},
                    to_display=display_name(task.owner, instance.instance_id), step_kind="qa",
                    allowed_tools=QA_ALLOWED_TOOLS,
                )
                self.scheduler.release_employee(qa_instance)
            else:
                # CEO decided this project doesn't warrant dedicated QA
                # (e.g. a trivial static page) — honor that instead of
                # silently running QA anyway, which would both contradict
                # the CEO's own stated reasoning and hire a QA instance
                # that was explicitly judged unnecessary.
                qa_result = {"pass": True, "reason": "No QA reviewer on this project (CEO decision) — dev's own verification stands."}

            self.scheduler.company.record_outcome(instance.instance_id, task.owner, attempt, qa_result["pass"])
            await self.ledger.record_finding(task.id, attempt, "pass" if qa_result["pass"] else "fail", qa_result["reason"])
            qa_from = display_name("qa", qa_instance_id) if qa_instance_id else "System (no QA on this project)"
            qa_to = display_name(task.owner, instance.instance_id)
            await emit(
                self.project_id, "qa_verdict", task_id=task.id,
                payload={**qa_result, "from_display": qa_from, "to_display": qa_to},
            )
            qa_verdict_text = f"{'✓ Approved' if qa_result['pass'] else '✗ Changes requested'} — {qa_result['reason']}"
            await self.ledger.record_chat("qa-pass" if qa_result["pass"] else "qa-reject", qa_from, qa_to, qa_verdict_text, task.id)
            attempt_steps = self._live_steps.get(task.id, [])
            await self.ledger.append_attempt(task.id, {
                "attempt": attempt,
                "instance_id": instance.instance_id,
                "model": instance.model,
                "dev_summary": dev_result.get("summary", ""),
                "files_written": files,
                "qa_instance_id": qa_instance_id,
                "qa_pass": qa_result["pass"],
                "qa_reason": qa_result["reason"],
                "dev_steps": [s for s in attempt_steps if s["kind"] == "dev"],
                "qa_steps": [s for s in attempt_steps if s["kind"] == "qa"],
            })

            if qa_result["pass"]:
                await self.ledger.update_task(task.id, status="done", output_ref=",".join(files))
                await emit(self.project_id, "task_status", task_id=task.id, payload={"status": "done"})
                self._task_done_events[task.id].set()
                return

            feedback = qa_result["reason"]
            if attempt == REASSIGN_AFTER_ATTEMPT:
                await self.ledger.update_task(task.id, status="reassigned")
                reassign_reason = f"2nd rejection — reassigning to a fresh {display_name(task.owner)} instance"
                reassign_to = f"a fresh {display_name(task.owner)}"
                await emit(
                    self.project_id, "reassignment", task_id=task.id,
                    payload={
                        "reason": reassign_reason, "role": task.owner,
                        "from_display": display_name("delivery_manager"), "to_display": reassign_to,
                    },
                )
                await self.ledger.record_chat("reassignment", display_name("delivery_manager"), reassign_to, reassign_reason, task.id)

        # Exhausted attempts by (potentially) different pool instances —
        # this is a considered CEO scope decision, not a failure state.
        await self.ledger.update_task(task.id, status="dropped")
        drop_text = (
            f"Task '{task.title}' didn't clear QA after {MAX_QA_ATTEMPTS} attempts across different instances. "
            f"Dropping from this project's scope rather than blocking delivery."
        )
        await self.ledger.record_decision("CEO (scope decision)", drop_text)
        await emit(
            self.project_id, "decision", agent="ceo", task_id=task.id,
            payload={"text": drop_text, "from_display": display_name("ceo"), "to_display": "the team"},
        )
        await self.ledger.record_chat("decision", display_name("ceo"), "the team", drop_text, task.id)
        await emit(self.project_id, "task_status", task_id=task.id, payload={"status": "dropped"})
        self._task_done_events[task.id].set()
