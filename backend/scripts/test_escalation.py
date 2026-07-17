"""Exercises the real escalation/reassignment control flow in engine.py
without spawning actual `claude -p` calls — only the external CLI boundary
is faked, so ledger updates, event emission, and the attempt-counting logic
all run for real. This is how we prove the reassignment path works without
gaming a live demo by forcing a real QA agent to fail on command.

Scenario: one task, QA rejects attempts 1 and 2 (triggering the reassignment
event on attempt 2), then passes on attempt 3 — proving both the reassignment
firing and recovery to completion.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.engine import Run
from app.orchestrator.events import bus
from app.config import ROLES

qa_call_count = {"t1": 0}


async def fake_call(self, role, task_id, prompt, fallback=None):
    if role == "ceo":
        if "Decide the minimal team" in prompt:
            return {
                "team_shape": {"frontend_dev": True, "backend_dev": False, "security_reviewer": False},
                "reason": "test scenario — frontend only",
                "architecture_note": "n/a",
            }
        return {"approved": True, "summary": "Test run complete after one reassignment cycle."}
    if role == "delivery_manager":
        return {"tasks": [{"id": "t1", "title": "Build the test page", "owner": "frontend_dev"}]}
    if role == "frontend_dev":
        return {"summary": "built it", "files_written": ["artifact/frontend/index.html"]}
    if role == "qa":
        qa_call_count["t1"] += 1
        n = qa_call_count["t1"]
        if n < 3:
            return {"pass": False, "reason": f"forced test rejection #{n}"}
        return {"pass": True, "reason": "forced test pass on 3rd attempt"}
    raise AssertionError(f"unexpected role {role}")


async def print_events(run_id, stop_event):
    q = bus.subscribe(run_id)
    while not stop_event.is_set():
        try:
            event = await asyncio.wait_for(q.get(), timeout=0.2)
        except asyncio.TimeoutError:
            continue
        print(f"[{event.type}] task={event.task_id} payload={event.payload}")


async def main():
    Run._call = fake_call
    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "test-runs")
    os.makedirs(runs_root, exist_ok=True)

    run = Run("TEST: escalation path", runs_root)
    stop_event = asyncio.Event()
    printer = asyncio.create_task(print_events(run.run_id, stop_event))

    result = await run.run()
    stop_event.set()
    await printer

    print("=== final task state ===")
    for t in run.ledger.tasks.values():
        print(f"  {t.id}: status={t.status} attempt={t.attempt} owner={t.owner}")

    assert run.ledger.tasks["t1"].status == "done", "task should have recovered to done after reassignment"
    assert run.ledger.tasks["t1"].attempt == 3, "should have taken 3 attempts"
    print("=== PASS: reassignment path recovered task to done in 3 attempts ===")


if __name__ == "__main__":
    asyncio.run(main())
