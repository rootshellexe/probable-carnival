"""Infrastructure Monitoring Agent: discover scoped resources, collect state,
tags, age, utilisation and cost inputs. Deterministic; no AI."""
from app.agents.base import Agent, AgentResult, ResourceState, ScanContext, age_text, hours_between
from app.pricing import monthly_estimate
from app.schemas import claim


class InfraMonitoringAgent(Agent):
    name = "infra_monitoring"
    title = "Infrastructure Monitoring Agent"

    def discover(self, ctx: ScanContext) -> tuple[list, list[str]]:
        found, warnings = [], []
        for ad in ctx.adapters:
            res, warn = ad.list_resources(ctx.scope["resource_types"])
            found += [(r, ad) for r in res]
            warnings += warn
        return found, warnings

    def execute(self, ctx: ScanContext, st: ResourceState | None) -> AgentResult:
        r = st.res
        src = "SIMULATED" if r.source == "demo" else f"AWS {r.region}"
        age_h = hours_between(r.created_at, ctx.now)
        cost = monthly_estimate(r.rtype, r.size, r.state, r.storage_gb)
        claims = [
            claim("OBSERVED", f"{r.rtype.upper()} {r.native_id} '{r.name}' is {r.state} ({r.size})", src),
            claim("OBSERVED", f"Created {age_text(age_h)} ago" if age_h is not None else "Creation time unknown", src),
            claim("OBSERVED", "Tags: " + (", ".join(f"{k}={v}" for k, v in r.tags.items()) or "none"), src),
        ]
        missing = []
        u = st.adapter.utilization(r)
        if u.value:
            if "avg" in u.value:
                claims.append(claim("OBSERVED",
                                    f"{u.value['metric']} avg {u.value['avg']}, max {u.value['max']} "
                                    f"over {u.value['days']} days", "CloudWatch" if r.source == "live" else src))
            elif "attached" in u.value:
                claims.append(claim("OBSERVED", "Volume is attached" if u.value["attached"]
                                    else "Volume is not attached to any instance", src))
        else:
            missing.append(u.missing)
        claims.append(claim("INFERRED", f"Estimated cost ~${cost:.2f}/month (list price x hours; not billed data)",
                            "price table"))
        missing.append("verified billing data (Cost Explorer not connected)")
        st.observed = {
            "source": r.source, "region": r.region, "type": r.rtype, "native_id": r.native_id,
            "name": r.name, "state": r.state, "size": r.size, "tags": r.tags,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "age_hours": round(age_h, 1) if age_h is not None else None,
            "utilization": u.value, "monthly_cost_est": cost, "scenario": r.scenario,
        }
        st.missing += missing
        return AgentResult(summary=f"{r.name}: {r.state}, {age_text(age_h)} old, ~${cost:.0f}/mo",
                           claims=claims, missing=missing)
