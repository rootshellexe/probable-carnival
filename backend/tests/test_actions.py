from app.models import AuditEvent, Finding, Resource
from app.schemas import ActionRequest
from app.services.actions import apply_action
from tests.conftest import NOW, do_scan, rid


def act(db, native_id, **kw):
    return apply_action(db, rid(native_id), ActionRequest(**kw), now=NOW)


def test_owner_approves_candidate_recorded_not_executed(scanned):
    out = act(scanned, "pr-42-db", action="approve", actor="priya", role="developer", confirm=True)
    assert out["result"] == "approved_not_executed"
    assert "rds:DeleteDBInstance" in out["plan"] and "nothing was changed" in out["message"]
    assert scanned.get(Resource, rid("pr-42-db")).lifecycle_state == "approved_pending_phase3"


def test_without_confirm_is_blocked(scanned):
    out = act(scanned, "pr-42-db", action="approve", actor="priya", role="developer")
    assert out["result"] == "blocked" and "human_approved" in out["policy"]["blocked_by"]


def test_non_owner_developer_cannot_approve(scanned):
    out = act(scanned, "pr-42-db", action="approve", actor="mallory", role="developer", confirm=True)
    assert "approver_authorized" in out["policy"]["blocked_by"]


def test_platform_admin_cannot_approve_prod(scanned):
    out = act(scanned, "orders-prod", action="approve", actor="lead", role="platform_admin", confirm=True)
    assert out["result"] == "blocked" and "not_protected" in out["policy"]["blocked_by"]


def test_unknown_owner_blocked_at_pre_action(scanned):
    out = act(scanned, "i-demo0b77dead", action="approve", actor="lead", role="platform_admin", confirm=True)
    assert "owner_identified" in out["policy"]["blocked_by"]


def test_keep_and_snooze(scanned):
    act(scanned, "i-demo63bb0002", action="keep", actor="rahul")
    act(scanned, "vol-demo29cc0003", action="snooze", actor="sam", snooze_days=3)
    do_scan(scanned)
    assert scanned.get(Resource, rid("i-demo63bb0002")).outcome == "kept"
    assert scanned.get(Resource, rid("vol-demo29cc0003")).outcome == "snoozed"


def test_owner_correction_survives_rescan(scanned):
    out = act(scanned, "i-demo0b77dead", action="clarify", actor="lead", role="platform_admin", owner="dana")
    assert out["reanalyse"]
    do_scan(scanned, only=[rid("i-demo0b77dead")])
    f = (scanned.query(Finding).filter(Finding.resource_id == rid("i-demo0b77dead"))
         .order_by(Finding.id.desc()).first())
    assert f.owner["owner"] == "dana" and f.owner["confidence"] == 1.0


def test_every_action_is_audited(scanned):
    act(scanned, "pr-42-db", action="flag_false_positive", actor="priya", note="still used by reporting")
    ev = scanned.query(AuditEvent).filter(AuditEvent.kind == "action_flag_false_positive").one()
    assert ev.actor == "priya" and ev.evidence_hash
