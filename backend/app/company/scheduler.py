"""The global scheduler: matches idle employees to pending tasks across
ALL active projects, not just one. Event-driven (no polling loop) —
a request either claims an idle instance immediately, triggers a hire,
or queues behind other pending work for that role until one frees up.

Bounded hiring rule (deterministic, demoable): when a role has no idle
instance available for a new request, hire one more IF the resulting
queue depth (pending + this request) would exceed the role's current
active instance count AND the role's cap hasn't been reached. This means
a role only grows when demand genuinely outstrips its current headcount.
Every hire triggered here is a CONTRACTOR (full-time headcount is fixed at
company startup — see roster.py) — a temporary hire brought on because the
existing full-time staff can't cover current demand.

Contractor release (Phase 14): when a contractor goes idle with nothing
queued for their role, they're not fired immediately — real staffing
doesn't work that way, and it'd cause hire/fire churn on every small gap
in demand. Instead they wait out a grace period; if the role is still
quiet when it elapses, they're let go for real (removed from the roster,
not just marked idle).
"""
import asyncio
from dataclasses import dataclass
from typing import Callable, Optional

from app.company.roster import Company, EmployeeInstance

CONTRACTOR_GRACE_SECONDS = 45


@dataclass
class PendingRequest:
    project_id: str
    task_id: str
    future: "asyncio.Future[EmployeeInstance]"


class Scheduler:
    def __init__(
        self,
        company: Company,
        on_hire: Optional[Callable[[str, EmployeeInstance, str], None]] = None,
        on_release: Optional[Callable[[str, EmployeeInstance], None]] = None,
        on_promote: Optional[Callable[[str, EmployeeInstance], None]] = None,
    ):
        self.company = company
        self._queues: dict[str, list[PendingRequest]] = {role: [] for role in company._instances}
        # on_hire(role, instance, triggering_project_id) / on_release(role, instance)
        # fired synchronously so the caller can emit dashboard events; kept
        # as plain callbacks rather than importing the event bus here to
        # keep this module testable in isolation (see scripts/test_scheduler.py).
        self.on_hire = on_hire
        self.on_release = on_release
        # on_promote(role, instance): fired when a contractor's track record
        # (see roster.py Company.is_strong_performer) earns them full-time
        # status instead of being released at the end of their grace period.
        self.on_promote = on_promote

    def queue_depth(self, role: str) -> int:
        return len(self._queues[role])

    async def request_employee(self, role: str, project_id: str, task_id: str) -> EmployeeInstance:
        claimed = self.company.claim(role, project_id, task_id)
        if claimed:
            return claimed

        # Total demand = everyone currently busy + everyone already queued +
        # this new request. If that exceeds current headcount, headcount is
        # the bottleneck and hiring (if cap allows) is warranted — comparing
        # against queue depth alone (the original bug) ignored busy
        # instances, so a 2nd simultaneous request for an all-busy role of
        # size 1 never cleared the hire threshold and queued forever.
        total_demand = self.company.busy_count(role) + self.queue_depth(role) + 1
        if total_demand > self.company.active_count(role) and self.company.can_hire(role):
            instance = self.company.hire(role, employment_type="contractor")
            if self.on_hire:
                self.on_hire(role, instance, project_id)
            claimed = self.company.claim(role, project_id, task_id)
            assert claimed is not None, "just-hired instance must be idle and claimable"
            return claimed

        loop = asyncio.get_event_loop()
        future: "asyncio.Future[EmployeeInstance]" = loop.create_future()
        self._queues[role].append(PendingRequest(project_id=project_id, task_id=task_id, future=future))
        return await future

    def release_employee(self, instance: EmployeeInstance):
        role = instance.role
        self.company.release(instance.instance_id, role)

        queue = self._queues[role]
        if queue:
            next_request = queue.pop(0)
            claimed = self.company.claim(role, next_request.project_id, next_request.task_id)
            assert claimed is not None, "instance was just released, must be claimable"
            if not next_request.future.done():
                next_request.future.set_result(claimed)
            return

        if instance.employment_type == "contractor":
            asyncio.create_task(self._maybe_release_contractor(instance.instance_id, role))

    async def _maybe_release_contractor(self, instance_id: str, role: str):
        await asyncio.sleep(CONTRACTOR_GRACE_SECONDS)
        current = [i for i in self.company.all_instances(role) if i.instance_id == instance_id]
        if not current:
            return  # already gone (e.g. released some other way)
        instance = current[0]
        # Still idle AND still nothing queued for this role — genuinely
        # done, not just between two quick tasks. Re-check both at fire
        # time since either could have changed during the grace period.
        if instance.status == "idle" and self.queue_depth(role) == 0:
            if self.company.is_strong_performer(instance):
                self.company.promote_to_full_time(instance_id, role)
                if self.on_promote:
                    self.on_promote(role, instance)
                return
            self.company.fire(instance_id, role)
            if self.on_release:
                self.on_release(role, instance)
