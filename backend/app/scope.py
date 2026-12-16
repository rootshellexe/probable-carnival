"""Scope, exclusions and policy thresholds. Defaults come from .env; the
Setup page can change them and they are kept in the settings table."""
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Setting

DEFAULTS = {
    "resource_types": ["ec2", "rds", "ebs"],
    "protected_tag_keys": ["protected", "do-not-delete"],
    "protected_env_values": ["prod", "production"],
}


def get_scope(db: Session) -> dict:
    s = get_settings()
    scope = {
        **DEFAULTS,
        "min_age_hours": s.min_age_hours,
        "owner_confidence_threshold": s.owner_confidence_threshold,
        "data_sources": s.sources,
        "regions": s.regions,
        "rollout_phase": s.rollout_phase,
    }
    for row in db.query(Setting).all():
        scope[row.key] = row.value
    return scope


def update_scope(db: Session, changes: dict) -> dict:
    for k, v in changes.items():
        if v is None:
            continue
        row = db.get(Setting, k)
        if row:
            row.value = v
        else:
            db.add(Setting(key=k, value=v))
    db.commit()
    return get_scope(db)
