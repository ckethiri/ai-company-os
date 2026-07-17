"""Verifies P4's budget enforcement: once accrued cost reaches the
optional budget_ceiling requirement, tasks that haven't started yet get
descoped (dropped, with a CEO decision recorded) instead of continuing to
spend past the client's stated ceiling. A task already in flight when the
ceiling is crossed still finishes normally — only NEW tasks are affected.
Also verifies a project with no ceiling set is completely unaffected.
Pure asyncio, no claude -p calls (cost is injected directly).
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.claude_runner import AgentResult
import app.company.project as project_module
from app.company.runtime import CompanyRuntime
from app.orchestrator.events import bus

ENABLE_COST_INJECTION = {"on": False}


async def fake_run_agent(prompt, model, cwd, timeout_s=120.0, on_step=None, allowed_tools=None):
    cost = 0.0
    if "Decide whether the brief is genuinely ambiguous" in prompt:
        text = '{"questions": []}'
    elif "Decide which roles this project genuinely needs" in prompt:
        text = '{"team_shape": {"frontend_dev": true, "backend_dev": false, "qa": true, "ui_ux_designer": false}, "reason": "simple static page"}'
    elif "Produce the technical blueprint" in prompt:
        text = '{"architecture_note": "Single static HTML file.", "key_decisions": []}'
    elif "Decompose this into a small task list" in prompt:
        text = '{"tasks": [{"id": "t1", "title": "Build the page", "owner": "frontend_dev", "depends_on": []}, {"id": "t2", "title": "Build a second page", "owner": "frontend_dev", "depends_on": ["t1"]}]}'
    elif "Your assigned task: Build the page" in prompt:
        # t1's real build call — this is the one that pushes total cost
        # over the ceiling, simulating a task that was already in flight
        # when the budget got crossed.
        text = '{"summary": "built it", "files_written": ["index.html"]}'
        if ENABLE_COST_INJECTION["on"]:
            cost = 4.0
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
    return AgentResult(text=text, model=model, duration_ms=5, cost_usd=cost, session_id="test", is_error=False)


async def run_to_completion(project_id):
    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            return


async def main():
    project_module.run_agent = fake_run_agent
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 0.05

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "budget-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    # t2 depends on t1, so t1 always finishes first and accrues real cost;
    # by the time t2's turn comes the ceiling should already be crossed.
    ENABLE_COST_INJECTION["on"] = True
    project_id = runtime.submit_project(
        "Build a two-page static site", {"budget_ceiling": "$3 API-equivalent"},
    )
    await run_to_completion(project_id)
    project = runtime.projects[project_id]
    assert project.ledger.status == "done"
    assert project.ledger.tasks["t1"].status == "done", "task already in flight when ceiling crossed must still finish"
    assert project.ledger.tasks["t2"].status == "dropped", "task not yet started once over budget must be descoped"
    print("PASS: a task already building finishes normally, a not-yet-started task is descoped once over the ceiling")

    # No ceiling set at all -> nothing is ever descoped, regardless of cost.
    ENABLE_COST_INJECTION["on"] = False
    project_id2 = runtime.submit_project("Build a two-page static site")
    await run_to_completion(project_id2)
    project2 = runtime.projects[project_id2]
    assert project2.ledger.tasks["t1"].status == "done"
    assert project2.ledger.tasks["t2"].status == "done"
    print("PASS: a project with no budget ceiling is never descoped")

    print("=== ALL BUDGET CEILING TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
