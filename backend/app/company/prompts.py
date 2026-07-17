"""Prompts specific to the shared-company model's expanded roster.
Dev/QA/final-summary/compress prompts are reused from app.agents.prompts —
those are role-agnostic enough to serve both the old single-project engine
and this one. Only the kickoff and decomposition prompts differ, since the
role menu itself is different (adds ui_ux_designer, drops security_reviewer,
and no longer asks the CEO to size headcount — the scheduler auto-scales
instance count from real task-queue demand instead).
"""


def ceo_kickoff_prompt(brief: str) -> str:
    return f"""You are the CEO of an autonomous AI software company.
A client has submitted this project request:

\"\"\"{brief}\"\"\"

Decide which roles this project genuinely needs — this is a business-level
staffing call, not a technical design decision (that's the Architect's job,
handled separately). Available: frontend_dev, backend_dev, qa,
ui_ux_designer. Don't include a role the project doesn't need — e.g. a
static page with no server logic needs no backend_dev; a project with no
meaningful visual design surface needs no ui_ux_designer. You are not
deciding headcount, only which roles are involved — staffing levels are
handled separately based on actual workload.

Respond with ONLY a JSON object, no prose, no markdown fences:
{{
  "team_shape": {{"frontend_dev": true/false, "backend_dev": true/false, "qa": true/false, "ui_ux_designer": true/false}},
  "reason": "one sentence justifying the shape"
}}"""


def architect_blueprint_prompt(brief: str, team_shape: dict) -> str:
    active_roles = [r for r, on in team_shape.items() if on and r != "reason"]
    return f"""You are the Principal Architect of an autonomous AI software company.
The CEO has approved this project and staffed it with: {', '.join(active_roles)}.
Client brief: \"\"\"{brief}\"\"\"

Produce the technical blueprint the Delivery Manager will decompose into
tasks: the overall approach, file/module structure, and any key design
decisions (e.g. "single self-contained HTML file, no build step" or
"FastAPI with in-memory storage, no database").

Respond with ONLY a JSON object, no prose, no markdown fences:
{{
  "architecture_note": "2-4 sentences: technical approach, structure, key decisions",
  "key_decisions": ["short decision 1", "short decision 2"]
}}"""


def delivery_manager_decompose_prompt(brief: str, team_shape: dict, architecture_note: str) -> str:
    buildable_roles = [r for r in ("frontend_dev", "backend_dev", "ui_ux_designer") if team_shape.get(r)]
    ux_note = (
        "\nIf ui_ux_designer is active, its task(s) should come first and other tasks that depend "
        "on the design spec should list it in depends_on."
        if team_shape.get("ui_ux_designer") else ""
    )
    return f"""You are the Delivery Manager of an AI software company.
Client brief: \"\"\"{brief}\"\"\"
Buildable roles for this project: {', '.join(buildable_roles)}
Architect's blueprint: \"\"\"{architecture_note}\"\"\"

Decompose this into a small task list (3-7 tasks max), each assigned to one
of the buildable roles above ONLY. Do NOT create a task owned by "qa" —
every task is automatically reviewed by QA after it's built; QA is never a
task owner itself, only a reviewer. Keep tasks concrete and independently
completable (e.g. "build landing page hero + nav", "build CRUD API for
items"). Use "depends_on" (a list of task ids) only where a task genuinely
can't start until another finishes.{ux_note}

CRITICAL — avoid a fragmented, never-assembled frontend: each task is built
by an independent instance that never sees the others' work, so if you
split the frontend into multiple section tasks (e.g. hero, features,
contact form as separate tasks), each will produce its own disconnected
file with no shared nav, layout, or color scheme, and nothing will ever
combine them into one page. To prevent this, do ONE of:
  (a) prefer a SINGLE frontend task that builds the whole page in one pass
      when the scope is small enough (most landing pages/small sites), or
  (b) if you do split frontend work into multiple section tasks, you MUST
      add one final frontend task — "assemble the final page from the
      built sections into one cohesive file with consistent nav/styling"
      — with "depends_on" listing every section task, so integration
      actually happens as a real, reviewed step instead of never
      happening at all.

Respond with ONLY a JSON object, no prose:
{{"tasks": [{{"id": "t1", "title": "...", "owner": "frontend_dev", "depends_on": []}}, ...]}}"""


def hr_onboarding_prompt(role_hired: str, hire_display_name: str, reason: str) -> str:
    return f"""You are HR at an AI software company. The company just hired
{hire_display_name}, a new {role_hired.replace('_', ' ')}, because: {reason}

Write ONE short, warm onboarding line (<20 words) for the company's internal
feed announcing this — address {hire_display_name} directly, like a welcome
message in team chat. Respond with ONLY that line, no prose, no quotes."""


def hr_offboarding_prompt(role: str, contractor_display_name: str) -> str:
    return f"""You are HR at an AI software company. {contractor_display_name}, a
contract {role.replace('_', ' ')}, is wrapping up — their workload dried up
and the engagement is ending, on good terms (not a performance issue).

Write ONE short, warm sign-off line (<20 words) for the company's internal
feed — address {contractor_display_name} directly, thank them for the work,
like a friendly goodbye in team chat. Respond with ONLY that line, no
prose, no quotes."""


def hr_promotion_prompt(role: str, contractor_display_name: str, tasks_completed: int, first_attempt_passes: int) -> str:
    return f"""You are HR at an AI software company. {contractor_display_name}, a
contract {role.replace('_', ' ')}, has earned a full-time offer: {tasks_completed}
tasks completed, {first_attempt_passes} of them approved by QA on the very
first attempt.

Write ONE short, congratulatory line (<20 words) for the company's internal
feed announcing this promotion — address {contractor_display_name}
directly, like an excited team-chat message. Respond with ONLY that line,
no prose, no quotes."""


def chief_of_staff_message_prompt(from_display: str, to_display: str, raw_text: str) -> str:
    return f"""Rewrite this agent's raw output as ONE short first-person message
(<20 words) from {from_display} to {to_display}, as if posting in the
company's team chat — natural, specific, not generic filler. Mention what
was actually done or decided.

Raw output: \"\"\"{raw_text[:1000]}\"\"\"

Respond with ONLY the message text — no prose, no quotes, no name prefix
like "{from_display}:", just what they'd type in chat."""
