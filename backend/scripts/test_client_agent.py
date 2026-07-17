"""Verifies the Client Agent (simulate_client=True): every pause that
would otherwise wait on a real human — discovery answers, proposal
approval/revision — gets answered by an AI playing the client, grounded in
that project's own brief/requirements, and every simulated message is
labeled distinctly ("the client (simulated)") so it's never confused with
a real human's decision. Also verifies the proactive post-delivery
follow-up: the client agent can request exactly ONE follow-up change after
delivery, and never a second one. Pure asyncio, no claude -p calls.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.claude_runner import AgentResult
import app.company.project as project_module
from app.company.runtime import CompanyRuntime
from app.orchestrator.events import bus

WANTS_FOLLOWUP = {"on": False}
FOLLOWUP_CALLS = {"count": 0}


async def fake_run_agent(prompt, model, cwd, timeout_s=120.0, on_step=None, allowed_tools=None):
    if "Decide whether the brief is genuinely ambiguous" in prompt:
        text = '{"questions": ["What scale of business is this for?"]}'
    elif "role-playing the CLIENT who submitted" in prompt:
        assert "coffee shop" in prompt, "client agent's answer prompt must be grounded in the real brief"
        text = '{"answers": ["A small independent shop, nothing fancy"]}'
    elif "Decide which roles this project genuinely needs" in prompt:
        text = '{"team_shape": {"frontend_dev": true, "backend_dev": false, "qa": true, "ui_ux_designer": false}, "reason": "simple static page"}'
    elif "Produce the technical blueprint" in prompt:
        text = '{"architecture_note": "Single static HTML file.", "key_decisions": []}'
    elif "role-playing the CLIENT reviewing the company" in prompt:
        assert "Single static HTML file" in prompt, "client agent's proposal review must see the real architecture note"
        text = '{"action": "approve", "feedback": ""}'
    elif "Decompose this into a small task list" in prompt:
        text = '{"tasks": [{"id": "t1", "title": "Build the page", "owner": "frontend_dev", "depends_on": []}]}'
    elif "Your assigned task:" in prompt:
        text = '{"summary": "built it", "files_written": ["index.html"]}'
    elif "closing out this project" in prompt:
        text = '{"approved": true, "summary": "Delivered the coffee shop page."}'
    elif "role-playing the CLIENT reviewing the project the company just" in prompt:
        FOLLOWUP_CALLS["count"] += 1
        assert "Delivered the coffee shop page" in prompt, "followup prompt must see the real final summary"
        text = (
            '{"wants_change": true, "change_request": "add a pricing section"}'
            if WANTS_FOLLOWUP["on"] else '{"wants_change": false, "change_request": ""}'
        )
    elif "already delivered to the client" in prompt:
        text = '{"tasks": [{"id": "cr1", "title": "Add a pricing section", "owner": "frontend_dev", "depends_on": []}]}'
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
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 300  # must never be hit — the client agent always answers directly

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "client-agent-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    # 1. Full autonomous run: discovery answered, proposal approved, no
    # human interaction at all, no timeout ever hit.
    WANTS_FOLLOWUP["on"] = False
    project_id = runtime.submit_project("Build a coffee shop landing page", simulate_client=True)
    project = runtime.projects[project_id]
    await run_to_completion(project_id)
    assert project.ledger.status == "done"
    assert "discovery_qa" in project.ledger.requirements
    assert "A small independent shop" in project.ledger.requirements["discovery_qa"]
    print("PASS: simulate_client answers discovery and approves the proposal with no human interaction")

    # Every client-attributed message must be clearly labeled simulated.
    client_messages = [c for c in project.ledger.chat if c["from"] == "the client (simulated)"]
    assert len(client_messages) >= 2, "both the discovery answer and proposal approval should be labeled"
    assert not any(c["from"] == "the client" for c in project.ledger.chat), "no message should use the unlabeled 'the client'"
    print("PASS: every simulated client message is labeled 'the client (simulated)', never bare 'the client'")

    # 2. No proactive follow-up when the client agent is satisfied.
    assert not project.ledger.change_requests
    print("PASS: a satisfied client agent doesn't invent a follow-up change")

    # 3. Proactive follow-up: client agent asks for exactly one change after delivery.
    WANTS_FOLLOWUP["on"] = True
    FOLLOWUP_CALLS["count"] = 0
    project_id2 = runtime.submit_project("Build a coffee shop landing page", simulate_client=True)
    project2 = runtime.projects[project_id2]
    q2 = bus.subscribe(project_id2)
    run_complete_count = 0
    while run_complete_count < 2:
        event = await asyncio.wait_for(q2.get(), timeout=15)
        if event.type == "run_complete":
            run_complete_count += 1
    assert project2.ledger.status == "done"
    assert len(project2.ledger.change_requests) == 1
    assert project2.ledger.change_requests[0]["request"] == "add a pricing section"
    assert project2.ledger.tasks["cr1"].status == "done"
    assert FOLLOWUP_CALLS["count"] == 1, "the client agent must be asked for a follow-up exactly once, never twice"
    print("PASS: a simulated client can proactively request exactly ONE follow-up change, never a second one")

    print("=== ALL CLIENT AGENT TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
