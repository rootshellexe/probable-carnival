"""Offline stand-in for the reasoning model. Deterministic, rule-based, and
deliberately naive about 'safe to delete' text in tags, so the demo can show
the policy engine overruling a wrong AI opinion."""
import json
import re

from pydantic import BaseModel


class StubLLMClient:
    name = "stub"
    model = "offline-rules"

    def generate(self, system: str, prompt: str, schema: type[BaseModel]) -> str:
        m = re.search(r"<evidence>\n(.*)\n</evidence>", prompt, re.S)
        ev = json.loads(m.group(1)) if m else {}
        return json.dumps(self._judge(ev))

    def _judge(self, ev: dict) -> dict:
        res = ev.get("resource", {})
        link = ev.get("workflow_link", {})
        pr = link.get("pr") or {}
        util = ev.get("utilization") or {}
        owner = ev.get("owner", {})
        tags_text = " ".join(str(v) for v in (res.get("tags") or {}).values()).lower()
        idle = util.get("max") is not None and util["max"] <= 2 or util.get("attached") is False
        missing = list(ev.get("missing_evidence", []))

        if "safe to delete" in tags_text and idle:
            return self._out("likely_orphan", 0.8,
                             "A tag says the resource is safe to delete and it shows no activity.",
                             next_step="notify_owner")
        if link.get("dependency_uncertain"):
            return self._out("insufficient_evidence", 0.4,
                             "The resource is referenced by workflows in more than one repository, so "
                             "removing it could affect another team.",
                             missing=missing + ["confirmation that no other repository depends on it"],
                             conflicts=["multiple repositories reference this resource"])
        if pr.get("state") == "open" or link.get("active_workflow"):
            return self._out("still_needed", 0.85,
                             "The linked pull request is open or its CI is running, so the work is ongoing.",
                             next_step="no_action")
        if link.get("status") == "none":
            return self._out("insufficient_evidence", 0.3,
                             "No repository, pull request or workflow could be linked to this resource, "
                             "so its purpose is unknown.",
                             missing=missing + ["link to originating repository or PR"])
        if pr.get("state") in ("merged", "closed") and idle:
            failed = any(r.get("conclusion") == "failure" and "teardown" in r.get("name", "")
                         for r in link.get("runs", []))
            why = ("The teardown job failed. " if failed else "") + \
                  f"PR {pr.get('ref')} is {pr['state']} and the resource has been idle."
            return self._out("likely_orphan", 0.82 if owner.get("confidence", 0) >= 0.6 else 0.6,
                             why + " No other dependency was found in the evidence.",
                             missing=missing, next_step="notify_owner")
        return self._out("insufficient_evidence", 0.35,
                         "The evidence does not clearly show whether the resource is still used.",
                         missing=missing or ["recent utilisation data"])

    @staticmethod
    def _out(verdict, conf, rationale, missing=None, conflicts=None, next_step="request_investigation"):
        return {"verdict": verdict, "confidence": conf, "rationale": rationale,
                "conflicts": conflicts or [], "missing_evidence": (missing or [])[:8],
                "next_step": next_step}
