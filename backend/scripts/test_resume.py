"""Verifies P4 (resume interrupted projects): a project reloaded from disk
after a simulated server restart — one task already done, one still
pending, decomposition already complete — resumes straight into executing
the pending task and finalizing, WITHOUT re-running kickoff/architect/
decomposition (that would waste real cost and could produce a different
team shape than what already built the "done" task). Pure asyncio, no
claude -p calls.
"""
import asyncio
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.claude_runner import AgentResult
import app.company.project as project_module
from app.company.runtime import CompanyRuntime
from app.orchestrator.events import bus


async def fake_run_agent(prompt, model, cwd, timeout_s=120.0, on_step=None, allowed_tools=None):
    if "Decide which roles this project genuinely needs" in prompt:
        raise AssertionError("resume must not re-run CEO kickoff — decomposition already happened")
    if "Produce the technical blueprint" in prompt:
        raise AssertionError("resume must not re-run the Architect — decomposition already happened")
    if "Decompose this into a small task list" in prompt:
        raise AssertionError("resume must not re-run decomposition — tasks already exist on disk")
    if "Your assigned task:" in prompt:
        text = '{"summary": "finished the interrupted task", "files_written": ["app.py"]}'
    elif "closing out this project" in prompt:
        text = '{"approved": true, "summary": "Delivered after resuming."}'
    elif "first-person message" in prompt:
        text = "picked up where we left off"
    elif "QA Reviewer" in prompt:
        text = '{"pass": true, "reason": "Ran python3 -m py_compile app.py, exit 0."}'
    elif "resuming" in prompt.lower() or "System" in prompt:
        text = "Resuming."
    else:
        raise AssertionError(f"unrecognized prompt: {prompt[:100]}")
    return AgentResult(text=text, model=model, duration_ms=5, cost_usd=0.0, session_id="test", is_error=False)


async def main():
    project_module.run_agent = fake_run_agent

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "resume-test-runs")
    if os.path.exists(runs_root):
        shutil.rmtree(runs_root)
    os.makedirs(runs_root, exist_ok=True)

    # Hand-construct the on-disk state a real interrupted run would have
    # left behind: decomposition finished (2 tasks), t1 done, t2 stuck
    # in_progress when the process died.
    project_id = "resume-test-project"
    project_dir = os.path.join(runs_root, project_id)
    os.makedirs(project_dir, exist_ok=True)
    tasks_payload = {
        "run_id": project_id,
        "brief": "Build a tiny backend app",
        "status": "executing",
        "team_shape": {"frontend_dev": False, "backend_dev": True, "qa": True, "ui_ux_designer": False},
        "total_cost_usd": 0.01,
        "tasks": [
            {
                "id": "t1", "title": "Build the health endpoint", "owner": "backend_dev",
                "depends_on": [], "status": "done", "attempt": 1, "model": "sonnet",
                "output_ref": "app.py", "instance_id": "backend_dev#1", "history": [],
            },
            {
                "id": "t2", "title": "Build the CRUD endpoint", "owner": "backend_dev",
                "depends_on": [], "status": "in_progress", "attempt": 1, "model": "sonnet",
                "output_ref": None, "instance_id": "backend_dev#1", "history": [],
            },
        ],
    }
    with open(os.path.join(project_dir, "tasks.json"), "w") as f:
        json.dump(tasks_payload, f)
    open(os.path.join(project_dir, "decisions.md"), "a").close()
    open(os.path.join(project_dir, "findings.md"), "a").close()
    open(os.path.join(project_dir, "chat.jsonl"), "a").close()

    # Simulates the server restart: a fresh CompanyRuntime reloads this
    # project from disk and marks it "interrupted" in memory.
    runtime = CompanyRuntime(runs_root)
    project = runtime.projects[project_id]
    assert project.ledger.status == "interrupted"
    assert project.ledger.tasks["t1"].status == "done"
    assert project.ledger.tasks["t2"].status == "in_progress"

    resumed = runtime.resume_project(project_id)
    assert resumed, "resume_project should accept an interrupted project"

    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            break

    assert project.ledger.status == "done"
    assert project.ledger.tasks["t1"].status == "done", "already-done task must stay done, not get re-run"
    assert project.ledger.tasks["t2"].status == "done", "the interrupted task must actually get finished"
    assert project.ledger.tasks["t2"].history, "the resumed task should have a real attempt record"
    print("PASS: interrupted project resumes straight into executing the pending task, skips kickoff/decompose")

    # Resuming again (already done) must be rejected, not silently re-run.
    assert not runtime.resume_project(project_id), "resume_project must refuse a project that's already done"
    print("PASS: resume_project refuses a non-interrupted project")

    print("=== ALL RESUME TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
