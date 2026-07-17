"""Verifies P2 (performance-informed staffing): a contractor with a strong
track record (>=2 tasks completed, >=2 of them first-attempt QA passes) is
promoted to full-time instead of released when their grace period elapses,
and a contractor with a weak/empty track record is still released as
before. Pure asyncio, no claude -p calls.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app.company.scheduler as scheduler_module
from app.company.roster import Company
from app.company.scheduler import Scheduler

promote_events = []
release_events = []


def record_promote(role, instance):
    promote_events.append((role, instance.instance_id))


def record_release(role, instance):
    release_events.append((role, instance.instance_id))


async def main():
    scheduler_module.CONTRACTOR_GRACE_SECONDS = 0.1
    company = Company()
    scheduler = Scheduler(company, on_release=record_release, on_promote=record_promote)

    # Force two contractors (full-time baseline is 2, cap is higher).
    fe_a = await scheduler.request_employee("frontend_dev", project_id="p1", task_id="t1")
    fe_b = await scheduler.request_employee("frontend_dev", project_id="p2", task_id="t2")
    strong = await scheduler.request_employee("frontend_dev", project_id="p3", task_id="t3")
    weak = await scheduler.request_employee("frontend_dev", project_id="p4", task_id="t4")
    assert strong.employment_type == "contractor" and weak.employment_type == "contractor"

    # `strong` earns a real track record: 2 tasks, both first-attempt passes.
    company.record_outcome(strong.instance_id, "frontend_dev", attempt=1, qa_pass=True)
    company.record_outcome(strong.instance_id, "frontend_dev", attempt=1, qa_pass=True)
    assert company.is_strong_performer(strong)

    # `weak` has no recorded outcomes at all — must not be promoted.
    assert not company.is_strong_performer(weak)

    scheduler.release_employee(fe_a)
    scheduler.release_employee(fe_b)
    scheduler.release_employee(strong)
    scheduler.release_employee(weak)
    await asyncio.sleep(0.3)  # > shrunk grace period

    assert any(r[1] == strong.instance_id for r in promote_events), "strong performer should be promoted"
    assert all(i.instance_id != strong.instance_id or i.employment_type == "full_time" for i in company.all_instances("frontend_dev"))
    assert any(i.instance_id == strong.instance_id for i in company.all_instances("frontend_dev")), "promoted instance stays on the roster"
    print("PASS: strong-performing contractor promoted to full-time instead of released")

    assert any(r[1] == weak.instance_id for r in release_events), "weak/no-track-record contractor should still be released"
    assert all(i.instance_id != weak.instance_id for i in company.all_instances("frontend_dev"))
    print("PASS: contractor with no track record is still released as before")

    print("=== ALL PROMOTION TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
