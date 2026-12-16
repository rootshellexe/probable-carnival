import os
from datetime import datetime, timezone

import pytest

os.environ["DATA_SOURCES"] = "demo"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GITHUB_REPOS"] = ""
os.environ["DATABASE_URL"] = "sqlite://"

from app import db as dbmod  # noqa: E402
from app.agents.pipeline import create_scan, run_scan  # noqa: E402
from app.integrations.aws import DemoCloudAdapter  # noqa: E402
from app.integrations.github import demo_workdata  # noqa: E402
from app.llm.client import set_llm  # noqa: E402
from app.llm.stub import StubLLMClient  # noqa: E402

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


@pytest.fixture()
def db():
    from app.config import get_settings
    get_settings.cache_clear()
    dbmod.init_engine("sqlite://")
    set_llm(StubLLMClient())
    s = dbmod.SessionLocal()
    yield s
    s.close()
    dbmod.Base.metadata.drop_all(dbmod.engine)


def do_scan(db, only=None, llm=None):
    scan = create_scan(db, "test", only)
    run_scan(scan.id, adapters=[DemoCloudAdapter(NOW)], work=demo_workdata(NOW), llm=llm or StubLLMClient(), now=NOW)
    db.expire_all()
    return scan.id


@pytest.fixture()
def scanned(db):
    do_scan(db)
    return db


def rid(native_id: str) -> str:
    return next(r for r in DemoCloudAdapter(NOW).list_resources(["ec2", "rds", "ebs"])[0]
                if r.native_id == native_id).key
