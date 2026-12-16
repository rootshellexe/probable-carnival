import dataclasses

from app.services.policy import PolicyInput, decide_outcome, evaluate_policy

BASE = dict(tags={}, age_hours=100, linked_pr_state="merged", active_workflow=False, dependency_uncertain=False,
            snoozed=False, kept=False, owner_confidence=0.9, min_age_hours=24, owner_threshold=0.6,
            protected_tag_keys=("protected",), protected_env_values=("prod", "production"))


def ev(stage="pre_review", **kw):
    return evaluate_policy(PolicyInput(**{**BASE, **kw}), stage)


def test_clean_resource_passes_pre_review():
    assert ev()["allowed"]


def test_each_exclusion():
    assert "not_protected" in ev(tags={"env": "prod"})["exclusions"]
    assert "not_protected" in ev(tags={"protected": "true"})["exclusions"]
    assert ev(tags={"protected": "false"})["allowed"]
    assert "min_age" in ev(age_hours=3)["exclusions"]
    assert "min_age" in ev(age_hours=None)["exclusions"]
    assert "pr_not_open" in ev(linked_pr_state="open")["exclusions"]
    assert "no_active_workflow" in ev(active_workflow=True)["exclusions"]


def test_uncertainty_and_state():
    assert ev(dependency_uncertain=True)["uncertainties"] == ["not_shared"]
    assert "not_snoozed" in ev(snoozed=True)["blocked_by"]
    assert "not_kept" in ev(kept=True)["blocked_by"]


def test_pre_review_ignores_owner_and_approval():
    assert ev(owner_confidence=0.1)["allowed"]


def test_pre_action_requires_everything():
    r = ev("pre_action")
    assert set(r["blocked_by"]) == {"state_unchanged", "approver_authorized", "human_approved"}
    ok = ev("pre_action", human_approved=True, approver_authorized=True, state_unchanged=True)
    assert ok["allowed"]
    assert "owner_identified" in ev("pre_action", owner_confidence=0.2, human_approved=True,
                                    approver_authorized=True, state_unchanged=True)["blocked_by"]
    assert "state_unchanged" in ev("pre_action", human_approved=True, approver_authorized=True,
                                   state_unchanged=False)["blocked_by"]


def test_policy_input_has_no_ai_fields():
    names = {f.name for f in dataclasses.fields(PolicyInput)}
    assert not names & {"verdict", "confidence", "ai_confidence", "rationale", "assessment"}


def test_ai_cannot_unblock_excluded():
    pol = ev(tags={"env": "prod"})
    assert decide_outcome(pol, "likely_orphan", 0.95, 0.6, False, False) == "excluded"


def test_routing():
    pol = ev()
    assert decide_outcome(pol, "likely_orphan", 0.9, 0.6, False, False) == "candidate"
    assert decide_outcome(pol, "likely_orphan", 0.2, 0.6, False, False) == "insufficient"
    assert decide_outcome(pol, "insufficient_evidence", 0.9, 0.6, False, False) == "insufficient"
    assert decide_outcome(pol, "still_needed", 0.9, 0.6, False, False) == "active"
    assert decide_outcome(ev(dependency_uncertain=True), "likely_orphan", 0.9, 0.6, False, False) == "insufficient"
