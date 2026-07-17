"""Verifies P0 (structured brief intake): optional requirement fields
submitted alongside the brief (target audience, must-haves, out-of-scope,
design notes, deadline, budget ceiling) actually reach the CEO kickoff,
Architect blueprint, and Delivery Manager decomposition prompts, and
survive a ledger round-trip (persisted + reloaded from disk). Pure
asyncio, no claude -p calls.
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


async def fake_run_agent(prompt, model, cwd, timeout_s=120.0, on_step=None, allowed_tools=None):
    seen_prompts.append(prompt)
    text = "{}"
    if "Decide whether the brief is genuinely ambiguous" in prompt:
        text = '{"questions": []}'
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


async def main():
    project_module.run_agent = fake_run_agent
    project_module.PROPOSAL_APPROVAL_TIMEOUT_S = 0.05  # auto-approve near-instantly in tests

    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "intake-test-runs")
    os.makedirs(runs_root, exist_ok=True)
    runtime = CompanyRuntime(runs_root)

    requirements = {
        "target_audience": "small coffee shop owners",
        "must_haves": "contact form, at least 5 menu items",
        "out_of_scope": "no payment processing",
        "design_notes": "warm earthy palette, serif headings",
        "deadline": "by Friday",
        "budget_ceiling": "$2 API-equivalent",
    }
    project_id = runtime.submit_project("Build a coffee shop landing page", requirements)

    q = bus.subscribe(project_id)
    while True:
        event = await asyncio.wait_for(q.get(), timeout=15)
        if event.type == "run_complete":
            break

    kickoff_prompt = next(p for p in seen_prompts if "Decide which roles this project genuinely needs" in p)
    blueprint_prompt = next(p for p in seen_prompts if "Produce the technical blueprint" in p)
    decompose_prompt = next(p for p in seen_prompts if "Decompose this into a small task list" in p)

    for label, prompt in [("kickoff", kickoff_prompt), ("blueprint", blueprint_prompt), ("decompose", decompose_prompt)]:
        assert "small coffee shop owners" in prompt, f"{label} prompt missing target_audience"
        assert "no payment processing" in prompt, f"{label} prompt missing out_of_scope"
        assert "warm earthy palette" in prompt, f"{label} prompt missing design_notes"
    print("PASS: structured requirements reach kickoff, blueprint, and decompose prompts")

    project = runtime.projects[project_id]
    assert project.ledger.requirements == requirements
    print("PASS: requirements are persisted on the ledger")

    # Round-trip: reload the same project dir fresh (simulates a restart)
    # and confirm requirements survive, same as brief/team_shape already do.
    reloaded_runtime = CompanyRuntime(runs_root)
    reloaded = reloaded_runtime.projects[project_id]
    assert reloaded.ledger.requirements == requirements
    print("PASS: requirements survive a reload from disk")

    # A bare brief with no requirements must still work exactly as before
    # — the whole point of everything being optional.
    seen_prompts.clear()
    bare_id = runtime.submit_project("Build a tiny static page that says Hi")
    q2 = bus.subscribe(bare_id)
    while True:
        event = await asyncio.wait_for(q2.get(), timeout=15)
        if event.type == "run_complete":
            break
    bare_kickoff = next(p for p in seen_prompts if "Decide which roles this project genuinely needs" in p)
    assert "Client-provided requirements" not in bare_kickoff
    print("PASS: a bare brief with no requirements renders no requirements block")

    print("=== ALL STRUCTURED INTAKE TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
