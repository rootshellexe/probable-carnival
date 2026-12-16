"""Engineer decisions. One code path for the dashboard (and Slack later).

There is no execution path in this POC. An approved action is recorded with
the exact call that *would* be made, and stays pending until Phase 3+, which
this codebase does not implement."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agents.base import ResourceState
from app.agents.pipeline import build_adapters
from app.agents.safety import policy_input
from app.integrations.aws import CloudResource
from app.models import Finding, Resource, ReviewAction
from app.schemas import ActionRequest
from app.scope import get_scope
from app.services.audit import record
from app.services.policy import evaluate_policy


class ActionError(ValueError):
    pass


def latest_finding(db: Session, rid: str) -> Finding | None:
    return db.query(Finding).filter(Finding.resource_id == rid).order_by(Finding.id.desc()).first()


def dry_run_plan(row: Resource) -> str:
    if row.rtype == "ec2":
        return f"ec2:TerminateInstances(InstanceIds=['{row.native_id}']) in {row.region}"
    if row.rtype == "rds":
        return (f"rds:DeleteDBInstance(DBInstanceIdentifier='{row.native_id}', "
                f"FinalDBSnapshotIdentifier='{row.native_id}-final') in {row.region}")
    return f"ec2:CreateSnapshot(VolumeId='{row.native_id}') then ec2:DeleteVolume(VolumeId='{row.native_id}')"


def _row_resource(row: Resource) -> CloudResource:
    return CloudResource(source=row.source, region=row.region, rtype=row.rtype, native_id=row.native_id,
                         name=row.name, state=row.state, size=row.size, tags=row.tags, created_at=row.created_at)


def apply_action(db: Session, rid: str, req: ActionRequest, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    row = db.get(Resource, rid)
    if row is None:
        raise ActionError("resource not found")
    f = latest_finding(db, rid)
    if f is None:
        raise ActionError("resource has not been analysed yet")
    act = ReviewAction(resource_id=rid, finding_id=f.id, action=req.action, actor=req.actor, role=req.role,
                       note=req.note, params={})
    detail: dict = {}

    if req.action == "keep":
        row.exempt, row.outcome, row.lifecycle_state = True, "kept", "kept"
        detail = {"message": "Marked as still required. It will not be recommended again until un-kept."}
    elif req.action == "snooze":
        days = req.snooze_days or 7
        row.snooze_until = now + timedelta(days=days)
        row.outcome, row.lifecycle_state = "snoozed", "snoozed"
        act.params = {"snooze_days": days}
        detail = {"message": f"Snoozed for {days} days, re-checked after {row.snooze_until:%Y-%m-%d}."}
    elif req.action == "clarify":
        act.params = {"owner": req.owner} if req.owner else {}
        row.lifecycle_state = "investigating"
        detail = {"message": "Recorded. Re-analysis queued; a new recommendation will follow.",
                  "reanalyse": True, "owner": req.owner}
    elif req.action == "flag_false_positive":
        row.lifecycle_state = "disputed"
        detail = {"message": "Flagged as a false positive and sent back for review."}
    elif req.action == "cancel":
        detail = {"message": "Approval cancelled. No change made."}
    elif req.action == "approve":
        detail = _approve(db, row, f, req, now)
        act.result = detail["result"]
    act.result_detail = detail
    db.add(act)
    record(db, req.actor, f"action_{req.action}", rid,
           {"role": req.role, "note": req.note, **{k: v for k, v in detail.items() if k != "policy"},
            **({"blocked_by": detail["policy"]["blocked_by"]} if "policy" in detail else {})},
           f.evidence_hash)
    db.commit()
    return {"action": req.action, **detail}


def _approve(db: Session, row: Resource, f: Finding, req: ActionRequest, now: datetime) -> dict:
    scope = get_scope(db)
    # 1. re-validate live state (J2: "resource changed since alert")
    adapter = next((a for a in build_adapters([("live_aws" if row.source == "live" else "demo")], now)), None)
    fresh = adapter.refresh(_row_resource(row)) if adapter else None
    unchanged = None if adapter is None else bool(fresh and fresh.state == row.state and fresh.tags == row.tags)
    # 2. approver authority: the identified owner, or a platform admin
    owner = str(f.owner.get("owner", ""))
    authorized = req.role == "platform_admin" or req.actor.lower() == owner.lower()
    # 3. full policy, fresh age
    st = ResourceState(res=fresh or _row_resource(row), adapter=adapter, row_id=row.id,
                       observed={**f.observed, "age_hours": ((now - row.created_at.replace(tzinfo=timezone.utc))
                                                             .total_seconds() / 3600) if row.created_at else None},
                       link=f.links, owner=f.owner)
    pol = evaluate_policy(policy_input(st, row, scope, now, human_approved=req.confirm,
                                       approver_authorized=authorized, state_unchanged=unchanged), "pre_action")
    plan = dry_run_plan(row)
    if not pol["allowed"]:
        reasons = [c["label"] + ": " + c["reason"] for c in pol["checks"] if not c["passed"]]
        return {"result": "blocked", "policy": pol, "plan": plan,
                "message": "BLOCKED by policy. Returned to review. " + " | ".join(reasons)}
    row.lifecycle_state = "approved_pending_phase3"
    phase = int(scope.get("rollout_phase", 2))
    return {"result": "approved_not_executed", "policy": pol, "plan": plan,
            "message": (f"Approved and recorded. Pilot phase {phase}: execution is disabled, nothing was changed. "
                        f"Planned call (not made): {plan}")}
