"""Verifies the global scheduler (Phase 14: two-tier employment): claiming
pre-staffed full-time instances first, contractor hiring only once demand
exceeds the full-time baseline, cap enforcement, FIFO queuing, and the
grace-period contractor release. Pure asyncio, no claude -p calls.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app.company.scheduler as scheduler_module
from app.company.roster import Company
from app.company.scheduler import Scheduler

hire_events = []
release_events = []


def record_hire(role, instance, project_id):
    hire_events.append((role, instance.instance_id, project_id))
    print(f"HIRE: {instance.instance_id} ({instance.employment_type}) for role={role}, project={project_id}")


def record_release(role, instance):
    release_events.append((role, instance.instance_id))
    print(f"RELEASE: {instance.instance_id} let go from role={role}")


async def main():
    # Shrink the grace period so the release test doesn't need a real 45s wait.
    scheduler_module.CONTRACTOR_GRACE_SECONDS = 0.1

    company = Company()
    scheduler = Scheduler(company, on_hire=record_hire, on_release=record_release)

    # 1. frontend_dev starts with 2 full-time instances pre-staffed — the
    # first 2 requests should CLAIM them directly, no hiring at all.
    assert company.active_count("frontend_dev") == 2
    fe_a = await scheduler.request_employee("frontend_dev", project_id="proj-A", task_id="a1")
    fe_b = await scheduler.request_employee("frontend_dev", project_id="proj-B", task_id="b1")
    assert {fe_a.instance_id, fe_b.instance_id} == {"frontend_dev#1", "frontend_dev#2"}
    assert fe_a.employment_type == "full_time" and fe_b.employment_type == "full_time"
    assert len(hire_events) == 0, "claiming existing full-time staff must not trigger a hire"
    print("PASS: first 2 requests claim pre-staffed full-time instances, no hiring")

    # 2. Both full-time instances now busy — a 3rd concurrent request must
    # hire a CONTRACTOR (not grow full-time headcount) since cap=4 allows it.
    fe_c = await scheduler.request_employee("frontend_dev", project_id="proj-C", task_id="c1")
    assert fe_c.instance_id == "frontend_dev#3" and fe_c.employment_type == "contractor"
    assert len(hire_events) == 1
    print("PASS: 3rd concurrent request hires a contractor, not another full-timer")

    # 3. A 4th request hires the last contractor slot (cap=4); a 5th must queue.
    fe_d = await scheduler.request_employee("frontend_dev", project_id="proj-D", task_id="d1")
    assert fe_d.instance_id == "frontend_dev#4" and fe_d.employment_type == "contractor"
    assert not company.can_hire("frontend_dev")

    fifth_task = asyncio.create_task(scheduler.request_employee("frontend_dev", project_id="proj-E", task_id="e1"))
    await asyncio.sleep(0.05)
    assert not fifth_task.done(), "5th request should queue — cap of 4 reached"
    print("PASS: hires up to cap=4 (2 full-time + 2 contractor), 5th request queues")

    # 4. Releasing fe_a resolves the queued request (FIFO), same as before the employment-type split.
    scheduler.release_employee(fe_a)
    fe_e = await asyncio.wait_for(fifth_task, timeout=1)
    assert fe_e.instance_id == fe_a.instance_id == "frontend_dev#1"
    assert fe_e.project_id == "proj-E" and fe_e.task_id == "e1"
    print("PASS: release() still resolves the queued request with the freed instance (FIFO)")

    # 5. Grace-period contractor release: release a contractor with nothing
    # queued for the role — after the (shrunk) grace period it should be
    # fired (removed from the roster), not just left idle forever.
    before_count = company.active_count("frontend_dev")
    scheduler.release_employee(fe_c)  # fe_c is the contractor from step 2
    assert company.active_count("frontend_dev") == before_count, "still present immediately after release (grace period pending)"
    await asyncio.sleep(0.3)  # > shrunk grace period
    assert company.active_count("frontend_dev") == before_count - 1, "contractor should be fired after grace period elapses idle"
    assert any(r[1] == fe_c.instance_id for r in release_events), "on_release callback should have fired"
    assert all(i.instance_id != fe_c.instance_id for i in company.all_instances("frontend_dev"))
    print("PASS: idle contractor is fired after the grace period, full-time staff untouched")

    print("=== ALL SCHEDULER TESTS PASSED ===")


if __name__ == "__main__":
    asyncio.run(main())
