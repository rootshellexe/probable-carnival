from sqlalchemy.orm import Session

from app.models import AuditEvent


def record(db: Session, actor: str, kind: str, resource_id: str | None, detail: dict,
           evidence_hash: str = "") -> AuditEvent:
    ev = AuditEvent(actor=actor, kind=kind, resource_id=resource_id, detail=detail, evidence_hash=evidence_hash)
    db.add(ev)
    return ev
