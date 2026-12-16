"""Resource -> repository / PR correlation. Deterministic, weighted signals.
Age alone is never a signal."""
from __future__ import annotations

import re
from datetime import timedelta

from app.integrations.aws import CloudResource

WEIGHTS = {
    "explicit_tag": 0.5,      # pr / branch tag matches (with repo)
    "deployment": 0.4,        # deployment record names this resource
    "workflow_reference": 0.4,  # a CI run references this resource
    "name_pattern": 0.25,     # pr-42 / preview-pr-42 in the name
    "time_proximity": 0.2,    # created within 15 min after a run of that PR
    "repo_tag": 0.2,          # repo tag only
}
LINK_THRESHOLD = 0.7
WEAK_THRESHOLD = 0.4
TIE_MARGIN = 0.1
PR_NAME = re.compile(r"(?:^|[^a-z0-9])pr-?(\d+)(?:[^0-9]|$)", re.I)


def _refs(r: CloudResource) -> set[str]:
    return {r.name, r.native_id}


def score_candidates(r: CloudResource, work: dict) -> list[dict]:
    """Return candidates [{repo, pr, score, signals:[{signal, weight, detail}]}], best first."""
    cands: dict[tuple, dict] = {}
    refs = _refs(r)
    tag_pr = str(r.tags.get("pr", "")).lstrip("#")
    tag_repo = r.tags.get("repo")
    tag_branch = r.tags.get("branch")
    m = PR_NAME.search(r.name)
    name_pr = m.group(1) if m else None

    def add(repo, pr, signal, detail):
        c = cands.setdefault((repo, pr), {"repo": repo, "pr": pr, "signals": []})
        if not any(s["signal"] == signal for s in c["signals"]):
            c["signals"].append({"signal": signal, "weight": WEIGHTS[signal], "detail": detail})

    for p in work["pulls"]:
        repo, num = p["repo"], p["number"]
        if tag_repo and tag_repo != repo:
            same_repo = False
        else:
            same_repo = True
        if same_repo and tag_pr and tag_pr == str(num):
            add(repo, num, "explicit_tag", f"tag pr={tag_pr}" + (f", repo={tag_repo}" if tag_repo else ""))
        if same_repo and tag_branch and tag_branch == p["branch"]:
            add(repo, num, "explicit_tag", f"tag branch={tag_branch}")
        if same_repo and name_pr and name_pr == str(num) and (tag_repo or (repo, num) in cands):
            add(repo, num, "name_pattern", f"name '{r.name}' contains pr-{num}")

    for d in work["deployments"]:
        if d.get("resource") and d["resource"] in refs:
            add(d["repo"], d.get("pr"), "deployment", f"deployment '{d['environment']}' names this resource")

    for run in work["runs"]:
        if refs & set(run.get("references") or []):
            add(run["repo"], run.get("pr"), "workflow_reference",
                f"run #{run['id']} '{run['name']}' references it")

    if r.created_at:
        for run in work["runs"]:
            key = (run["repo"], run.get("pr"))
            if key in cands and run.get("created_at") and run.get("pr") is not None:
                delta = r.created_at - run["created_at"]
                if timedelta(0) <= delta <= timedelta(minutes=15):
                    add(run["repo"], run["pr"], "time_proximity",
                        f"created {int(delta.total_seconds() // 60)} min after run #{run['id']}")

    if tag_repo and not any(k[0] == tag_repo for k in cands):
        add(tag_repo, None, "repo_tag", f"tag repo={tag_repo}")

    out = []
    for c in cands.values():
        c["score"] = round(min(1.0, sum(s["weight"] for s in c["signals"])), 2)
        out.append(c)
    out.sort(key=lambda c: c["score"], reverse=True)
    return out


def classify(cands: list[dict]) -> dict:
    """status: linked | weak | none; plus ambiguity and multi-repo dependency."""
    if not cands or cands[0]["score"] < WEAK_THRESHOLD:
        return {"status": "none", "best": None, "ambiguous": False, "dependency_uncertain": False, "repos": []}
    best = cands[0]
    strong = [c for c in cands if c["score"] >= WEAK_THRESHOLD]
    repos = sorted({c["repo"] for c in strong})
    ambiguous = (
        len(strong) > 1 and strong[1]["score"] >= best["score"] - TIE_MARGIN
        and (strong[1]["repo"], strong[1]["pr"]) != (best["repo"], best["pr"])
    )
    return {
        "status": "linked" if best["score"] >= LINK_THRESHOLD and not ambiguous else "weak",
        "best": best,
        "ambiguous": ambiguous,
        "dependency_uncertain": len(repos) > 1,
        "repos": repos,
    }
