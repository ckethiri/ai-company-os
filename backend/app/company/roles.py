"""Role pool definitions for the shared-company model (Phase 6+).

Distinct from app/config.py's ROLES, which backs the original single-project
engine (kept as a known-working fallback per the phased build plan).

Two-tier employment (Phase 14): `full_time` instances are hired at company
startup and never let go — the baseline headcount every project draws from.
`cap` is the absolute ceiling including contractors: when demand exceeds the
full-time headcount, the scheduler hires CONTRACTOR instances up to `cap`,
and releases them (after a grace period — see scheduler.py) once their
workload dries up. Executive/management roles have `full_time == cap`
(no contractor overflow — you don't bring on a temp CEO); engineering
roles have `cap > full_time` and genuinely scale up and back down with
real demand, which is the literal implementation of "hire more people,
some as contractors, only when the workload actually needs it."
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class RolePoolConfig:
    model: str
    full_time: int
    cap: int
    display_name: str


ROLE_POOLS: dict[str, RolePoolConfig] = {
    "ceo": RolePoolConfig(model="opus", full_time=1, cap=1, display_name="CEO"),
    "architect": RolePoolConfig(model="opus", full_time=1, cap=1, display_name="Principal Architect"),
    "delivery_manager": RolePoolConfig(model="sonnet", full_time=1, cap=1, display_name="Delivery Manager"),
    "chief_of_staff": RolePoolConfig(model="haiku", full_time=1, cap=1, display_name="Chief of Staff"),
    "hr": RolePoolConfig(model="haiku", full_time=1, cap=1, display_name="HR"),
    "account_manager": RolePoolConfig(model="sonnet", full_time=1, cap=1, display_name="Account Manager"),
    "frontend_dev": RolePoolConfig(model="sonnet", full_time=2, cap=4, display_name="Frontend Developer"),
    "backend_dev": RolePoolConfig(model="sonnet", full_time=2, cap=4, display_name="Backend Developer"),
    "qa": RolePoolConfig(model="sonnet", full_time=1, cap=3, display_name="QA / Reviewer"),
    "ui_ux_designer": RolePoolConfig(model="sonnet", full_time=1, cap=2, display_name="UI/UX Designer"),
}
