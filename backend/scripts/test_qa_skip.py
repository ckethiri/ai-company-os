"""Verifies that when the CEO decides a project doesn't need QA, the
system actually honors that — no QA instance is claimed/hired, and the
task completes directly off the dev result. Regression test for a real
bug: the code used to run QA unconditionally regardless of team_shape.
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
        text = '{"team_shape": {"frontend_dev": true, "backend_dev": false, "qa": false, "ui_ux_designer": false}, "reason": "trivial static page, no QA warranted"}'
    elif "Produce the technical blueprint" in prompt:
        text = '{"architecture_note": "Single static HTML file.", "key_decisions": []}'
    elif "Decompose this into a small task list" in prompt:
        text = '{"tasks": [{"id": "t1", "title": "Build the page", "owner": "frontend_dev", "depends_on": []}]}'
    elif "Your assigned task:" in prompt:
        text = '{"summary": "built it", "files_written": ["index.html"]}'
    elif "closing out this project" in prompt:
        text = '{"approved": true, "summary": "Delivered."}'
    elif "first-person message" in prompt:
        text = "did the thing"
    elif "QA Reviewer" in prompt:
        raise AssertionError("QA should never be called when team_shape.qa is false")
    else:
        raise AssertionError(f"unrecognized prompt: {prompt[:100]}")
    return AgentResult(text=text, model=model, duration_ms=5, cost_usd=0.0, session_id="test", is_error=False)


async def main():
    project_module.run_agent = fake_run_agent
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 0.05  # auto-approve near-instantly in tests

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "qa-skip-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    project_id = runtime.submit_project("Build a trivial static page")

    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            break

    project = runtime.projects[project_id]
    assert project.ledger.status == "done"
    assert project.ledger.tasks["t1"].status == "done"
    # QA is full-time staff (pre-instantiated at company startup regardless
    # of any single project's needs) — the real assertion is that it was
    # never CLAIMED for this project, not that it doesn't exist. The
    # fake_run_agent's "QA Reviewer" branch already raises if QA is ever
    # actually called; this double-checks via roster state too.
    qa_instances = runtime.company.all_instances("qa")
    assert all(i.status == "idle" for i in qa_instances), "QA should have stayed idle — never claimed for this project"
    print("PASS: QA was never claimed when team_shape.qa is false, task still completed")


if __name__ == "__main__":
    asyncio.run(main())
