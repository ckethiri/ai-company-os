"""Verifies P2 (proposal sign-off): every project with a real task list
pauses at 'awaiting_approval' before any building starts, showing the
proposed plan. Covers approve, one bounded revision (which replaces the
task list entirely, not a diff), and the timeout auto-approve safety net
for a client who never responds. Pure asyncio, no claude -p calls.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.claude_runner import AgentResult
import app.company.project as project_module
from app.company.runtime import CompanyRuntime
from app.orchestrator.events import bus

REVISE_ONCE = {"armed": False}


async def fake_run_agent(prompt, model, cwd, timeout_s=120.0, on_step=None, allowed_tools=None):
    if "Decide whether the brief is genuinely ambiguous" in prompt:
        text = '{"questions": []}'
    elif "Decide which roles this project genuinely needs" in prompt:
        text = '{"team_shape": {"frontend_dev": true, "backend_dev": false, "qa": true, "ui_ux_designer": false}, "reason": "simple static page"}'
    elif "Produce the technical blueprint" in prompt:
        text = '{"architecture_note": "Single static HTML file.", "key_decisions": []}'
    elif "revised full task list" in prompt or REVISE_ONCE["armed"] and "Decompose this into a small task list" in prompt:
        text = '{"tasks": [{"id": "t1", "title": "Build the page", "owner": "frontend_dev", "depends_on": []}, {"id": "t2", "title": "Add a pricing section", "owner": "frontend_dev", "depends_on": ["t1"]}]}'
    elif "Decompose this into a small task list" in prompt:
        text = '{"tasks": [{"id": "t1", "title": "Build the page", "owner": "frontend_dev", "depends_on": []}]}'
    elif "Your assigned task:" in prompt:
        text = '{"summary": "built it", "files_written": ["index.html"]}'
    elif "closing out this project" in prompt:
        text = '{"approved": true, "summary": "Delivered."}'
    elif "first-person message" in prompt:
        text = "did the thing"
    elif "QA Reviewer" in prompt:
        text = '{"pass": true, "reason": "Ran python3 HTMLParser check, OK."}'
    else:
        raise AssertionError(f"unrecognized prompt: {prompt[:100]}")
    return AgentResult(text=text, model=model, duration_ms=5, cost_usd=0.0, session_id="test", is_error=False)


async def wait_for_status(project, status, timeout=10):
    for _ in range(int(timeout * 20)):
        if project.ledger.status == status:
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"project never reached status={status!r}, stuck at {project.ledger.status!r}")


async def run_to_completion(project_id):
    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            return


async def main():
    project_module.run_agent = fake_run_agent

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "proposal-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    # 1. Approve path — every project with tasks pauses for approval.
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 300
    project_id = runtime.submit_project("Build a tiny landing page")
    project = runtime.projects[project_id]
    await wait_for_status(project, "awaiting_approval")
    assert len(project.ledger.tasks) == 1
    await project.provide_proposal_decision("approve")
    await run_to_completion(project_id)
    assert project.ledger.status == "done"
    assert project.ledger.tasks["t1"].status == "done"
    print("PASS: project pauses at awaiting_approval, approving proceeds to build normally")

    # 2. Revise path — one bounded revision replaces the task list wholesale.
    project_id2 = runtime.submit_project("Build a tiny landing page")
    project2 = runtime.projects[project_id2]
    await wait_for_status(project2, "awaiting_approval")
    REVISE_ONCE["armed"] = True
    await project2.provide_proposal_decision("revise", "also add a pricing section")
    await run_to_completion(project_id2)
    assert project2.ledger.status == "done"
    assert set(project2.ledger.tasks.keys()) == {"t1", "t2"}, "revision should have replaced the task list with the new one"
    assert project2.ledger.tasks["t2"].title == "Add a pricing section"
    assert project2.ledger.tasks["t2"].status == "done"
    print("PASS: one bounded revision replaces the proposed task list and the revised plan builds successfully")

    # 3. Timeout safety net — a client who never responds doesn't hang the project forever.
    REVISE_ONCE["armed"] = False
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 0.05
    project_id3 = runtime.submit_project("Build a tiny landing page")
    await run_to_completion(project_id3)
    project3 = runtime.projects[project_id3]
    assert project3.ledger.status == "done"
    print("PASS: an unanswered proposal auto-approves after the timeout instead of hanging forever")

    print("=== ALL PROPOSAL APPROVAL TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
