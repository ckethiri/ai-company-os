"""FastAPI layer: submit a brief, stream live events via SSE, serve the
ledger snapshot and the built artifact for preview. No business logic here —
it only starts/observes Run instances from app.orchestrator.engine.
"""
import asyncio
import os
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.orchestrator.engine import Run
from app.orchestrator.events import bus, emit
from app.company.runtime import CompanyRuntime

RUNS_ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "..", "ledger", "runs")
os.makedirs(RUNS_ROOT, exist_ok=True)

PROJECTS_ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "..", "ledger", "projects")
runtime = CompanyRuntime(PROJECTS_ROOT)

app = FastAPI(title="AI Company OS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # local demo only
    allow_methods=["*"],
    allow_headers=["*"],
)

_active_runs: dict[str, Run] = {}


class BriefRequest(BaseModel):
    brief: str


class ProjectRequest(BriefRequest):
    # Structured intake (P0) — every field optional so a bare one-line
    # brief still works exactly as before; anything filled in gets
    # rendered into the CEO/Architect/Delivery Manager prompts (see
    # app/company/prompts.py format_requirements).
    target_audience: Optional[str] = None
    must_haves: Optional[str] = None
    out_of_scope: Optional[str] = None
    design_notes: Optional[str] = None
    deadline: Optional[str] = None
    budget_ceiling: Optional[str] = None
    # Client Agent — when true, an AI plays the client for every pause
    # point (discovery answers, proposal approval, one proactive
    # post-delivery follow-up) instead of waiting for a real human.
    simulate_client: bool = False

    def requirements_dict(self) -> dict:
        return {
            k: v for k, v in {
                "target_audience": self.target_audience,
                "must_haves": self.must_haves,
                "out_of_scope": self.out_of_scope,
                "design_notes": self.design_notes,
                "deadline": self.deadline,
                "budget_ceiling": self.budget_ceiling,
            }.items() if v
        }


async def _run_and_report_failure(run: Run):
    try:
        await run.run()
    except Exception as e:
        # Without this, a failure in the top-level flow (kickoff,
        # decomposition, or final approval — anything outside a single
        # task's own try/except) would die as an unretrieved asyncio Task
        # exception: logged server-side, but the dashboard would sit at
        # "RUNNING" forever with no signal anything went wrong.
        await run.ledger.set_status("failed")
        await run.ledger.record_decision("System (run failure)", f"Run failed: {e}")
        await emit(run.run_id, "run_failed", payload={"error": str(e)})


@app.post("/runs")
async def create_run(req: BriefRequest):
    run = Run(req.brief, RUNS_ROOT)
    _active_runs[run.run_id] = run
    asyncio.create_task(_run_and_report_failure(run))
    return {"run_id": run.run_id}


@app.get("/runs/{run_id}")
async def get_run(run_id: str):
    run = _active_runs.get(run_id)
    if not run:
        raise HTTPException(404, "unknown run_id")
    return {"snapshot": run.ledger.snapshot(), "total_cost_usd": run.total_cost}


@app.get("/runs/{run_id}/artifact-files")
async def list_artifact_files(run_id: str):
    run = _active_runs.get(run_id)
    if not run:
        raise HTTPException(404, "unknown run_id")
    files = []
    for root, _, names in os.walk(run.artifact_dir):
        for name in names:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, run.artifact_dir)
            files.append(rel.replace(os.sep, "/"))
    return {"files": sorted(files)}


@app.get("/runs/{run_id}/events")
async def stream_events(run_id: str):
    if run_id not in _active_runs:
        raise HTTPException(404, "unknown run_id")

    async def event_generator():
        q = bus.subscribe(run_id)
        try:
            while True:
                event = await q.get()
                yield {"event": event.type, "data": _event_json(event)}
        finally:
            bus.unsubscribe(run_id, q)

    return EventSourceResponse(event_generator())


def _event_json(event) -> str:
    import json
    return json.dumps(event.to_dict())


# Serve each run's artifact directory for live preview in the dashboard.
app.mount(
    "/artifacts",
    StaticFiles(directory=os.path.abspath(RUNS_ROOT), html=False, check_dir=False),
    name="artifacts",
)


# --- Company model (Phase 6+): one shared roster, multiple projects ---

@app.post("/company/projects")
async def create_project(req: ProjectRequest):
    project_id = runtime.submit_project(req.brief, req.requirements_dict(), req.simulate_client)
    return {"project_id": project_id}


class DiscoveryAnswersRequest(BaseModel):
    answers: list[str] = []
    skip: bool = False


@app.post("/company/projects/{project_id}/answers")
async def submit_discovery_answers(project_id: str, req: DiscoveryAnswersRequest):
    project = runtime.projects.get(project_id)
    if not project:
        raise HTTPException(404, "unknown project_id")
    if project.ledger.status != "awaiting_client":
        raise HTTPException(409, "project is not awaiting client input")
    await project.provide_discovery_answers(req.answers, req.skip)
    return {"ok": True}


class ProposalDecisionRequest(BaseModel):
    action: str  # "approve" | "revise"
    feedback: str = ""


@app.post("/company/projects/{project_id}/proposal")
async def submit_proposal_decision(project_id: str, req: ProposalDecisionRequest):
    project = runtime.projects.get(project_id)
    if not project:
        raise HTTPException(404, "unknown project_id")
    if project.ledger.status != "awaiting_approval":
        raise HTTPException(409, "project is not awaiting proposal approval")
    if req.action not in ("approve", "revise"):
        raise HTTPException(422, "action must be 'approve' or 'revise'")
    await project.provide_proposal_decision(req.action, req.feedback)
    return {"ok": True}


class ChangeRequestBody(BaseModel):
    request: str


@app.post("/company/projects/{project_id}/change-request")
async def submit_change_request(project_id: str, req: ChangeRequestBody):
    if project_id not in runtime.projects:
        raise HTTPException(404, "unknown project_id")
    if not req.request.strip():
        raise HTTPException(422, "request must not be empty")
    accepted = runtime.request_change(project_id, req.request)
    if not accepted:
        raise HTTPException(409, "project must be done or interrupted to request a change — it's still actively building")
    return {"accepted": True}


@app.post("/company/projects/{project_id}/resume")
async def resume_project(project_id: str):
    if project_id not in runtime.projects:
        raise HTTPException(404, "unknown project_id")
    resumed = runtime.resume_project(project_id)
    if not resumed:
        raise HTTPException(409, "project is not in an interrupted state")
    return {"resumed": True}


@app.delete("/company/projects/{project_id}")
async def delete_project(project_id: str):
    if project_id not in runtime.projects:
        raise HTTPException(404, "unknown project_id")
    deleted = runtime.delete_project(project_id)
    if not deleted:
        raise HTTPException(409, "project is still running — wait for it to finish before deleting")
    return {"deleted": True}


@app.get("/company/projects")
async def list_projects():
    return {
        "projects": [
            {
                "project_id": pid,
                "brief": project.brief,
                "status": project.ledger.status,
                "total_cost_usd": project.total_cost,
                "simulate_client": project.simulate_client,
            }
            for pid, project in runtime.projects.items()
        ]
    }


@app.get("/company/projects/{project_id}")
async def get_project(project_id: str):
    project = runtime.projects.get(project_id)
    if not project:
        raise HTTPException(404, "unknown project_id")
    return {"snapshot": project.ledger.snapshot(), "total_cost_usd": project.total_cost}


@app.get("/company/projects/{project_id}/tasks/{task_id}")
async def get_project_task(project_id: str, task_id: str):
    from dataclasses import asdict
    project = runtime.projects.get(project_id)
    if not project:
        raise HTTPException(404, "unknown project_id")
    task = project.ledger.tasks.get(task_id)
    if not task:
        raise HTTPException(404, "unknown task_id")
    result = asdict(task)
    # Live tool-call steps for the current attempt — only meaningful while
    # in_progress; once an attempt finishes, its steps live permanently in
    # `history` instead (see Project._execute_task_inner).
    result["live_steps"] = project._live_steps.get(task_id, [])
    return result


@app.get("/company/projects/{project_id}/chat")
async def get_project_chat(project_id: str):
    project = runtime.projects.get(project_id)
    if not project:
        raise HTTPException(404, "unknown project_id")
    return {"messages": project.ledger.chat}


@app.get("/company/projects/{project_id}/artifact-files")
async def list_project_artifact_files(project_id: str):
    project = runtime.projects.get(project_id)
    if not project:
        raise HTTPException(404, "unknown project_id")
    files = []
    for root, _, names in os.walk(project.artifact_dir):
        for name in names:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, project.artifact_dir)
            files.append(rel.replace(os.sep, "/"))
    return {"files": sorted(files)}


@app.get("/company/projects/{project_id}/events")
async def stream_project_events(project_id: str):
    if project_id not in runtime.projects:
        raise HTTPException(404, "unknown project_id")

    async def event_generator():
        q = bus.subscribe(project_id)
        try:
            while True:
                event = await q.get()
                yield {"event": event.type, "data": _event_json(event)}
        finally:
            bus.unsubscribe(project_id, q)

    return EventSourceResponse(event_generator())


@app.get("/company/roster")
async def get_roster():
    return runtime.roster_snapshot()


@app.get("/company/events")
async def stream_company_events():
    """Company-wide channel — currently only carries hire/onboarding events
    broadcast regardless of which project triggered them (see
    CompanyRuntime._narrate_hire)."""
    async def event_generator():
        q = bus.subscribe("company")
        try:
            while True:
                event = await q.get()
                yield {"event": event.type, "data": _event_json(event)}
        finally:
            bus.unsubscribe("company", q)

    return EventSourceResponse(event_generator())


app.mount(
    "/company-artifacts",
    StaticFiles(directory=os.path.abspath(PROJECTS_ROOT), html=False, check_dir=False),
    name="company-artifacts",
)
