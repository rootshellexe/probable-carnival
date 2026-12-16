"""Cloud adapters. Both return the same shapes, so the agents never know
whether data is live or simulated; the `source` field says which, and the UI
labels it."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Protocol

from app.config import SEED_DIR

READ_PREFIXES = ("describe_", "list_", "get_", "lookup_")


@dataclass
class CloudResource:
    source: str  # live | demo
    region: str
    rtype: str  # ec2 | rds | ebs
    native_id: str
    name: str
    state: str
    size: str
    tags: dict
    created_at: datetime | None
    storage_gb: int = 0
    attached_to: str | None = None
    scenario: str = ""

    @property
    def key(self) -> str:
        return f"{self.source}:{self.region}:{self.rtype}:{self.native_id}"


@dataclass
class Lookup:
    """Result of an evidence lookup: value, or the reason it is missing."""
    value: dict | None = None
    missing: str | None = None


@dataclass
class ProbeResult:
    check: str
    ok: bool
    detail: str = ""


class CloudAdapter(Protocol):
    source: str

    def list_resources(self, types: list[str]) -> tuple[list[CloudResource], list[str]]: ...
    def utilization(self, r: CloudResource) -> Lookup: ...
    def creator(self, r: CloudResource) -> Lookup: ...
    def refresh(self, r: CloudResource) -> CloudResource | None: ...


# --------------------------------------------------------------------------
# Demo (simulated)
# --------------------------------------------------------------------------
class DemoCloudAdapter:
    source = "demo"
    region = "demo"

    def __init__(self, now: datetime | None = None, path=SEED_DIR / "demo_aws.json"):
        self.now = now or datetime.now(timezone.utc)
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self._by_id = {r["native_id"]: r for r in self.data["resources"]}

    def _build(self, r: dict) -> CloudResource:
        return CloudResource(
            source="demo", region=self.region, rtype=r["rtype"], native_id=r["native_id"],
            name=r["name"], state=r["state"], size=r["size"], tags=dict(r["tags"]),
            created_at=self.now - timedelta(hours=r["created_hours_ago"]),
            storage_gb=r.get("storage_gb", 0), scenario=r.get("scenario", ""),
        )

    def list_resources(self, types):
        return [self._build(r) for r in self.data["resources"] if r["rtype"] in types], []

    def utilization(self, r):
        u = self._by_id[r.native_id].get("utilization")
        if u is None:
            if r.rtype == "ebs":
                return Lookup({"metric": "Attachment", "attached": False})
            return Lookup(missing="no utilization metrics")
        return Lookup(dict(u))

    def creator(self, r):
        c = self._by_id[r.native_id].get("creator")
        if not c:
            return Lookup(missing="no creation event found in the audit trail")
        login = self.data["identity_map"].get(c["user"])
        return Lookup({"user": c["user"], "github_login": login,
                       "at": (self.now - timedelta(hours=c["hours_ago"])).isoformat()})

    def refresh(self, r):
        src = self._by_id.get(r.native_id)
        return self._build(src) if src else None

    def seeded_actions(self) -> list[dict]:
        return self.data.get("seeded_actions", [])


# --------------------------------------------------------------------------
# Live (boto3, read-only)
# --------------------------------------------------------------------------
class ReadOnlyClient:
    """Wraps a boto3 client and refuses anything that is not a read call."""

    def __init__(self, client):
        self._client = client

    def __getattr__(self, name):
        if name.startswith(READ_PREFIXES) or name in ("get_paginator", "meta"):
            return getattr(self._client, name)
        raise PermissionError(f"CloudReaper is read-only: refused AWS call '{name}'")


def _tags(raw) -> dict:
    return {t["Key"]: t["Value"] for t in (raw or [])}


class LiveAwsAdapter:
    source = "live"

    def __init__(self, regions: list[str], access_key: str = "", secret_key: str = "", session=None):
        import boto3

        self.regions = regions
        if session is None:
            kwargs = {}
            if access_key and secret_key:
                kwargs = {"aws_access_key_id": access_key, "aws_secret_access_key": secret_key}
            session = boto3.Session(**kwargs)
        self.session = session

    def _client(self, service: str, region: str) -> ReadOnlyClient:
        from botocore.config import Config

        cfg = Config(retries={"max_attempts": 3, "mode": "standard"}, connect_timeout=5, read_timeout=15)
        return ReadOnlyClient(self.session.client(service, region_name=region, config=cfg))

    # ---- discovery ------------------------------------------------------
    def list_resources(self, types):
        out: list[CloudResource] = []
        warnings: list[str] = []
        for region in self.regions:
            if "ec2" in types:
                try:
                    out += self._ec2(region)
                except Exception as e:  # noqa: BLE001
                    warnings.append(f"{region} EC2: {_short(e)}")
            if "ebs" in types:
                try:
                    out += self._ebs(region)
                except Exception as e:  # noqa: BLE001
                    warnings.append(f"{region} EBS: {_short(e)}")
            if "rds" in types:
                try:
                    out += self._rds(region)
                except Exception as e:  # noqa: BLE001
                    warnings.append(f"{region} RDS: {_short(e)}")
        return out, warnings

    def _ec2(self, region):
        ec2 = self._client("ec2", region)
        res = []
        for page in ec2.get_paginator("describe_instances").paginate():
            for rv in page["Reservations"]:
                for i in rv["Instances"]:
                    state = i["State"]["Name"]
                    if state in ("terminated", "shutting-down"):
                        continue
                    tags = _tags(i.get("Tags"))
                    res.append(CloudResource(
                        source="live", region=region, rtype="ec2", native_id=i["InstanceId"],
                        name=tags.get("Name", i["InstanceId"]), state=state, size=i["InstanceType"],
                        tags=tags, created_at=i["LaunchTime"],
                        storage_gb=0,
                    ))
        return res

    def _ebs(self, region):
        ec2 = self._client("ec2", region)
        res = []
        for page in ec2.get_paginator("describe_volumes").paginate(
            Filters=[{"Name": "status", "Values": ["available"]}]  # unattached only
        ):
            for v in page["Volumes"]:
                tags = _tags(v.get("Tags"))
                res.append(CloudResource(
                    source="live", region=region, rtype="ebs", native_id=v["VolumeId"],
                    name=tags.get("Name", v["VolumeId"]), state=v["State"], size=v.get("VolumeType", ""),
                    tags=tags, created_at=v["CreateTime"], storage_gb=v["Size"],
                ))
        return res

    def _rds(self, region):
        rds = self._client("rds", region)
        res = []
        for page in rds.get_paginator("describe_db_instances").paginate():
            for d in page["DBInstances"]:
                tags = _tags(d.get("TagList"))
                res.append(CloudResource(
                    source="live", region=region, rtype="rds", native_id=d["DBInstanceIdentifier"],
                    name=d["DBInstanceIdentifier"], state=d["DBInstanceStatus"], size=d["DBInstanceClass"],
                    tags=tags, created_at=d.get("InstanceCreateTime"),
                    storage_gb=d.get("AllocatedStorage", 0),
                ))
        return res

    # ---- evidence -------------------------------------------------------
    def utilization(self, r):
        if r.rtype == "ebs":
            return Lookup({"metric": "Attachment", "attached": r.attached_to is not None})
        metric, ns, dim = (
            ("CPUUtilization", "AWS/EC2", "InstanceId") if r.rtype == "ec2"
            else ("DatabaseConnections", "AWS/RDS", "DBInstanceIdentifier")
        )
        now = datetime.now(timezone.utc)
        start = max(r.created_at or now - timedelta(days=7), now - timedelta(days=7))
        days = max(round((now - start).total_seconds() / 86400, 1), 0.1)
        try:
            cw = self._client("cloudwatch", r.region)
            pts = cw.get_metric_statistics(
                Namespace=ns, MetricName=metric, Dimensions=[{"Name": dim, "Value": r.native_id}],
                StartTime=start, EndTime=now, Period=3600, Statistics=["Average", "Maximum"],
            )["Datapoints"]
        except Exception as e:  # noqa: BLE001
            return Lookup(missing=f"CloudWatch {metric} unavailable: {_short(e)}")
        if not pts:
            return Lookup(missing=f"no CloudWatch {metric} datapoints yet")
        avg = sum(p["Average"] for p in pts) / len(pts)
        mx = max(p["Maximum"] for p in pts)
        return Lookup({"metric": metric, "avg": round(avg, 2), "max": round(mx, 2), "days": days})

    def creator(self, r):
        try:
            ct = self._client("cloudtrail", r.region)
            ev = ct.lookup_events(
                LookupAttributes=[{"AttributeKey": "ResourceName", "AttributeValue": r.native_id}],
                MaxResults=50,
            )["Events"]
        except Exception as e:  # noqa: BLE001
            return Lookup(missing=f"creator unknown: CloudTrail not readable ({_short(e)})")
        create = [e for e in ev if e["EventName"] in ("RunInstances", "CreateDBInstance", "CreateVolume")]
        if not create:
            return Lookup(missing="no creation event in CloudTrail (90-day window)")
        e = create[-1]
        return Lookup({"user": e.get("Username", "unknown"), "github_login": None,
                       "at": e["EventTime"].isoformat()})

    def refresh(self, r):
        try:
            if r.rtype == "ec2":
                found = [x for x in self._ec2(r.region) if x.native_id == r.native_id]
            elif r.rtype == "ebs":
                found = [x for x in self._ebs(r.region) if x.native_id == r.native_id]
            else:
                found = [x for x in self._rds(r.region) if x.native_id == r.native_id]
        except Exception:  # noqa: BLE001
            return None
        return found[0] if found else None

    # ---- setup page -----------------------------------------------------
    def probe(self) -> dict:
        region = self.regions[0] if self.regions else "us-east-1"
        checks: list[ProbeResult] = []
        identity = None

        def run(name, fn):
            try:
                fn()
                checks.append(ProbeResult(name, True))
            except Exception as e:  # noqa: BLE001
                checks.append(ProbeResult(name, False, _short(e)))

        try:
            identity = self._client("sts", region).get_caller_identity()
            identity = {"account": identity["Account"], "arn": identity["Arn"]}
            checks.append(ProbeResult("sts:GetCallerIdentity", True))
        except Exception as e:  # noqa: BLE001
            checks.append(ProbeResult("sts:GetCallerIdentity", False, _short(e)))
        run("ec2:DescribeInstances", lambda: self._client("ec2", region).describe_instances(MaxResults=5))
        run("ec2:DescribeVolumes", lambda: self._client("ec2", region).describe_volumes(MaxResults=5))
        run("rds:DescribeDBInstances", lambda: self._client("rds", region).describe_db_instances(MaxRecords=20))
        run("cloudwatch:GetMetricStatistics", lambda: self._client("cloudwatch", region).list_metrics(
            Namespace="AWS/EC2", MetricName="CPUUtilization"))
        run("cloudtrail:LookupEvents", lambda: self._client("cloudtrail", region).lookup_events(MaxResults=1))
        run("ce:GetCostAndUsage", lambda: self._client("ce", "us-east-1").get_cost_and_usage(
            TimePeriod={"Start": (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d"),
                        "End": datetime.now(timezone.utc).strftime("%Y-%m-%d")},
            Granularity="DAILY", Metrics=["UnblendedCost"]))
        return {"identity": identity, "region": region,
                "checks": [c.__dict__ for c in checks]}


def _short(e: Exception) -> str:
    msg = str(e)
    for marker in ("explicit deny in a service control policy", "no identity-based policy allows"):
        if marker in msg:
            return f"AccessDenied ({marker})"
    if "AccessDenied" in msg or "UnauthorizedOperation" in msg:
        return "AccessDenied"
    return msg[:160]
