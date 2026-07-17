"""Company-level coordinator: one roster, one scheduler, many projects.
Owns the on-hire narration (HR announces new hires) since that's a
cross-cutting concern the scheduler itself shouldn't need to know about.
"""
import asyncio
import os
import shutil
import uuid

from app.company.project import Project, display_name
from app.company.roles import ROLE_POOLS
from app.company.roster import Company
from app.company.scheduler import Scheduler
from app.company import prompts as company_prompts
from app.orchestrator.claude_runner import run_agent, ClaudeCallError
from app.orchestrator.events import emit


class CompanyRuntime:
    def __init__(self, projects_root: str):
        self.projects_root = projects_root
        os.makedirs(projects_root, exist_ok=True)
        self.company = Company()
        self.scheduler = Scheduler(
            self.company, on_hire=self._on_hire, on_release=self._on_release, on_promote=self._on_promote,
        )
        self.projects: dict[str, Project] = {}
        self._reload_projects_from_disk()

    def _reload_projects_from_disk(self):
        """Per 'don't delete projects which are built' — every project
        directory with a tasks.json is a real, permanent record. Reloads
        each as a read-only Project (Ledger's own __init__ pulls in the
        saved brief/status/team_shape/tasks/cost/chat); none of these are
        ever handed to .run() — a dead process's in-flight LLM calls can't
        be resumed, only their results-so-far can be displayed."""
        if not os.path.isdir(self.projects_root):
            return
        for entry in sorted(os.listdir(self.projects_root)):
            project_dir = os.path.join(self.projects_root, entry)
            if not os.path.isfile(os.path.join(project_dir, "tasks.json")):
                continue
            project = Project(brief="", project_id=entry, projects_root=self.projects_root, scheduler=self.scheduler)
            if project.ledger.status not in ("done", "failed"):
                # The server restarted mid-run — nothing is actually still
                # working on this project, so don't leave it showing a
                # live-looking status that will never change again. This is
                # an in-memory-only marker (deliberately not flushed to
                # disk) so tasks.json still holds the real phase
                # (kickoff/planning/executing) resume_project needs to
                # pick this back up correctly.
                project.ledger.status = "interrupted"
            self.projects[entry] = project

    def _on_hire(self, role: str, instance, project_id: str):
        # Fire-and-forget — HR's narration must never block the actual
        # hire/claim path just to produce a nice sentence for the feed.
        asyncio.create_task(self._narrate_hire(role, instance, project_id))

    def _on_release(self, role: str, instance):
        asyncio.create_task(self._narrate_release(role, instance))

    def _on_promote(self, role: str, instance):
        asyncio.create_task(self._narrate_promotion(role, instance))

    async def _narrate_hire(self, role: str, instance, project_id: str):
        reason = f"workload on project {project_id[:8]} required another {role.replace('_', ' ')}"
        friendly_name = display_name(role, instance.instance_id)
        try:
            result = await run_agent(
                company_prompts.hr_onboarding_prompt(role, friendly_name, reason),
                model=ROLE_POOLS["hr"].model, cwd=self.projects_root, timeout_s=30,
            )
            line = result.text.strip()
        except ClaudeCallError:
            line = f"Onboarded {friendly_name} — {reason}."
        payload = {
            "role": role, "instance_id": instance.instance_id, "line": line,
            "from_display": display_name("hr"), "to_display": display_name(role, instance.instance_id),
        }
        await emit(project_id, "hire", agent="hr", payload=payload)
        # also broadcast company-wide so a roster-level view isn't tied to
        # whichever project happened to trigger the hire
        await emit("company", "hire", agent="hr", payload={**payload, "project_id": project_id})
        project = self.projects.get(project_id)
        if project:
            await project.ledger.record_chat("hire", display_name("hr"), display_name(role, instance.instance_id), line)

    async def _narrate_release(self, role: str, instance):
        # Contractors are already idle and unassigned by the time they're
        # let go, so there's no single project to attribute this to —
        # company-wide broadcast only, unlike hire (which is also logged
        # into the triggering project's own chat).
        friendly_name = display_name(role, instance.instance_id)
        try:
            result = await run_agent(
                company_prompts.hr_offboarding_prompt(role, friendly_name),
                model=ROLE_POOLS["hr"].model, cwd=self.projects_root, timeout_s=30,
            )
            line = result.text.strip()
        except ClaudeCallError:
            line = f"{friendly_name}'s contract wrapped up — thanks for the work."
        payload = {
            "role": role, "instance_id": instance.instance_id, "line": line,
            "from_display": display_name("hr"), "to_display": friendly_name,
        }
        await emit("company", "release", agent="hr", payload=payload)

    async def _narrate_promotion(self, role: str, instance):
        # Same company-wide-only scope as release — a promotion decision
        # is made at grace-period end, not tied to one specific project.
        friendly_name = display_name(role, instance.instance_id)
        try:
            result = await run_agent(
                company_prompts.hr_promotion_prompt(
                    role, friendly_name, instance.tasks_completed, instance.first_attempt_passes,
                ),
                model=ROLE_POOLS["hr"].model, cwd=self.projects_root, timeout_s=30,
            )
            line = result.text.strip()
        except ClaudeCallError:
            line = f"{friendly_name} just went full-time — great track record, well earned."
        payload = {
            "role": role, "instance_id": instance.instance_id, "line": line,
            "from_display": display_name("hr"), "to_display": friendly_name,
        }
        await emit("company", "promotion", agent="hr", payload=payload)

    def submit_project(self, brief: str, requirements: dict = None, simulate_client: bool = False) -> str:
        project_id = str(uuid.uuid4())
        project = Project(brief, project_id, self.projects_root, self.scheduler, requirements, simulate_client)
        self.projects[project_id] = project
        asyncio.create_task(self._run_and_report_failure(project))
        return project_id

    def resume_project(self, project_id: str) -> bool:
        """Re-drives a project left at 'interrupted' by a server restart.
        Returns False if there's no such project or it isn't actually
        interrupted (e.g. already done, or already running)."""
        project = self.projects.get(project_id)
        if project is None or project.ledger.status != "interrupted":
            return False
        asyncio.create_task(self._run_and_report_failure(project, resume=True))
        return True

    def delete_project(self, project_id: str) -> bool:
        """Permanently removes a project's ledger directory. Explicit,
        user-initiated deletion via the dashboard's own delete button is a
        different thing from silently losing built history — only refuses
        while a project is still actively being worked on, since deleting
        out from under a live run would orphan its in-flight task
        coroutines and any employee currently claimed against it."""
        project = self.projects.get(project_id)
        if project is None:
            return False
        if project.ledger.status not in ("done", "failed", "interrupted"):
            return False
        del self.projects[project_id]
        shutil.rmtree(project.project_dir, ignore_errors=True)
        return True

    async def _run_and_report_failure(self, project: Project, resume: bool = False):
        try:
            await (project.resume() if resume else project.run())
        except Exception as e:
            # project.run()/.resume() already has its own backstop; this is
            # a second layer in case even that raises, so nothing here is
            # ever silent.
            await emit(project.project_id, "run_failed", payload={"error": str(e)})
            await project.ledger.record_chat("reassignment", "System", "the team", f"Run failed: {e}")

    def request_change(self, project_id: str, request_text: str) -> bool:
        """P3 — kicks off a change request against an already-delivered
        (or interrupted) project. Returns False if there's no such project
        or it's still actively mid-build (see Project.request_change for
        why that's out of scope)."""
        project = self.projects.get(project_id)
        if project is None or project.ledger.status not in ("done", "interrupted"):
            return False
        asyncio.create_task(self._run_change_and_report_failure(project, request_text))
        return True

    async def _run_change_and_report_failure(self, project: Project, request_text: str):
        try:
            await project.request_change(request_text)
        except Exception as e:
            await emit(project.project_id, "run_failed", payload={"error": str(e)})
            await project.ledger.record_chat("reassignment", "System", "the team", f"Change request failed: {e}")

    def roster_snapshot(self) -> dict:
        return self.company.snapshot()
