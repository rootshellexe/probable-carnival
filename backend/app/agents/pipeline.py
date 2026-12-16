"""Orchestrator: plain Python, one scan at a time, results committed per
resource so the UI can show partial results while the scan runs."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone

from app.agents.base import ResourceState, ScanContext
from app.agents.infra_monitoring import InfraMonitoringAgent
from app.agents.ownership_intel import OwnershipIntelAgent
from app.agents.reasoning import ReasoningAgent
from app.agents.safety import SafetyAgent
from app.agents.workflow_intel import WorkflowIntelAgent
from app.config import get_settings
from app.db import SessionLocal
from app.integrations.aws import DemoCloudAdapter, LiveAwsAdapter
from app.integrations.github import demo_workdata, live_workdata, merge
from app.llm.client import get_llm
from app.models import AgentRun, Finding, Resource, ReviewAction, ScanRun
from app.schemas import claim
from app.scope import get_scope
from app.services.audit import record
from app.services.policy import LIFECYCLE

log = logging.getLogger("cloudreaper.pipeline")
_lock = threading.Lock()

INFRA = InfraMonitoringAgent()
AGENTS = [INFRA, WorkflowIntelAgent(), OwnershipIntelAgent(), ReasoningAgent(), SafetyAgent()]


class ScanInProgress(RuntimeError):
    pass


def build_adapters(sources: list[str], now: datetime):
    s = get_settings()
    adapters = []
    if "live_aws" in sources:
        adapters.append(LiveAwsAdapter(s.regions, s.aws_access_key_id, s.aws_secret_access_key))
    if "demo" in sources:
        adapters.append(DemoCloudAdapter(now))
    return adapters


def build_workdata(sources: list[str], now: datetime) -> dict:
    s = get_settings()
    parts = []
    if "demo" in sources:
        parts.append(demo_workdata(now))
    if s.repos:
        parts.append(live_workdata(s.github_token, s.repos))
    return merge(*parts)


def create_scan(db, trigger: str = "manual", only: list[str] | None = None) -> ScanRun:
    if db.query(ScanRun).filter(ScanRun.status.in_(("queued", "running"))).count():
        raise ScanInProgress("a scan is already running")
    scan = ScanRun(status="queued", trigger=trigger, summary={"only": only} if only else {})
    db.add(scan)
    db.commit()
    return scan


def run_scan(scan_id: int, adapters=None, work=None, llm=None, now: datetime | None = None) -> None:
    if not _lock.acquire(blocking=False):
        return
    db = SessionLocal()
    try:
        scan = db.get(ScanRun, scan_id)
        now = now or datetime.now(timezone.utc)
        scope = get_scope(db)
        only = set(scan.summary.get("only") or []) or None
        scan.status, scan.step, scan.progress, scan.started_at = "running", "Discovering resources", 2, now
        scan.sources = scope["data_sources"]
        db.commit()

        adapters = adapters if adapters is not None else build_adapters(scope["data_sources"], now)
        work = work if work is not None else build_workdata(scope["data_sources"], now)
        ctx = ScanContext(db=db, scan=scan, scope=scope, now=now, adapters=adapters, work=work,
                          llm=llm or get_llm(), only=only)

        found, warnings = INFRA.discover(ctx)
        warnings += work.get("warnings", [])
        scan.warnings = warnings
        ctx.seq += 1
        db.add(AgentRun(scan_id=scan.id, agent=INFRA.name, seq=ctx.seq,
                        summary=f"Discovered {len(found)} resources in scope",
                        claims=[claim("OBSERVED", f"{len(found)} resources ({', '.join(scope['resource_types'])}) "
                                      f"from {', '.join(a.source for a in adapters)}", "discovery")],
                        missing=warnings))
        rows = _upsert_resources(ctx, found)
        _apply_seeded_actions(ctx, adapters)
        db.commit()

        targets = [st for st in rows if not only or st.row_id in only]
        for n, st in enumerate(targets, 1):
            scan.step = f"Analysing {st.res.name} ({n}/{len(targets)})"
            scan.progress = 5 + int(90 * (n - 1) / max(len(targets), 1))
            db.commit()
            _analyse(ctx, st)
            db.commit()

        if not only:
            seen = {st.row_id for st in rows}
            for r in db.query(Resource).filter(Resource.source.in_([a.source for a in adapters])):
                if r.id not in seen and not r.gone:
                    r.gone = True
                    r.lifecycle_state = "gone"
                    record(db, "cloudreaper", "resource_gone", r.id, {"scan": scan.id})

        outcomes: dict[str, int] = {}
        for st in targets:
            outcomes[st.outcome] = outcomes.get(st.outcome, 0) + 1
        scan.summary = {**scan.summary, "resources": len(targets), "outcomes": outcomes,
                        "llm": f"{ctx.llm.name}:{ctx.llm.model}"}
        scan.status, scan.step, scan.progress = "done", "Complete", 100
        scan.finished_at = datetime.now(timezone.utc)
        record(db, "cloudreaper", "scan_completed", None, {"scan": scan.id, **scan.summary})
        db.commit()
    except Exception as e:  # noqa: BLE001
        log.exception("scan failed")
        db.rollback()
        scan = db.get(ScanRun, scan_id)
        scan.status, scan.error = "failed", f"{type(e).__name__}: {e}"
        scan.finished_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()
        _lock.release()


def _upsert_resources(ctx: ScanContext, found) -> list[ResourceState]:
    out = []
    for res, ad in found:
        row = ctx.db.get(Resource, res.key)
        if row is None:
            row = Resource(id=res.key, source=res.source, provider="aws", region=res.region, rtype=res.rtype,
                           native_id=res.native_id, name=res.name, state=res.state)
            ctx.db.add(row)
            record(ctx.db, "cloudreaper", "resource_discovered", res.key, {"name": res.name, "source": res.source})
        row.name, row.state, row.size, row.tags = res.name, res.state, res.size, res.tags
        row.created_at, row.last_seen_scan, row.gone = res.created_at, ctx.scan.id, False
        out.append(ResourceState(res=res, adapter=ad, row_id=res.key))
    ctx.db.flush()
    return out


def _apply_seeded_actions(ctx: ScanContext, adapters):
    for ad in adapters:
        if not isinstance(ad, DemoCloudAdapter):
            continue
        for a in ad.seeded_actions():
            rid = next((r.id for r in ctx.db.query(Resource).filter(Resource.source == "demo",
                                                                     Resource.native_id == a["native_id"])), None)
            if not rid or ctx.db.query(ReviewAction).filter(ReviewAction.resource_id == rid).count():
                continue
            row = ctx.db.get(Resource, rid)
            row.snooze_until = ctx.now + timedelta(days=a["snooze_days"])
            ctx.db.add(ReviewAction(resource_id=rid, action=a["action"], actor=a["actor"], role=a["role"],
                                    note=a["note"], params={"snooze_days": a["snooze_days"]}))
            record(ctx.db, a["actor"], "action_snooze", rid, {"note": a["note"], "seeded": True})


def _analyse(ctx: ScanContext, st: ResourceState):
    for agent in AGENTS:
        agent.run(ctx, st)
    row = ctx.db.get(Resource, st.row_id)
    prev = (ctx.db.query(Finding).filter(Finding.resource_id == st.row_id)
            .order_by(Finding.id.desc()).first())
    f = Finding(scan_id=ctx.scan.id, resource_id=st.row_id, observed=st.observed, links=st.link,
                owner=st.owner, assessment=st.assessment, policy=st.policy, outcome=st.outcome,
                notification=st.notification, evidence_hash=st.assessment.get("evidence_hash", ""))
    ctx.db.add(f)
    row.outcome = st.outcome
    row.monthly_cost_est = st.observed["monthly_cost_est"]
    if row.lifecycle_state not in ("approved_pending_phase3",) or st.outcome in ("excluded", "kept", "snoozed"):
        row.lifecycle_state = LIFECYCLE[st.outcome]
    if prev is None or prev.outcome != st.outcome:
        record(ctx.db, "safety_agent", "recommendation", st.row_id,
               {"outcome": st.outcome, "verdict": st.assessment["verdict"],
                "blocked_by": st.policy["blocked_by"], "owner": st.owner["owner"],
                "notified": bool(st.notification) and st.outcome in ("candidate", "insufficient")},
               st.assessment.get("evidence_hash", ""))
