"""Likely owner, by trust order. The first source found wins; lower-trust
sources that disagree are reported as conflicts, never silently dropped."""
from __future__ import annotations

TRUST = {
    "user_correction": 1.0,
    "owner_tag": 0.95,
    "team_tag": 0.9,
    "creator_mapped": 0.85,
    "pr_author": 0.7,
    "codeowners": 0.5,
    "fallback": 0.2,
}
FALLBACK_OWNER = "platform-team"


def resolve_owner(tags: dict, creator: dict | None, pr: dict | None, repo: dict | None,
                  correction: str | None) -> dict:
    found: list[tuple[str, str, str]] = []  # (source, owner, detail)
    if correction:
        found.append(("user_correction", correction, "corrected by a reviewer"))
    if tags.get("owner"):
        found.append(("owner_tag", tags["owner"], "tag owner"))
    if tags.get("team"):
        found.append(("team_tag", f"team:{tags['team']}", "tag team"))
    if creator and creator.get("github_login"):
        found.append(("creator_mapped", creator["github_login"],
                      f"created by {creator['user']} (mapped to GitHub user)"))
    if pr and pr.get("author"):
        found.append(("pr_author", pr["author"], f"author of {pr['repo']}#{pr['number']}"))
    if repo and repo.get("codeowners"):
        owners = repo["codeowners"][0][1]
        found.append(("codeowners", owners[0].lstrip("@"), f"CODEOWNERS of {repo['full_name']}"))

    if not found:
        return {
            "owner": FALLBACK_OWNER, "source": "fallback", "confidence": TRUST["fallback"],
            "detail": "no owner signal found; routed to the platform team",
            "alternatives": [], "conflicts": [],
            "uncertainty": "Owner unknown: no owner/team tag, no creator record, no linked PR or CODEOWNERS.",
        }
    src, owner, detail = found[0]
    alts = [{"owner": o, "source": s, "confidence": TRUST[s], "detail": d} for s, o, d in found[1:]]
    people = {o for s, o, _ in found if not o.startswith("team:") and s != "codeowners"}
    conflicts = []
    if len(people) > 1:
        conflicts.append("Person-level owner signals disagree: " + ", ".join(sorted(people)))
    conf = TRUST[src]
    return {
        "owner": owner, "source": src, "confidence": conf, "detail": detail,
        "alternatives": alts, "conflicts": conflicts,
        "uncertainty": None if conf >= 0.85 else f"Owner inferred from {src.replace('_', ' ')} only.",
    }
