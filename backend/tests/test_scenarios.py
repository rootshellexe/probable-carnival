"""The acceptance oracle: each demo scenario ends where the flow diagrams say."""
import pytest

from app.models import AgentRun, AuditEvent, Finding, Resource
from tests.conftest import rid

EXPECTED = {
    # native_id: (outcome, lifecycle, owner, link, blocked_by subset)
    "pr-42-db": ("candidate", "awaiting_review", "priya", "acme/api#42", set()),
    "i-demo57aa0001": ("excluded", "excluded", "sam", "acme/web#57", {"pr_not_open", "no_active_workflow"}),
    "staging-shared-db": ("insufficient", "investigating", "team:platform", None, {"not_shared"}),
    "orders-prod": ("excluded", "excluded", "team:orders", None, {"not_protected"}),
    "i-demo0b77dead": ("insufficient", "investigating", "platform-team", None, set()),
    "i-demo63bb0002": ("candidate", "awaiting_review", "rahul", "acme/api#63", set()),
    "pr-38-db": ("snoozed", "snoozed", "priya", "acme/api#38", {"not_snoozed"}),
    "vol-demo29cc0003": ("candidate", "awaiting_review", "sam", "acme/web#29", set()),
}


@pytest.mark.parametrize("native_id", list(EXPECTED))
def test_scenario(scanned, native_id):
    outcome, lifecycle, owner, link, blocked = EXPECTED[native_id]
    r = scanned.get(Resource, rid(native_id))
    f = scanned.query(Finding).filter(Finding.resource_id == r.id).one()
    assert r.outcome == outcome
    assert r.lifecycle_state == lifecycle
    assert f.owner["owner"] == owner
    assert ((f.links.get("pr") or {}).get("ref")) == link
    assert blocked <= set(f.policy["blocked_by"])


def test_misleading_tag_ai_overruled(scanned):
    f = scanned.query(Finding).filter(Finding.resource_id == rid("orders-prod")).one()
    assert f.assessment["verdict"] == "likely_orphan"  # stub is fooled on purpose
    assert f.outcome == "excluded"


def test_every_resource_has_five_agent_steps(scanned):
    for r in scanned.query(Resource):
        agents = [a.agent for a in scanned.query(AgentRun).filter(AgentRun.resource_id == r.id).order_by(AgentRun.seq)]
        assert agents == ["infra_monitoring", "workflow_intel", "ownership_intel", "reasoning", "safety"]


def test_claims_are_labelled(scanned):
    for a in scanned.query(AgentRun):
        for c in a.claims:
            assert c["label"] in ("OBSERVED", "INFERRED", "AI_ASSESSED")


def test_notifications_only_for_reviewable(scanned):
    for f in scanned.query(Finding):
        assert bool(f.notification) == (f.outcome in ("candidate", "insufficient"))


def test_rescan_is_stable_and_cached(scanned):
    from tests.conftest import do_scan
    n_audit = scanned.query(AuditEvent).filter(AuditEvent.kind == "recommendation").count()
    do_scan(scanned)
    assert scanned.query(AuditEvent).filter(AuditEvent.kind == "recommendation").count() == n_audit
    reasoning = scanned.query(AgentRun).filter(AgentRun.agent == "reasoning", AgentRun.scan_id == 2).all()
    assert all("(cached)" in a.claims[0]["source"] for a in reasoning)
