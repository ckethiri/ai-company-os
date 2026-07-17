"""Model routing and role configuration — the org chart as data."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RoleConfig:
    model: str          # alias accepted by `claude --model`
    display_name: str


ROLES: dict[str, RoleConfig] = {
    "ceo": RoleConfig(model="opus", display_name="CEO / Architect"),
    "delivery_manager": RoleConfig(model="sonnet", display_name="Delivery Manager"),
    "frontend_dev": RoleConfig(model="sonnet", display_name="Frontend Developer"),
    "backend_dev": RoleConfig(model="sonnet", display_name="Backend Developer"),
    "qa": RoleConfig(model="sonnet", display_name="QA / Reviewer"),
    "chief_of_staff": RoleConfig(model="haiku", display_name="Chief of Staff"),
}

MAX_QA_ATTEMPTS_BEFORE_CEO_ESCALATION = 3
REASSIGN_AFTER_ATTEMPT = 2  # 2nd rejection triggers fresh-instance reassignment
