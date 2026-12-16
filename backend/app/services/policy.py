"""Deterministic policy engine. Pure function, no I/O, no AI input.

pre_review  runs after every scan: hard exclusions and uncertainty only.
pre_action  runs when someone clicks Approve: everything, plus owner
            confidence, fresh state, approver authority and the approval.

PolicyInput deliberately has no AI fields: an AI verdict can never unblock."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PolicyInput:
    tags: dict
    age_hours: float | None
    linked_pr_state: str | None  # open | merged | closed | None
    active_workflow: bool
    dependency_uncertain: bool
    snoozed: bool
    kept: bool
    owner_confidence: float
    min_age_hours: float
    owner_threshold: float
    protected_tag_keys: tuple[str, ...]
    protected_env_values: tuple[str, ...]
    # pre_action only
    human_approved: bool = False
    approver_authorized: bool = False
    state_unchanged: bool | None = None


def _check(cid, label, kind, passed, reason):
    return {"id": cid, "label": label, "kind": kind, "passed": bool(passed), "reason": reason}


def evaluate_policy(i: PolicyInput, stage: str) -> dict:
    assert stage in ("pre_review", "pre_action")
    env = str(i.tags.get("env", i.tags.get("environment", ""))).lower()
    prot_tags = [k for k in i.protected_tag_keys
                 if str(i.tags.get(k, "")).lower() not in ("", "false", "no", "0")]
    checks = [
        _check("not_protected", "Not production or protected", "exclusion",
               env not in i.protected_env_values and not prot_tags,
               f"env={env}" if env in i.protected_env_values else
               (f"protected tag: {', '.join(prot_tags)}" if prot_tags else "no protection markers")),
        _check("min_age", f"Older than {i.min_age_hours:g}h", "exclusion",
               i.age_hours is not None and i.age_hours >= i.min_age_hours,
               "age unknown" if i.age_hours is None else f"age {i.age_hours:.0f}h"),
        _check("pr_not_open", "Linked PR is not open", "exclusion",
               i.linked_pr_state != "open",
               f"linked PR is {i.linked_pr_state}" if i.linked_pr_state else "no linked PR"),
        _check("no_active_workflow", "No active CI workflow", "exclusion",
               not i.active_workflow, "a linked workflow is running" if i.active_workflow else "none running"),
        _check("not_shared", "No shared or uncertain dependency", "uncertainty",
               not i.dependency_uncertain,
               "used by more than one repository" if i.dependency_uncertain else "single owner context"),
        _check("not_snoozed", "Not snoozed", "state", not i.snoozed, "snoozed" if i.snoozed else "ok"),
        _check("not_kept", "Not marked keep", "state", not i.kept, "marked keep" if i.kept else "ok"),
    ]
    if stage == "pre_action":
        checks += [
            _check("owner_identified", f"Owner confidence >= {i.owner_threshold:g}", "uncertainty",
                   i.owner_confidence >= i.owner_threshold, f"owner confidence {i.owner_confidence:.2f}"),
            _check("state_unchanged", "Resource unchanged since the alert", "gate",
                   i.state_unchanged is True,
                   {True: "re-validated", False: "resource changed or disappeared",
                    None: "could not re-validate"}[i.state_unchanged]),
            _check("approver_authorized", "Approver is authorised", "gate",
                   i.approver_authorized, "ok" if i.approver_authorized else
                   "approver must be the owner or a platform admin"),
            _check("human_approved", "Explicit human approval", "gate",
                   i.human_approved, "approved" if i.human_approved else "not confirmed"),
        ]
    failed = [c for c in checks if not c["passed"]]
    return {
        "stage": stage,
        "allowed": not failed,
        "checks": checks,
        "blocked_by": [c["id"] for c in failed],
        "exclusions": [c["id"] for c in failed if c["kind"] == "exclusion"],
        "uncertainties": [c["id"] for c in failed if c["kind"] == "uncertainty"],
    }


def decide_outcome(policy: dict, verdict: str, owner_confidence: float, owner_threshold: float,
                   snoozed: bool, kept: bool) -> str:
    """Deterministic routing after reasoning. The AI verdict can only move a
    resource that policy already allows between candidate / insufficient /
    active. It can never move an excluded resource."""
    if kept:
        return "kept"
    if snoozed:
        return "snoozed"
    if policy["exclusions"]:
        return "excluded"
    if policy["uncertainties"] or verdict == "insufficient_evidence" or owner_confidence < owner_threshold:
        return "insufficient"
    if verdict == "likely_orphan":
        return "candidate"
    return "active"


LIFECYCLE = {
    "candidate": "awaiting_review",
    "excluded": "excluded",
    "insufficient": "investigating",
    "active": "in_use",
    "kept": "kept",
    "snoozed": "snoozed",
}
