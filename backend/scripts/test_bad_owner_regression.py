"""Regression test for a real bug caught live: the Delivery Manager
assigned a whole task to owner="qa" (QA should only ever review, never own
a build task), which crashed dev_task_prompt with a KeyError and froze the
task at "in_progress" forever with no history — worse than a visible
failure, since dependents would hang on it indefinitely too.

Two layers now guard against this:
  1. dev_task_prompt degrades to a generic scope for an unrecognized role
     instead of raising KeyError.
  2. _execute_task has an outer try/except that lands ANY exception in a
     terminal "dropped" state and always signals the done-event.

This test forces the decompose response to include a qa-owned task (as if
the model violated the updated prompt instructions) and asserts the task
still reaches a terminal state rather than freezing.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.claude_runner import AgentResult
import app.company.project as project_module
from app.company.runtime import CompanyRuntime
from app.orchestrator.events import bus


async def fake_run_agent(prompt, model, cwd, timeout_s=120.0, on_step=None, allowed_tools=None):
    text = "{}"
    if "Decide whether the brief is genuinely ambiguous" in prompt:
        text = '{"questions": []}'
    elif "Decide which roles this project genuinely needs" in prompt:
        text = '{"team_shape": {"frontend_dev": true, "backend_dev": false, "qa": true, "ui_ux_designer": false}, "reason": "test"}'
    elif "Produce the technical blueprint" in prompt:
        text = '{"architecture_note": "n/a", "key_decisions": []}'
    elif "Decompose this into a small task list" in prompt:
        # Deliberately violates the "never owner=qa" instruction, simulating
        # a model that doesn't perfectly follow the prompt.
        text = '{"tasks": [{"id": "t1", "title": "Build the page", "owner": "frontend_dev", "depends_on": []}, {"id": "t2", "title": "Bad task owned by qa", "owner": "qa", "depends_on": ["t1"]}]}'
    elif "Your assigned task:" in prompt:
        text = '{"summary": "built it", "files_written": ["index.html"]}'
    elif "QA Reviewer" in prompt:
        text = '{"pass": true, "reason": "looks fine"}'
    elif "closing out this project" in prompt:
        text = '{"approved": true, "summary": "Delivered."}'
    elif "first-person message" in prompt:
        text = "did the thing"
    else:
        raise AssertionError(f"unrecognized prompt: {prompt[:150]}")
    return AgentResult(text=text, model=model, duration_ms=5, cost_usd=0.0, session_id="test", is_error=False)


async def main():
    project_module.run_agent = fake_run_agent
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 0.05  # auto-approve near-instantly in tests

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "bad-owner-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    project_id = runtime.submit_project("Build a trivial page")

    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            break

    project = runtime.projects[project_id]
    assert project.ledger.status == "done", "project must not hang even with a bad task owner"
    t2 = project.ledger.tasks["t2"]
    assert t2.status in ("done", "dropped"), f"t2 must reach a terminal state, got {t2.status}"
    print(f"PASS: qa-owned task reached terminal state '{t2.status}' instead of freezing at in_progress")


if __name__ == "__main__":
    asyncio.run(main())
