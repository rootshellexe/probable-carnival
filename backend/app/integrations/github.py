"""Git / CI adapters. Normalised to plain dicts with datetimes:
repo: {full_name, codeowners: [(pattern, [owners])], source}
pull: {repo, number, title, state, merged, author, branch, created_at, closed_at, last_commit_at, source}
run:  {repo, id, name, pr, branch, status, conclusion, created_at, references, source}
deployment: {repo, environment, pr, resource, created_at, source}
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone

import httpx

from app.config import SEED_DIR


def parse_codeowners(text: str) -> list[tuple[str, list[str]]]:
    rules = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2:
            rules.append((parts[0], parts[1:]))
    return rules


def empty_workdata() -> dict:
    return {"repos": [], "pulls": [], "runs": [], "deployments": [], "warnings": []}


def demo_workdata(now: datetime | None = None, path=SEED_DIR / "demo_github.json") -> dict:
    now = now or datetime.now(timezone.utc)
    d = json.loads(path.read_text(encoding="utf-8"))

    def ago(h):
        return None if h is None else now - timedelta(hours=h)

    return {
        "repos": [{"full_name": r["full_name"], "codeowners": [tuple(x) for x in r["codeowners"]],
                   "source": "demo"} for r in d["repos"]],
        "pulls": [{**{k: p[k] for k in ("repo", "number", "title", "state", "merged", "author", "branch")},
                   "created_at": ago(p["created_h"]), "closed_at": ago(p["closed_h"]),
                   "last_commit_at": ago(p["last_commit_h"]), "source": "demo"} for p in d["pulls"]],
        "runs": [{**{k: r[k] for k in ("repo", "id", "name", "pr", "branch", "status", "conclusion", "references")},
                  "created_at": ago(r["created_h"]), "source": "demo"} for r in d["runs"]],
        "deployments": [{**{k: x[k] for k in ("repo", "environment", "pr", "resource")},
                         "created_at": ago(x["created_h"]), "source": "demo"} for x in d["deployments"]],
        "warnings": [],
    }


def _dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def live_workdata(token: str, repos: list[str], client: httpx.Client | None = None) -> dict:
    """Read-only GitHub REST calls (GET only)."""
    out = empty_workdata()
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    c = client or httpx.Client(base_url="https://api.github.com", headers=headers, timeout=15)
    for full in repos:
        try:
            pulls = c.get(f"/repos/{full}/pulls", params={"state": "all", "per_page": 50}).raise_for_status().json()
            runs = c.get(f"/repos/{full}/actions/runs", params={"per_page": 50}).raise_for_status().json()
            deps = c.get(f"/repos/{full}/deployments", params={"per_page": 30}).raise_for_status().json()
        except httpx.HTTPError as e:
            out["warnings"].append(f"GitHub {full}: {str(e)[:120]}")
            continue
        codeowners: list = []
        for p in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"):
            r = c.get(f"/repos/{full}/contents/{p}")
            if r.status_code == 200:
                codeowners = parse_codeowners(base64.b64decode(r.json()["content"]).decode("utf-8", "ignore"))
                break
        out["repos"].append({"full_name": full, "codeowners": codeowners, "source": "live"})
        for p in pulls:
            out["pulls"].append({
                "repo": full, "number": p["number"], "title": p["title"], "state": p["state"],
                "merged": bool(p.get("merged_at")), "author": (p.get("user") or {}).get("login", ""),
                "branch": p["head"]["ref"], "created_at": _dt(p["created_at"]), "closed_at": _dt(p.get("closed_at")),
                "last_commit_at": _dt(p.get("updated_at")), "source": "live",
            })
        for r in runs.get("workflow_runs", []):
            prs = r.get("pull_requests") or []
            out["runs"].append({
                "repo": full, "id": r["id"], "name": r.get("name") or "", "pr": prs[0]["number"] if prs else None,
                "branch": r.get("head_branch") or "", "status": r.get("status"), "conclusion": r.get("conclusion"),
                "created_at": _dt(r["created_at"]), "references": [], "source": "live",
            })
        for d in deps:
            out["deployments"].append({
                "repo": full, "environment": d.get("environment", ""), "pr": None,
                "resource": (d.get("payload") or {}).get("resource") if isinstance(d.get("payload"), dict) else None,
                "created_at": _dt(d["created_at"]), "source": "live",
            })
    return out


def merge(*datas: dict) -> dict:
    out = empty_workdata()
    for d in datas:
        for k in out:
            out[k] += d.get(k, [])
    return out
