"""AI Decision & Reasoning Agent: combines the evidence, finds conflicts and
gaps, and explains. Its output is advice, labelled AI_ASSESSED; policy and
routing never read it as permission."""
from app.agents.base import Agent, AgentResult, ResourceState, ScanContext, age_text
from app.llm.client import call_validated, evidence_hash
from app.llm.prompts import REASONING_SYSTEM, reasoning_prompt
from app.models import LLMCache
from app.schemas import ReasoningOutput, claim


def build_evidence(st: ResourceState) -> dict:
    """Only what the model needs; no credentials, no account ids."""
    o = st.observed
    return {
        "resource": {"type": o["type"], "name": o["name"], "state": o["state"], "size": o["size"],
                     "age": age_text(o["age_hours"]), "tags": o["tags"],
                     "data": "simulated" if o["source"] == "demo" else "live"},
        "utilization": o["utilization"],
        "estimated_monthly_cost_usd": o["monthly_cost_est"],
        "workflow_link": {k: st.link.get(k) for k in
                          ("status", "score", "repo", "signals", "pr", "runs", "ambiguous",
                           "dependency_uncertain", "repos", "active_workflow", "candidates")},
        "owner": {k: st.owner.get(k) for k in ("owner", "source", "confidence", "conflicts", "uncertainty")},
        "missing_evidence": sorted(set(st.missing)),
    }


class ReasoningAgent(Agent):
    name = "reasoning"
    title = "AI Decision & Reasoning Agent"

    def execute(self, ctx: ScanContext, st: ResourceState | None) -> AgentResult:
        evidence = build_evidence(st)
        key = evidence_hash({"m": ctx.llm.model, "e": evidence})
        cached = ctx.db.get(LLMCache, key)
        if cached:
            out = ReasoningOutput.model_validate(cached.response)
            meta = {"provider": ctx.llm.name, "model": ctx.llm.model, "cached": True, "fallback": False}
        else:
            out, meta = call_validated(ctx.llm, REASONING_SYSTEM, reasoning_prompt(evidence))
            meta["cached"] = False
            if not meta["fallback"]:
                ctx.db.add(LLMCache(key=key, model=ctx.llm.model, response=out.model_dump()))
        st.assessment = {**out.model_dump(), "meta": meta, "evidence_hash": key}
        src = f"{meta['provider']}:{meta['model']}" + (" (cached)" if meta.get("cached") else "")
        claims = [claim("AI_ASSESSED", f"Verdict: {out.verdict} (confidence {out.confidence:.2f}, uncalibrated)", src),
                  claim("AI_ASSESSED", out.rationale, src)]
        claims += [claim("AI_ASSESSED", f"Conflict: {c}", src) for c in out.conflicts]
        status = "fallback" if meta["fallback"] else "ok"
        summary = f"{out.verdict} ({out.confidence:.2f}) -> {out.next_step}"
        if meta["fallback"]:
            summary += f" [fallback: {meta.get('error')}]"
        return AgentResult(summary=summary, claims=claims, missing=out.missing_evidence, status=status)
