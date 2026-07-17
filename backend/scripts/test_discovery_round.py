"""Verifies P1 (discovery round): when the Account Manager decides a brief
is ambiguous, the project pauses at 'awaiting_client' with real questions
persisted to the ledger, the client's answers get folded into
`requirements` (visible to every downstream prompt), and the project then
completes normally. Also verifies the skip path, and that a project the
Account Manager judges unambiguous never pauses at all. Pure asyncio, no
claude -p calls.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.claude_runner import AgentResult
import app.company.project as project_module
from app.company.runtime import CompanyRuntime
from app.orchestrator.events import bus

seen_prompts = []
ASK_QUESTIONS = True


async def fake_run_agent(prompt, model, cwd, timeout_s=120.0, on_step=None, allowed_tools=None):
    seen_prompts.append(prompt)
    if "Decide whether the brief is genuinely ambiguous" in prompt:
        text = (
            '{"questions": ["What scale of business is this for?", "Any specific menu items to feature?"]}'
            if ASK_QUESTIONS else '{"questions": []}'
        )
    elif "Decide which roles this project genuinely needs" in prompt:
        text = '{"team_shape": {"frontend_dev": true, "backend_dev": false, "qa": true, "ui_ux_designer": false}, "reason": "simple static page"}'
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


async def main():
    global ASK_QUESTIONS
    project_module.run_agent = fake_run_agent
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 0.05  # auto-approve near-instantly in tests

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "discovery-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    # 1. Ambiguous brief -> pauses at awaiting_client with real questions.
    ASK_QUESTIONS = True
    project_id = runtime.submit_project("Build a coffee shop landing page")
    project = runtime.projects[project_id]
    await wait_for_status(project, "awaiting_client")
    assert len(project.ledger.discovery_questions) == 2
    assert project.ledger.discovery_questions[0] == "What scale of business is this for?"
    print("PASS: ambiguous brief pauses at awaiting_client with real questions persisted")

    # Client answers -> requirements gets the Q&A folded in, project resumes to completion.
    await project.provide_discovery_answers(["A small independent shop", "Espresso and cold brew"], skip=False)
    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            break
    assert "discovery_qa" in project.ledger.requirements
    assert "A small independent shop" in project.ledger.requirements["discovery_qa"]
    kickoff_prompts = [p for p in seen_prompts if "Decide which roles this project genuinely needs" in p]
    assert any("A small independent shop" in p for p in kickoff_prompts), "answers must reach the CEO kickoff prompt"
    assert project.ledger.status == "done"
    print("PASS: client answers are folded into requirements and reach the CEO kickoff prompt; project completes")

    # 2. Skip path — client explicitly skips, project still completes.
    seen_prompts.clear()
    project_id2 = runtime.submit_project("Build a coffee shop landing page for Brew9")
    project2 = runtime.projects[project_id2]
    await wait_for_status(project2, "awaiting_client")
    await project2.provide_discovery_answers([], skip=True)
    q2 = bus.subscribe(project_id2)
    while True:
        event = await asyncio.wait_for(q2.get(), timeout=15)
        if event.type == "run_complete":
            break
    assert "discovery_qa" not in project2.ledger.requirements
    assert project2.ledger.status == "done"
    print("PASS: skipping discovery still completes the project, no discovery_qa recorded")

    # 3. Unambiguous brief -> never pauses at all.
    ASK_QUESTIONS = False
    project_id3 = runtime.submit_project("Build a tiny static page that says Hi")
    q3 = bus.subscribe(project_id3)
    saw_awaiting = False
    while True:
        event = await asyncio.wait_for(q3.get(), timeout=15)
        if event.type == "discovery_questions":
            saw_awaiting = True
        if event.type == "run_complete":
            break
    assert not saw_awaiting
    project3 = runtime.projects[project_id3]
    assert project3.ledger.status == "done"
    print("PASS: an unambiguous brief never pauses for discovery at all")

    print("=== ALL DISCOVERY ROUND TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
