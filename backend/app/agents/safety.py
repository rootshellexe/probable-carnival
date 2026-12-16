"""Safety & Remediation Agent (scan-time part): deterministic policy, routing,
the contextual notification text, and the audit record. No AI."""
from app.agents.base import Agent, AgentResult, ResourceState, ScanContext
from app.models import Resource
from app.schemas import claim
from app.services.policy import LIFECYCLE, PolicyInput, decide_outcome, evaluate_policy


def policy_input(st: ResourceState, res_row: Resource, scope: dict, now, **pre_action) -> PolicyInput:
    pr = st.link.get("pr") or {}
    snoozed = bool(res_row.snooze_until and res_row.snooze_until.replace(tzinfo=now.tzinfo) > now)
    return PolicyInput(
        tags=st.res.tags,
        age_hours=st.observed.get("age_hours"),
        linked_pr_state=pr.get("state"),
        active_workflow=bool(st.link.get("active_workflow")),
        dependency_uncertain=bool(st.link.get("dependency_uncertain")),
        snoozed=snoozed,
        kept=bool(res_row.exempt),
        owner_confidence=float(st.owner.get("confidence", 0.0)),
        min_age_hours=float(scope["min_age_hours"]),
        owner_threshold=float(scope["owner_confidence_threshold"]),
        protected_tag_keys=tuple(scope["protected_tag_keys"]),
        protected_env_values=tuple(v.lower() for v in scope["protected_env_values"]),
        **pre_action,
    )


def notification_text(st: ResourceState, outcome: str) -> str:
    o, link, owner = st.observed, st.link, st.owner
    what = {"ec2": "instance", "rds": "database", "ebs": "volume"}[o["type"]]
    pr = link.get("pr")
    cost = f"about ${o['monthly_cost_est']:.0f}/month (estimate, not billed data)"
    gaps = [m for m in st.assessment.get("missing_evidence", []) if "billing" not in m][:2]
    could_not = ("We could not confirm: " + "; ".join(gaps) + ". ") if gaps else ""
    if outcome == "candidate":
        head = f"The {what} '{o['name']}'"
        if pr:
            head += f" associated with PR {pr['ref']} is still {o['state']}. The PR is {pr['state']}"
            failed = [r for r in link.get("runs", []) if r.get("conclusion") == "failure"]
            head += (f" and the '{failed[0]['name']}' job failed." if failed else
                     " and its workflows have completed.")
        else:
            head += f" is still {o['state']} and looks unused."
        return (f"@{owner['owner']}: {head} Estimated cost is {cost}. {could_not}"
                "Please review before any remediation.")
    if outcome == "insufficient":
        return (f"@{owner['owner']}: We found the {what} '{o['name']}' ({cost}) but could not establish "
                f"its purpose or owner with enough confidence. {could_not}"
                "Please keep it, correct the owner, or ask for an investigation.")
    return ""


class SafetyAgent(Agent):
    name = "safety"
    title = "Safety & Remediation Agent"

    def execute(self, ctx: ScanContext, st: ResourceState | None) -> AgentResult:
        row = ctx.db.get(Resource, st.row_id)
        pi = policy_input(st, row, ctx.scope, ctx.now)
        pol = evaluate_policy(pi, "pre_review")
        outcome = decide_outcome(pol, st.assessment["verdict"], pi.owner_confidence,
                                 pi.owner_threshold, pi.snoozed, pi.kept)
        st.policy = pol
        st.outcome = outcome
        st.notification = notification_text(st, outcome)
        claims = [claim("OBSERVED" if c["passed"] else "INFERRED",
                        f"{'PASS' if c['passed'] else 'FAIL'} {c['label']}: {c['reason']}", "policy (pre_review)")
                  for c in pol["checks"]]
        claims.append(claim("INFERRED", f"Routed as '{outcome}' -> lifecycle '{LIFECYCLE[outcome]}'", "policy"))
        ai = st.assessment["verdict"]
        if ai == "likely_orphan" and outcome in ("excluded", "insufficient"):
            claims.append(claim("INFERRED", f"Policy overrode the AI verdict '{ai}'", "policy"))
        return AgentResult(summary=f"{outcome}" + (f" (blocked by {', '.join(pol['blocked_by'])})"
                                                   if pol["blocked_by"] else ""), claims=claims)
