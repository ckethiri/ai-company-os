"""The shared employee roster — one Company, many projects competing for
the same people. Two-tier employment (Phase 14): `full_time` instances are
hired at startup and never fired; `contractor` instances are hired on
demand beyond the full-time baseline and released once idle with no
queued work (see scheduler.py for the grace-period release logic).
"""
import time
from dataclasses import dataclass, field
from typing import Optional

from app.company.roles import ROLE_POOLS


@dataclass
class EmployeeInstance:
    instance_id: str      # e.g. "frontend_dev#1"
    role: str
    model: str
    employment_type: str = "full_time"  # full_time | contractor
    status: str = "idle"  # idle | busy
    project_id: Optional[str] = None
    task_id: Optional[str] = None
    hired_at: float = field(default_factory=time.time)
    tasks_completed: int = 0
    first_attempt_passes: int = 0
    total_attempts: int = 0

    def to_dict(self) -> dict:
        return {
            "instance_id": self.instance_id,
            "role": self.role,
            "model": self.model,
            "employment_type": self.employment_type,
            "status": self.status,
            "project_id": self.project_id,
            "task_id": self.task_id,
            "tasks_completed": self.tasks_completed,
            "first_attempt_passes": self.first_attempt_passes,
            "total_attempts": self.total_attempts,
        }


class HiringLimitReached(Exception):
    pass


class Company:
    """Not thread-safe by design — this runs inside a single asyncio event
    loop (one process, no worker threads), so plain dict/list mutation is
    safe without extra locking."""

    def __init__(self):
        self._instances: dict[str, list[EmployeeInstance]] = {role: [] for role in ROLE_POOLS}
        self._counters: dict[str, int] = {role: 0 for role in ROLE_POOLS}
        for role, cfg in ROLE_POOLS.items():
            for _ in range(cfg.full_time):
                self.hire(role, employment_type="full_time")

    def hire(self, role: str, employment_type: str = "contractor") -> EmployeeInstance:
        cfg = ROLE_POOLS[role]
        existing = self._instances[role]
        if len(existing) >= cfg.cap:
            raise HiringLimitReached(f"{role} is already at its cap of {cfg.cap}")
        self._counters[role] += 1
        instance = EmployeeInstance(
            instance_id=f"{role}#{self._counters[role]}",
            role=role,
            model=cfg.model,
            employment_type=employment_type,
        )
        existing.append(instance)
        return instance

    def fire(self, instance_id: str, role: str) -> None:
        """Releases a contractor from the roster entirely — only ever
        called on idle contractors past their grace period (scheduler.py),
        never on full-time staff."""
        self._instances[role] = [i for i in self._instances[role] if i.instance_id != instance_id]

    def can_hire(self, role: str) -> bool:
        return len(self._instances[role]) < ROLE_POOLS[role].cap

    def all_instances(self, role: str) -> list[EmployeeInstance]:
        return list(self._instances[role])

    def idle_instances(self, role: str) -> list[EmployeeInstance]:
        return [i for i in self._instances[role] if i.status == "idle"]

    def claim(self, role: str, project_id: str, task_id: str) -> Optional[EmployeeInstance]:
        idle = self.idle_instances(role)
        if not idle:
            return None
        instance = idle[0]
        instance.status = "busy"
        instance.project_id = project_id
        instance.task_id = task_id
        return instance

    def release(self, instance_id: str, role: str):
        for instance in self._instances[role]:
            if instance.instance_id == instance_id:
                instance.status = "idle"
                instance.project_id = None
                instance.task_id = None
                return
        raise KeyError(f"no instance {instance_id} in role {role}")

    def record_outcome(self, instance_id: str, role: str, attempt: int, qa_pass: bool) -> None:
        """Aggregates a task outcome onto the instance that built it — the
        basis for P2's performance-informed staffing (see
        scheduler.py `_maybe_release_contractor`, which promotes strong
        performers to full-time instead of releasing them)."""
        for instance in self._instances[role]:
            if instance.instance_id == instance_id:
                instance.total_attempts += 1
                if qa_pass:
                    instance.tasks_completed += 1
                    if attempt == 1:
                        instance.first_attempt_passes += 1
                return

    def is_strong_performer(self, instance: EmployeeInstance) -> bool:
        """At least 2 completed tasks, at least 2 of which passed QA on the
        first attempt — a deliberately simple bar so a contractor earns
        full-time status on a real track record, not a single lucky run."""
        return instance.tasks_completed >= 2 and instance.first_attempt_passes >= 2

    def promote_to_full_time(self, instance_id: str, role: str) -> None:
        for instance in self._instances[role]:
            if instance.instance_id == instance_id:
                instance.employment_type = "full_time"
                return

    def active_count(self, role: str) -> int:
        return len(self._instances[role])

    def busy_count(self, role: str) -> int:
        return sum(1 for i in self._instances[role] if i.status == "busy")

    def snapshot(self) -> dict:
        return {role: [i.to_dict() for i in instances] for role, instances in self._instances.items()}


company = Company()
