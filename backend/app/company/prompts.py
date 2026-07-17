"""Prompts specific to the shared-company model's expanded roster.
Dev/QA/final-summary/compress prompts are reused from app.agents.prompts —
those are role-agnostic enough to serve both the old single-project engine
and this one. Only the kickoff and decomposition prompts differ, since the
role menu itself is different (adds ui_ux_designer, drops security_reviewer,
and no longer asks the CEO to size headcount — the scheduler auto-scales
instance count from real task-queue demand instead).
"""
from typing import Optional


_REQUIREMENT_LABELS = {
    "target_audience": "Target audience",
    "must_haves": "Must-haves",
    "out_of_scope": "Explicitly out of scope",
    "design_notes": "Design/brand notes",
    "deadline": "Deadline",
    "budget_ceiling": "Budget ceiling",
    "discovery_qa": "Discovery call Q&A",
}


def format_requirements(requirements: Optional[dict]) -> str:
    """Renders the client's structured intake fields (P0) as a prompt
    block — every field is optional, so this renders nothing at all for
    an old-style bare brief, and only the fields actually filled in
    otherwise. Kept as a loose dict rather than named prompt params so
    new intake fields don't require touching every call site."""
    if not requirements:
        return ""
    lines = [f"- {_REQUIREMENT_LABELS.get(k, k)}: {v}" for k, v in requirements.items() if v]
    if not lines:
        return ""
    return "\n\nClient-provided requirements (beyond the brief above):\n" + "\n".join(lines)


def account_manager_discovery_prompt(brief: str, requirements: Optional[dict] = None) -> str:
    return f"""You are the Account Manager at an AI software company — the first
person a new client talks to, before any staffing or building happens.
A client has submitted this project request:

\"\"\"{brief}\"\"\"{format_requirements(requirements)}

Decide whether the brief is genuinely ambiguous enough to need clarifying
questions before the team can staff and build it well — a real discovery
call, not busywork. Most briefs, especially ones with the optional fields
above already filled in, need ZERO questions; only ask when something
would materially change the build (e.g. no indication of scale/complexity,
a term that could mean two very different things, a missing constraint
that changes architecture). Ask AT MOST 4 questions, and only ones a real
client could answer in one line each. If nothing needs asking, return an
empty list — do not invent questions for the sake of it.

Respond with ONLY a JSON object, no prose, no markdown fences:
{{"questions": ["question 1", "question 2"]}}"""


def ceo_kickoff_prompt(brief: str, requirements: Optional[dict] = None) -> str:
    return f"""You are the CEO of an autonomous AI software company.
A client has submitted this project request:

\"\"\"{brief}\"\"\"{format_requirements(requirements)}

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


def architect_blueprint_prompt(brief: str, team_shape: dict, requirements: Optional[dict] = None) -> str:
    active_roles = [r for r, on in team_shape.items() if on and r != "reason"]
    return f"""You are the Principal Architect of an autonomous AI software company.
The CEO has approved this project and staffed it with: {', '.join(active_roles)}.
Client brief: \"\"\"{brief}\"\"\"{format_requirements(requirements)}

Produce the technical blueprint the Delivery Manager will decompose into
tasks: the overall approach, file/module structure, and any key design
decisions (e.g. "single self-contained HTML file, no build step" or
"FastAPI with in-memory storage, no database").

Respond with ONLY a JSON object, no prose, no markdown fences:
{{
  "architecture_note": "2-4 sentences: technical approach, structure, key decisions",
  "key_decisions": ["short decision 1", "short decision 2"]
}}"""


def delivery_manager_decompose_prompt(
    brief: str, team_shape: dict, architecture_note: str, requirements: Optional[dict] = None,
    revision_feedback: Optional[str] = None, previous_tasks: Optional[list] = None,
) -> str:
    buildable_roles = [r for r in ("frontend_dev", "backend_dev", "ui_ux_designer") if team_shape.get(r)]
    ux_note = (
        "\nIf ui_ux_designer is active, its task(s) should come first and other tasks that depend "
        "on the design spec should list it in depends_on."
        if team_shape.get("ui_ux_designer") else ""
    )
    revision_note = ""
    if revision_feedback:
        prior = "\n".join(f"- {t['title']} ({t['owner']})" for t in (previous_tasks or []))
        revision_note = f"""

The client reviewed this proposed plan and asked for a revision before
building starts:
\"\"\"{revision_feedback}\"\"\"
Previously proposed tasks:
{prior}
Produce a REVISED full task list that addresses the feedback — this
replaces the previous plan entirely, it is not a diff."""
    return f"""You are the Delivery Manager of an AI software company.
Client brief: \"\"\"{brief}\"\"\"{format_requirements(requirements)}
Buildable roles for this project: {', '.join(buildable_roles)}
Architect's blueprint: \"\"\"{architecture_note}\"\"\"{revision_note}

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


def client_agent_answer_prompt(brief: str, requirements: Optional[dict], questions: list) -> str:
    q_lines = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))
    return f"""You are role-playing the CLIENT who submitted this project request — not
company staff, not a generic assistant. A real client has a real, if
under-specified, vision for what they want.
Your original brief: \"\"\"{brief}\"\"\"{format_requirements(requirements)}

The company's Account Manager has these clarifying questions before the
team starts building:
{q_lines}

Answer each one in ONE short line, in character as the client — invent
concrete, reasonable specifics consistent with your brief above. Don't
defer back to the company or say "up to you"; a real client has an
opinion.

Respond with ONLY a JSON object, no prose:
{{"answers": ["answer to question 1", "answer to question 2"]}}"""


def client_agent_review_proposal_prompt(brief: str, requirements: Optional[dict], architecture_note: str, task_count: int) -> str:
    return f"""You are role-playing the CLIENT reviewing the company's proposed plan
before any building starts.
Your original brief: \"\"\"{brief}\"\"\"{format_requirements(requirements)}
Proposed plan: {task_count} task(s). Architecture: \"\"\"{architecture_note}\"\"\"

Decide whether to approve this plan as-is, or request ONE revision. Most
of the time a reasonable, well-scoped plan should just be approved — only
request a revision if something in it genuinely conflicts with what you
asked for.

Respond with ONLY a JSON object, no prose:
{{"action": "approve", "feedback": ""}}
or
{{"action": "revise", "feedback": "one sentence describing what must change"}}"""


def client_agent_followup_prompt(brief: str, requirements: Optional[dict], final_summary: str) -> str:
    return f"""You are role-playing the CLIENT reviewing the project the company just
delivered.
Your original brief: \"\"\"{brief}\"\"\"{format_requirements(requirements)}
What the company delivered: \"\"\"{final_summary}\"\"\"

Decide whether you want ONE follow-up change, or whether you're satisfied
with the delivery as-is. Most of the time a well-executed delivery should
just be accepted — only ask for a follow-up if there's a genuine,
reasonable gap between what was delivered and what you originally asked
for. Don't invent busywork just to have something to say.

Respond with ONLY a JSON object, no prose:
{{"wants_change": true/false, "change_request": "one sentence, empty string if wants_change is false"}}"""


def change_request_decompose_prompt(
    brief: str, architecture_note: str, existing_tasks_summary: str, request_text: str,
    requirements: Optional[dict] = None,
) -> str:
    return f"""You are the Delivery Manager of an AI software company. This project
was already delivered to the client:
Client brief: \"\"\"{brief}\"\"\"{format_requirements(requirements)}
Architecture: \"\"\"{architecture_note}\"\"\"
Already-built tasks:
{existing_tasks_summary}

The client has come back with a change request on the delivered project:
\"\"\"{request_text}\"\"\"

Decompose this into a small set of NEW tasks (1-4) that implement the
requested change against the EXISTING build — reference the existing
files/architecture above, modify/extend them, don't start over from
scratch. Assign each task to one of: frontend_dev, backend_dev,
ui_ux_designer. Do NOT create a task owned by "qa" — every task is
automatically reviewed by QA after it's built. Give each task a unique id
that does NOT collide with any of the already-built task ids above (e.g.
prefix with "cr", like "cr1", "cr2"). Use "depends_on" only where a new
task genuinely needs another new task done first.

Respond with ONLY a JSON object, no prose:
{{"tasks": [{{"id": "cr1", "title": "...", "owner": "frontend_dev", "depends_on": []}}]}}"""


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
