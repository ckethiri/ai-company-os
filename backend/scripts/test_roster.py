"""Verifies the Company roster model (Phase 14: two-tier employment):
full-time baseline pre-instantiated at startup, contractor hiring beyond
that up to cap, and firing a contractor removes them entirely. Pure
data-model test, no claude -p calls.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.company.roster import Company, HiringLimitReached
from app.company.roles import ROLE_POOLS


def main():
    c = Company()

    # every role's full-time baseline is pre-instantiated at startup,
    # including engineering roles now (2 frontend, 2 backend, etc.) — not
    # just the executive/management roles.
    for role, cfg in ROLE_POOLS.items():
        count = c.active_count(role)
        assert count == cfg.full_time, f"{role} should start with {cfg.full_time} full-time instance(s), has {count}"
        for inst in c.all_instances(role):
            assert inst.employment_type == "full_time", f"{role} startup instances should all be full_time"
    print("PASS: every role's full-time baseline is pre-instantiated at startup")

    # frontend_dev: full_time=2, cap=4 — hiring 2 more contractors works, a 3rd blocks
    fe3 = c.hire("frontend_dev", employment_type="contractor")
    assert fe3.instance_id == "frontend_dev#3" and fe3.employment_type == "contractor"
    fe4 = c.hire("frontend_dev", employment_type="contractor")
    assert fe4.instance_id == "frontend_dev#4"
    assert not c.can_hire("frontend_dev")
    try:
        c.hire("frontend_dev", employment_type="contractor")
        raise AssertionError("should have raised HiringLimitReached")
    except HiringLimitReached:
        pass
    print("PASS: frontend_dev hires contractors up to cap=4 (2 full-time + 2 contractor), then blocks")

    # executive roles have full_time == cap — no contractor overflow possible
    assert not c.can_hire("ceo"), "CEO must not support contractor overflow (full_time == cap)"
    print("PASS: CEO has no contractor overflow (full_time == cap == 1)")

    # claim / release cycle unaffected by the employment-type change
    claimed = c.claim("frontend_dev", project_id="proj-1", task_id="t1")
    assert claimed is not None and claimed.status == "busy"
    assert claimed.project_id == "proj-1" and claimed.task_id == "t1"

    c.release(claimed.instance_id, "frontend_dev")
    released = [i for i in c.all_instances("frontend_dev") if i.instance_id == claimed.instance_id][0]
    assert released.status == "idle" and released.project_id is None
    print("PASS: claim()/release() work the same regardless of employment_type")

    # fire() removes a contractor entirely (never called on full-time staff)
    before = c.active_count("frontend_dev")
    c.fire(fe4.instance_id, "frontend_dev")
    after = c.active_count("frontend_dev")
    assert after == before - 1, "fire() should remove exactly one instance"
    assert all(i.instance_id != fe4.instance_id for i in c.all_instances("frontend_dev"))
    assert c.can_hire("frontend_dev"), "firing a contractor should free up cap headroom again"
    print("PASS: fire() removes a contractor from the roster and frees cap headroom")

    print("=== ALL ROSTER TESTS PASSED ===")


if __name__ == "__main__":
    main()
