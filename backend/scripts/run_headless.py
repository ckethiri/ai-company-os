"""Headless smoke test: run one brief through the full engine, print events
to console as they happen. No FastAPI/React involved — proves Phase 2 works
before Phase 3 wires it to a dashboard.

Usage: python -m scripts.run_headless "<brief>"
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.orchestrator.engine import Run
from app.orchestrator.events import bus


async def print_events(run_id: str, stop_event: asyncio.Event):
    q = bus.subscribe(run_id)
    while not stop_event.is_set():
        try:
            event = await asyncio.wait_for(q.get(), timeout=0.5)
        except asyncio.TimeoutError:
            continue
        line = f"[{event.type}]"
        if event.agent:
            line += f" agent={event.agent}({event.model})"
        if event.task_id:
            line += f" task={event.task_id}"
        if event.payload:
            line += f" payload={event.payload}"
        print(line, flush=True)


async def main():
    brief = sys.argv[1] if len(sys.argv) > 1 else "Build a tiny one-page static HTML site with a header that says 'Hello from the AI Company'."
    runs_root = os.path.join(os.path.dirname(__file__), "..", "..", "ledger", "runs")
    os.makedirs(runs_root, exist_ok=True)

    run = Run(brief, runs_root)
    stop_event = asyncio.Event()
    printer = asyncio.create_task(print_events(run.run_id, stop_event))

    print(f"=== run_id: {run.run_id} ===")
    print(f"=== run_dir: {run.run_dir} ===")

    result = await run.run()
    stop_event.set()
    await printer

    print("=== FINAL ===")
    print(result)
    print(f"=== TOTAL COST (api-equivalent): ${run.total_cost:.4f} ===")


if __name__ == "__main__":
    asyncio.run(main())
