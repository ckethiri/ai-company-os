"""Verifies P3 (change requests — modify an already-delivered project):
a done project accepts a change request, the Delivery Manager decomposes
it into new task(s) referencing the existing architecture, those tasks
build/QA normally, the project re-finalizes to 'done', the change is
permanently recorded on the ledger's `change_requests`, and — critically —
the ORIGINAL tasks are untouched (not re-run, not lost). Also verifies a
project that's still actively executing refuses a change request instead
of corrupting its live task list. Pure asyncio, no claude -p calls.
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
    if "Decide whether the brief is genuinely ambiguous" in prompt:
        text = '{"questions": []}'
    elif "Decide which roles this project genuinely needs" in prompt:
        text = '{"team_shape": {"frontend_dev": true, "backend_dev": false, "qa": true, "ui_ux_designer": false}, "reason": "simple static page"}'
    elif "Produce the technical blueprint" in prompt:
        text = '{"architecture_note": "Single static HTML file (index.html), no build step.", "key_decisions": []}'
    elif "already delivered to the client" in prompt:
        assert "Single static HTML file (index.html)" in prompt, "change request prompt must include the real architecture note"
        assert "Build the page" in prompt, "change request prompt must include the already-built task summary"
        text = '{"tasks": [{"id": "t1", "title": "Add a pricing section", "owner": "frontend_dev", "depends_on": []}]}'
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


async def run_to_completion(project_id):
    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            return


async def main():
    project_module.run_agent = fake_run_agent
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 0.05

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "change-request-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    # 1. Build and deliver a project normally.
    project_id = runtime.submit_project("Build a tiny landing page")
    project = runtime.projects[project_id]
    await run_to_completion(project_id)
    assert project.ledger.status == "done"
    original_task_ids = set(project.ledger.tasks.keys())
    assert original_task_ids == {"t1"}

    # A live (still-executing) project must refuse a change request —
    # force this by directly checking the guard rather than racing a real
    # in-flight build.
    project.ledger.status = "executing"
    refused = await project.request_change("add a pricing section")
    assert refused is False
    project.ledger.status = "done"
    print("PASS: a project that isn't done/interrupted refuses a change request")

    # 2. Real change request against the done project.
    accepted = runtime.request_change(project_id, "add a pricing section")
    assert accepted
    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            break
    assert project.ledger.status == "done"
    assert original_task_ids <= set(project.ledger.tasks.keys()), "original task must not be lost"
    new_ids = set(project.ledger.tasks.keys()) - original_task_ids
    assert len(new_ids) == 1
    new_id = next(iter(new_ids))
    assert project.ledger.tasks[new_id].title == "Add a pricing section"
    assert project.ledger.tasks[new_id].status == "done"
    assert project.ledger.tasks["t1"].status == "done", "original task must not be re-run or disturbed"
    print("PASS: change request builds a new task against the existing architecture, original task untouched")

    # 3. The change is permanently recorded on the ledger.
    assert len(project.ledger.change_requests) == 1
    assert project.ledger.change_requests[0]["request"] == "add a pricing section"
    assert project.ledger.change_requests[0]["task_ids"] == [new_id]
    print("PASS: the change request is permanently recorded on the project's own ledger")

    # 4. Round-trip: reload from disk, change_requests + architecture_note survive.
    reloaded_runtime = CompanyRuntime(runs_root)
    reloaded = reloaded_runtime.projects[project_id]
    assert reloaded.ledger.change_requests == project.ledger.change_requests
    assert reloaded.ledger.architecture_note == "Single static HTML file (index.html), no build step."
    print("PASS: change_requests and architecture_note survive a reload from disk")

    print("=== ALL CHANGE REQUEST TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
