"""Prompt templates per role. Every agent call is stateless — all context
comes from what we embed here, sourced from the ledger, never from chat
history."""
import json
from typing import Optional


def ceo_kickoff_prompt(brief: str) -> str:
    return f"""You are the CEO/Architect of an autonomous AI software company.
A client has submitted this project request:

\"\"\"{brief}\"\"\"

Decide the minimal team needed to deliver it. Available roles: frontend_dev,
backend_dev, qa. security_reviewer is optional — only include it if the
project has a real external-input or auth surface.

Respond with ONLY a JSON object, no prose, no markdown fences:
{{
  "team_shape": {{"frontend_dev": true/false, "backend_dev": true/false, "security_reviewer": true/false}},
  "reason": "one sentence justifying the shape",
  "architecture_note": "2-3 sentences on the technical approach for this build"
}}"""


def delivery_manager_decompose_prompt(brief: str, team_shape: dict) -> str:
    active_roles = [r for r, on in team_shape.items() if on and r != "reason"]
    return f"""You are the Delivery Manager of an AI software company.
Client brief: \"\"\"{brief}\"\"\"
Active team: {', '.join(active_roles)}

Decompose this into a small task list (3-6 tasks max), each assigned to one
of the active roles. Keep tasks concrete and independently completable
(e.g. "build landing page hero + nav", "build CRUD API for items").

Respond with ONLY a JSON object, no prose:
{{"tasks": [{{"id": "t1", "title": "...", "owner": "frontend_dev"}}, ...]}}"""


def dev_task_prompt(role: str, brief: str, task_title: str, feedback: Optional[str]) -> str:
    feedback_block = f"\n\nA previous attempt was rejected by QA for this reason:\n{feedback}\nFix this specifically." if feedback else ""
    role_scope = {
        "frontend_dev": "Write the frontend (HTML/CSS/JS or React) into ./artifact/frontend/.",
        "backend_dev": "Write the backend (a small FastAPI or Flask app) into ./artifact/backend/.",
        "ui_ux_designer": (
            "Write a short design spec into ./artifact/design/design-spec.md: color palette, "
            "typography, layout notes, and a component list. This feeds frontend developers who "
            "build from it — be concrete (hex codes, spacing, exact section order), not abstract."
        ),
    }.get(
        role,
        # Defense in depth: a task should never be owned by a non-building
        # role (QA reviews, it doesn't own tasks), but a model can violate
        # instructions despite the prompt saying so — degrade gracefully
        # into a generic scope rather than KeyError-crashing the task.
        "Write whatever this task requires into ./artifact/.",
    )
    return f"""You are the {role.replace('_', ' ').title()} at an AI software company.
Client brief: \"\"\"{brief}\"\"\"
Your assigned task: {task_title}
{role_scope}
Keep it small, working, and self-contained. Do not ask questions — make
reasonable assumptions and build.{feedback_block}

When done, respond with ONLY a JSON object, no prose:
{{"summary": "one sentence describing what you built", "files_written": ["path1", "path2"]}}"""


def qa_review_prompt(brief: str, task_title: str, files_written: list[str]) -> str:
    return f"""You are the QA Reviewer at an AI software company.
Client brief: \"\"\"{brief}\"\"\"
Task under review: {task_title}
Files written: {json.dumps(files_written)}

You have Read and a scoped Bash (node, python3, npm only — no Write/Edit,
you review, you don't fix). Don't just read the files and eyeball them —
actually RUN a real check for each file type and base your verdict on the
real output, not a guess:
  - .js file: run `node --check <file>` (syntax-only, doesn't execute the
    program, safe to run).
  - .py file: run `python3 -m py_compile <file>` (syntax-only check).
  - .html file: there's no syntax compiler, so instead run
    `python3 -c "from html.parser import HTMLParser; HTMLParser().feed(open('<file>').read()); print('OK')"`
    to catch malformed markup.
  - Anything else (e.g. a markdown spec, a requirements.txt): no meaningful
    executable check exists — say so explicitly rather than inventing one,
    and just confirm it's non-trivial content.
Quote the actual command output (or exit code) you saw in your reason —
not just your read of the file contents. Reject only for concrete,
fixable issues a real check surfaced.

Respond with ONLY a JSON object, no prose:
{{"pass": true/false, "reason": "one sentence citing what you actually ran and its result"}}"""


def ceo_final_summary_prompt(brief: str, tasks_summary: str, total_cost: float) -> str:
    return f"""You are the CEO of an AI software company, closing out this project.
Client brief: \"\"\"{brief}\"\"\"
Completed work summary:
{tasks_summary}
API-equivalent cost incurred: ${total_cost:.4f}

Respond with ONLY a JSON object, no prose:
{{"approved": true/false, "summary": "2-3 sentence client-facing summary"}}"""


def chief_of_staff_compress_prompt(role: str, raw_text: str) -> str:
    return f"""Compress this agent output into ONE short status-line (<15 words)
for a live dashboard feed. Role: {role}. Raw output: \"\"\"{raw_text[:1000]}\"\"\"
Respond with ONLY the status line text, nothing else."""
