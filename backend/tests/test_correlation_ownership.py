from app.integrations.aws import DemoCloudAdapter
from app.integrations.github import demo_workdata, parse_codeowners
from app.services.correlation import WEIGHTS, classify, score_candidates
from app.services.ownership import resolve_owner
from tests.conftest import NOW


def res(native_id):
    return next(r for r in DemoCloudAdapter(NOW).list_resources(["ec2", "rds", "ebs"])[0] if r.native_id == native_id)


WORK = demo_workdata(NOW)


def test_weights_are_explicit():
    assert WEIGHTS["explicit_tag"] == 0.5 and WEIGHTS["time_proximity"] == 0.2


def test_pr42_strong_link_with_all_signals():
    c = score_candidates(res("pr-42-db"), WORK)
    assert (c[0]["repo"], c[0]["pr"]) == ("acme/api", 42)
    sig = {s["signal"] for s in c[0]["signals"]}
    assert sig == {"explicit_tag", "deployment", "workflow_reference", "name_pattern", "time_proximity"}
    assert classify(c)["status"] == "linked"


def test_shared_db_is_multi_repo():
    cls = classify(score_candidates(res("staging-shared-db"), WORK))
    assert cls["dependency_uncertain"] and cls["repos"] == ["acme/api", "acme/web"]
    assert cls["status"] == "weak"


def test_untagged_has_no_link():
    assert classify(score_candidates(res("i-demo0b77dead"), WORK))["status"] == "none"


def test_owner_trust_order():
    assert resolve_owner({"owner": "a"}, None, None, None, "fixed")["source"] == "user_correction"
    assert resolve_owner({"owner": "a", "team": "t"}, None, None, None, None)["owner"] == "a"
    o = resolve_owner({}, {"user": "x", "github_login": "x"}, {"repo": "r", "number": 1, "author": "y"}, None, None)
    assert o["owner"] == "x" and o["conflicts"]
    f = resolve_owner({}, None, None, None, None)
    assert f["source"] == "fallback" and f["confidence"] == 0.2


def test_codeowners_parse():
    assert parse_codeowners("# c\n* @org/team\n/docs @a @b\n") == [("*", ["@org/team"]), ("/docs", ["@a", "@b"])]
