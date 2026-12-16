"""Workflow Intelligence Agent: link the resource to repositories, PRs and CI
runs with weighted, explainable signals. Deterministic; no AI."""
from datetime import timedelta

from app.agents.base import Agent, AgentResult, ResourceState, ScanContext, age_text, hours_between
from app.schemas import claim
from app.services.correlation import classify, score_candidates


class WorkflowIntelAgent(Agent):
    name = "workflow_intel"
    title = "Workflow Intelligence Agent"

    def execute(self, ctx: ScanContext, st: ResourceState | None) -> AgentResult:
        r, work = st.res, ctx.work
        cands = score_candidates(r, work)
        cls = classify(cands)
        claims, missing = [], []
        pr_info, runs = None, []
        refs = {r.name, r.native_id}

        best = cls["best"]
        if best:
            if best["pr"] is not None:
                p = next((p for p in work["pulls"] if p["repo"] == best["repo"] and p["number"] == best["pr"]), None)
                if p:
                    state = "open" if p["state"] == "open" else ("merged" if p["merged"] else "closed")
                    pr_info = {
                        "ref": f"{p['repo']}#{p['number']}", "repo": p["repo"], "number": p["number"],
                        "title": p["title"], "state": state, "author": p["author"], "branch": p["branch"],
                        "closed_ago": age_text(hours_between(p["closed_at"], ctx.now)) if p["closed_at"] else None,
                        "last_commit_ago": age_text(hours_between(p["last_commit_at"], ctx.now)),
                        "source": p["source"],
                    }
                    lbl = "SIMULATED GitHub" if p["source"] == "demo" else "GitHub"
                    claims.append(claim("OBSERVED", f"PR {pr_info['ref']} '{p['title']}' is {state}"
                                        + (f" ({pr_info['closed_ago']} ago)" if pr_info["closed_ago"] else ""), lbl))
            runs = [
                {"id": x["id"], "repo": x["repo"], "name": x["name"], "status": x["status"],
                 "conclusion": x["conclusion"], "ago": age_text(hours_between(x["created_at"], ctx.now))}
                for x in work["runs"]
                if x["repo"] == best["repo"] and (
                    (best["pr"] is not None and x.get("pr") == best["pr"]) or refs & set(x.get("references") or []))
            ]
            for x in runs:
                claims.append(claim("OBSERVED", f"CI run #{x['id']} '{x['name']}' {x['status']}"
                                    + (f"/{x['conclusion']}" if x["conclusion"] else "") + f", {x['ago']} ago",
                                    x["repo"]))
            label = "linked" if cls["status"] == "linked" else "weakly linked"
            claims.append(claim("INFERRED", f"Resource {label} to {best['repo']}"
                                + (f"#{best['pr']}" if best["pr"] is not None else "")
                                + f" (score {best['score']}: " + ", ".join(s["signal"] for s in best["signals"]) + ")",
                                "correlation weights"))
        else:
            missing.append("no repository, PR, deployment or CI run references this resource")
            claims.append(claim("INFERRED", "No workflow link found (score below 0.4)", "correlation weights"))

        if cls["ambiguous"]:
            claims.append(claim("INFERRED", "Two candidate links score within 0.1 of each other", "correlation"))
        if cls["dependency_uncertain"]:
            claims.append(claim("INFERRED", "Referenced by more than one repository: " + ", ".join(cls["repos"]),
                                "correlation"))

        recent = ctx.now - timedelta(hours=1)
        active = any(
            x["status"] in ("in_progress", "queued") or (x.get("created_at") and x["created_at"] >= recent)
            for x in work["runs"]
            if best and x["repo"] == best["repo"] and best["pr"] is not None and x.get("pr") == best["pr"]
        )
        if active:
            claims.append(claim("OBSERVED", "A CI workflow for the linked PR is running now", best["repo"]))

        st.link = {
            "status": cls["status"], "score": best["score"] if best else 0.0,
            "repo": best["repo"] if best else None, "signals": best["signals"] if best else [],
            "pr": pr_info, "runs": runs, "ambiguous": cls["ambiguous"],
            "dependency_uncertain": cls["dependency_uncertain"], "repos": cls["repos"],
            "active_workflow": active,
            "candidates": [{"repo": c["repo"], "pr": c["pr"], "score": c["score"]} for c in cands[:3]],
        }
        st.missing += missing
        summary = (f"{cls['status']} -> {best['repo']}" + (f"#{best['pr']}" if best and best['pr'] else "")
                   if best else "no link found")
        return AgentResult(summary=summary, claims=claims, missing=missing)
