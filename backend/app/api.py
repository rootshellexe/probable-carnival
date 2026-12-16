from __future__ import annotations

import csv
import io
import threading
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agents.pipeline import ScanInProgress, create_scan, run_scan
from app.config import get_settings
from app.db import get_db
from app.integrations.aws import LiveAwsAdapter
from app.llm.client import get_llm
from app.models import AgentRun, AuditEvent, Finding, Resource, ReviewAction, ScanRun
from app.schemas import ActionRequest, ScopeUpdate
from app.scope import get_scope, update_scope
from app.services.actions import ActionError, apply_action, latest_finding

router = APIRouter(prefix="/api")


def start_scan(db: Session, trigger="manual", only=None) -> ScanRun:
    scan = create_scan(db, trigger, only)
    threading.Thread(target=run_scan, args=(scan.id,), daemon=True).start()
    return scan


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/status")
def status(db: Session = Depends(get_db)):
    s, llm, scope = get_settings(), get_llm(), get_scope(db)
    return {
        "sources": scope["data_sources"], "regions": s.regions,
        "aws_configured": bool(s.aws_access_key_id),
        "github": "live" if s.repos else "demo",
        "llm": {"provider": llm.name, "model": llm.model},
        "rollout_phase": scope["rollout_phase"],
        "execution_enabled": False,
    }


_probe_cache: dict = {}


@router.get("/setup/probe")
def probe(refresh: bool = False):
    s = get_settings()
    if not s.aws_access_key_id:
        aws = {"configured": False}
    elif not refresh and _probe_cache.get("t", 0) > time.time() - 300:
        aws = _probe_cache["aws"]
    else:
        aws = {"configured": True, **LiveAwsAdapter(s.regions, s.aws_access_key_id, s.aws_secret_access_key).probe()}
        _probe_cache.update(t=time.time(), aws=aws)
    llm = get_llm()
    return {
        "aws": aws,
        "github": {"mode": "live" if s.repos else "demo", "repos": s.repos, "token": bool(s.github_token)},
        "llm": {"provider": llm.name, "model": llm.model,
                "note": None if llm.name == "gemini" else "No GEMINI_API_KEY: using the offline rule-based stand-in."},
    }


@router.get("/scope")
def read_scope(db: Session = Depends(get_db)):
    return get_scope(db)


@router.put("/scope")
def write_scope(body: ScopeUpdate, db: Session = Depends(get_db)):
    from app.services.audit import record
    changes = body.model_dump(exclude_none=True)
    out = update_scope(db, changes)
    record(db, "setup", "scope_changed", None, changes)
    db.commit()
    return out


# ---- scans -------------------------------------------------------------
def _scan(s: ScanRun) -> dict:
    return {"id": s.id, "status": s.status, "trigger": s.trigger, "step": s.step, "progress": s.progress,
            "sources": s.sources, "warnings": s.warnings, "summary": s.summary, "error": s.error,
            "started_at": s.started_at, "finished_at": s.finished_at}


@router.post("/scans", status_code=202)
def post_scan(db: Session = Depends(get_db)):
    try:
        return _scan(start_scan(db))
    except ScanInProgress as e:
        raise HTTPException(409, str(e)) from e


@router.get("/scans")
def list_scans(db: Session = Depends(get_db)):
    return [_scan(s) for s in db.query(ScanRun).order_by(ScanRun.id.desc()).limit(30)]


@router.get("/scans/{sid}")
def get_scan(sid: int, db: Session = Depends(get_db)):
    s = db.get(ScanRun, sid)
    if not s:
        raise HTTPException(404)
    return _scan(s)


# ---- resources -----------------------------------------------------------
def _summary(r: Resource, f: Finding | None) -> dict:
    return {
        "id": r.id, "source": r.source, "region": r.region, "type": r.rtype, "native_id": r.native_id,
        "name": r.name, "state": r.state, "size": r.size, "tags": r.tags, "created_at": r.created_at,
        "monthly_cost_est": r.monthly_cost_est, "outcome": r.outcome, "lifecycle_state": r.lifecycle_state,
        "snooze_until": r.snooze_until, "exempt": r.exempt, "gone": r.gone,
        "owner": f.owner.get("owner") if f else None,
        "owner_confidence": f.owner.get("confidence") if f else None,
        "verdict": f.assessment.get("verdict") if f else None,
        "ai_confidence": f.assessment.get("confidence") if f else None,
        "link": (f.links.get("pr") or {}).get("ref") or f.links.get("repo") if f else None,
        "link_status": f.links.get("status") if f else None,
        "blocked_by": f.policy.get("blocked_by", []) if f else [],
        "scenario": (f.observed.get("scenario") if f else "") or "",
        "notification": f.notification if f else "",
    }


@router.get("/resources")
def list_resources(db: Session = Depends(get_db)):
    out = []
    for r in db.query(Resource).filter(Resource.gone.is_(False)).order_by(Resource.source.desc(), Resource.name):
        out.append(_summary(r, latest_finding(db, r.id)))
    return out


@router.get("/resources/{rid}")
def get_resource(rid: str, db: Session = Depends(get_db)):
    r = db.get(Resource, rid)
    if not r:
        raise HTTPException(404)
    f = latest_finding(db, rid)
    trace = []
    if f:
        trace = [
            {"agent": a.agent, "seq": a.seq, "status": a.status, "summary": a.summary, "claims": a.claims,
             "resource_level": a.resource_id is not None,
             "missing": a.missing, "duration_ms": a.duration_ms}
            for a in db.query(AgentRun).filter(AgentRun.scan_id == f.scan_id,
                                               (AgentRun.resource_id == rid) | (AgentRun.resource_id.is_(None)))
            .order_by(AgentRun.seq)
        ]
    actions = [{"id": a.id, "action": a.action, "actor": a.actor, "role": a.role, "note": a.note,
                "params": a.params, "result": a.result, "detail": a.result_detail, "at": a.created_at}
               for a in db.query(ReviewAction).filter(ReviewAction.resource_id == rid).order_by(ReviewAction.id.desc())]
    history = [{"scan_id": x.scan_id, "outcome": x.outcome, "verdict": x.assessment.get("verdict"), "at": x.created_at}
               for x in db.query(Finding).filter(Finding.resource_id == rid).order_by(Finding.id.desc()).limit(10)]
    return {
        "resource": _summary(r, f),
        "finding": None if not f else {
            "scan_id": f.scan_id, "observed": f.observed, "links": f.links, "owner": f.owner,
            "assessment": f.assessment, "policy": f.policy, "outcome": f.outcome,
            "notification": f.notification, "evidence_hash": f.evidence_hash, "created_at": f.created_at,
        },
        "trace": trace, "actions": actions, "history": history,
    }


@router.post("/resources/{rid}/actions")
def post_action(rid: str, req: ActionRequest, db: Session = Depends(get_db)):
    try:
        out = apply_action(db, rid, req)
    except ActionError as e:
        raise HTTPException(400, str(e)) from e
    if out.get("reanalyse"):
        try:
            out["scan_id"] = start_scan(db, "re-analysis", [rid]).id
        except ScanInProgress:
            out["message"] += " (A scan is running; the change applies on the next scan.)"
    return out


# ---- audit & reports -----------------------------------------------------
@router.get("/audit")
def audit(kind: str | None = None, resource: str | None = None, actor: str | None = None,
          limit: int = 300, db: Session = Depends(get_db)):
    q = db.query(AuditEvent)
    if kind:
        q = q.filter(AuditEvent.kind == kind)
    if resource:
        q = q.filter(AuditEvent.resource_id == resource)
    if actor:
        q = q.filter(AuditEvent.actor == actor)
    return [{"id": e.id, "ts": e.ts, "actor": e.actor, "kind": e.kind, "resource_id": e.resource_id,
             "detail": e.detail, "evidence_hash": e.evidence_hash}
            for e in q.order_by(AuditEvent.id.desc()).limit(min(limit, 1000))]


def _report(db: Session) -> dict:
    rows = list_resources(db)
    by_outcome: dict[str, int] = {}
    for r in rows:
        by_outcome[r["outcome"]] = by_outcome.get(r["outcome"], 0) + 1
    acts = db.query(ReviewAction).all()
    count = lambda name, result=None: sum(1 for a in acts if a.action == name and (result is None or a.result == result))  # noqa: E731
    decided = count("approve", "approved_not_executed") + count("keep") + count("flag_false_positive")
    return {
        "totals": {
            "resources": len(rows),
            "live": sum(1 for r in rows if r["source"] == "live"),
            "demo": sum(1 for r in rows if r["source"] == "demo"),
            "by_outcome": by_outcome,
            "candidate_cost_est": round(sum(r["monthly_cost_est"] for r in rows if r["outcome"] == "candidate"), 2),
            "all_cost_est": round(sum(r["monthly_cost_est"] for r in rows), 2),
            "verified_cost": None,
            "verified_note": "Billing data not connected (Cost Explorer access denied): estimates only.",
        },
        "decisions": {
            "approved": count("approve", "approved_not_executed"), "blocked": count("approve", "blocked"),
            "kept": count("keep"), "snoozed": count("snooze"), "clarified": count("clarify"),
            "false_positives": count("flag_false_positive"),
            "acceptance_rate": round(count("approve", "approved_not_executed") / decided, 2) if decided else None,
        },
        "rows": rows,
    }


@router.get("/reports")
def reports(db: Session = Depends(get_db)):
    return _report(db)


@router.get("/reports.csv")
def reports_csv(db: Session = Depends(get_db)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["source", "type", "id", "name", "outcome", "lifecycle", "owner", "owner_confidence",
                "ai_verdict", "link", "est_monthly_usd", "verified_monthly_usd", "blocked_by"])
    for r in _report(db)["rows"]:
        w.writerow([r["source"], r["type"], r["native_id"], r["name"], r["outcome"], r["lifecycle_state"],
                    r["owner"], r["owner_confidence"], r["verdict"], r["link"], r["monthly_cost_est"],
                    "n/a (estimate only)", ";".join(r["blocked_by"])])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=cloudreaper-report.csv"})
