"""Ownership Intelligence Agent: likely owner with confidence and stated
uncertainty. Deterministic trust order; reviewer corrections always win."""
from app.agents.base import Agent, AgentResult, ResourceState, ScanContext
from app.models import ReviewAction
from app.schemas import claim
from app.services.ownership import resolve_owner


class OwnershipIntelAgent(Agent):
    name = "ownership_intel"
    title = "Ownership Intelligence Agent"

    def execute(self, ctx: ScanContext, st: ResourceState | None) -> AgentResult:
        claims, missing = [], []
        c = st.adapter.creator(st.res)
        if c.value:
            claims.append(claim("OBSERVED", f"Created by {c.value['user']}",
                                "SIMULATED audit trail" if st.res.source == "demo" else "CloudTrail"))
        else:
            missing.append(c.missing)

        pr = None
        if st.link.get("pr"):
            p = st.link["pr"]
            pr = {"repo": p["repo"], "number": p["number"], "author": p["author"]}
        repo = next((x for x in ctx.work["repos"] if x["full_name"] == st.link.get("repo")), None)

        corr = (ctx.db.query(ReviewAction)
                .filter(ReviewAction.resource_id == st.row_id, ReviewAction.action == "clarify")
                .order_by(ReviewAction.id.desc()).all())
        correction = next((a.params.get("owner") for a in corr if a.params.get("owner")), None)

        o = resolve_owner(st.res.tags, c.value, pr, repo, correction)
        label = "OBSERVED" if o["source"] in ("user_correction", "owner_tag", "team_tag") else "INFERRED"
        claims.append(claim(label, f"Likely owner: {o['owner']} ({o['detail']}, confidence {o['confidence']})",
                            o["source"]))
        for cf in o["conflicts"]:
            claims.append(claim("INFERRED", cf, "ownership"))
        if o["uncertainty"]:
            missing.append(o["uncertainty"])
        st.owner = {**o, "creator": c.value}
        st.missing += missing
        return AgentResult(summary=f"{o['owner']} ({o['source']}, {o['confidence']})",
                           claims=claims, missing=missing)
