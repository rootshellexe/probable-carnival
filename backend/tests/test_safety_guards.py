import re
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from app.integrations.aws import LiveAwsAdapter, ReadOnlyClient
from app.llm.client import call_validated
from app.models import AuditEvent, AuditImmutableError
from app.schemas import ReasoningOutput

APP = Path(__file__).resolve().parent.parent / "app"
WRITE_CALLS = re.compile(
    r"\b(terminate_instances|stop_instances|delete_db_instance|stop_db_instance|delete_volume|"
    r"release_address|delete_snapshot|modify_instance_attribute|create_snapshot|run_instances)\s*\(")


def test_no_write_api_calls_in_code():
    hits = [f"{p.name}:{m.group(0)}" for p in APP.rglob("*.py") for m in WRITE_CALLS.finditer(p.read_text("utf-8"))]
    assert hits == []


def test_read_only_client_refuses_writes():
    c = ReadOnlyClient(object())
    for name in ("terminate_instances", "delete_db_instance", "delete_volume", "stop_instances"):
        with pytest.raises(PermissionError):
            getattr(c, name)


def test_audit_is_append_only(db):
    db.add(AuditEvent(actor="t", kind="k", detail={}))
    db.commit()
    ev = db.query(AuditEvent).first()
    ev.actor = "x"
    with pytest.raises(AuditImmutableError):
        db.commit()
    db.rollback()
    with pytest.raises(AuditImmutableError):
        db.delete(db.query(AuditEvent).first())
        db.commit()


class Bad:
    name, model = "bad", "bad"

    def __init__(self, outputs):
        self.outputs, self.calls = list(outputs), 0

    def generate(self, *_):
        self.calls += 1
        return self.outputs.pop(0)


def test_llm_invalid_then_valid_retries():
    good = ReasoningOutput(verdict="still_needed", confidence=0.5, rationale="r", next_step="no_action")
    llm = Bad(["not json", good.model_dump_json()])
    out, meta = call_validated(llm, "s", "p")
    assert out.verdict == "still_needed" and meta["attempts"] == 2 and not meta["fallback"]


def test_llm_invalid_twice_falls_back():
    llm = Bad(['{"verdict":"delete_it","confidence":2}', "{}"])
    out, meta = call_validated(llm, "s", "p")
    assert out.verdict == "insufficient_evidence" and meta["fallback"]


@mock_aws
def test_live_adapter_parses_boto3():
    session = boto3.Session(aws_access_key_id="x", aws_secret_access_key="y", region_name="ap-southeast-2")
    ec2 = session.client("ec2", region_name="ap-southeast-2")
    image = ec2.describe_images()["Images"][0]["ImageId"]
    ec2.run_instances(ImageId=image, MinCount=1, MaxCount=1, InstanceType="t3.micro",
                      TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": "pr-9-api"}]}])
    ec2.create_volume(Size=10, AvailabilityZone="ap-southeast-2a")
    ad = LiveAwsAdapter(["ap-southeast-2"], session=session)
    found, warnings = ad.list_resources(["ec2", "ebs", "rds"])
    assert warnings == []
    kinds = sorted((r.rtype, r.name) for r in found)
    assert ("ec2", "pr-9-api") in kinds and any(k == "ebs" for k, _ in kinds)
    inst = next(r for r in found if r.rtype == "ec2")
    assert ad.refresh(inst).native_id == inst.native_id
