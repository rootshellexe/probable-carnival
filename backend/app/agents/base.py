from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.integrations.aws import CloudAdapter, CloudResource
from app.models import AgentRun, ScanRun


@dataclass
class ResourceState:
    res: CloudResource
    adapter: CloudAdapter
    row_id: str
    observed: dict = field(default_factory=dict)
    link: dict = field(default_factory=dict)
    owner: dict = field(default_factory=dict)
    assessment: dict = field(default_factory=dict)
    policy: dict = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    outcome: str = "pending"
    notification: str = ""


@dataclass
class ScanContext:
    db: Session
    scan: ScanRun
    scope: dict
    now: datetime
    adapters: list[CloudAdapter]
    work: dict
    llm: object
    only: set[str] | None = None  # resource ids for a re-analysis
    states: dict[str, ResourceState] = field(default_factory=dict)
    seq: int = 0


@dataclass
class AgentResult:
    summary: str
    claims: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    status: str = "ok"


class Agent:
    name = "agent"
    title = "Agent"

    def run(self, ctx: ScanContext, st: ResourceState | None = None) -> AgentResult:
        t0 = time.perf_counter()
        try:
            result = self.execute(ctx, st)
        except Exception as e:  # noqa: BLE001  record the failure in the trace, then re-raise
            result = AgentResult(summary=f"failed: {type(e).__name__}: {e}", status="error")
            self._record(ctx, st, result, t0)
            raise
        self._record(ctx, st, result, t0)
        return result

    def _record(self, ctx, st, result, t0):
        ctx.seq += 1
        ctx.db.add(AgentRun(
            scan_id=ctx.scan.id, resource_id=st.row_id if st else None, agent=self.name, seq=ctx.seq,
            status=result.status, summary=result.summary, claims=result.claims, missing=result.missing,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        ))

    def execute(self, ctx: ScanContext, st: ResourceState | None) -> AgentResult:
        raise NotImplementedError


def hours_between(a: datetime | None, b: datetime) -> float | None:
    if a is None:
        return None
    return (b - a).total_seconds() / 3600


def age_text(h: float | None) -> str:
    if h is None:
        return "unknown"
    return f"{int(h)}h" if h < 48 else f"{int(h // 24)}d"
