import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import router, start_scan
from app.config import FRONTEND_DIST, get_settings
from app.db import SessionLocal, init_engine
from app.models import ScanRun

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_engine(get_settings().database_url)
    db = SessionLocal()
    try:
        # recover from a crash mid-scan, then run a first scan on a fresh install
        for s in db.query(ScanRun).filter(ScanRun.status.in_(("queued", "running"))):
            s.status, s.error = "failed", "interrupted by restart"
        db.commit()
        if db.query(ScanRun).count() == 0:
            start_scan(db, "first-run")
    finally:
        db.close()
    yield


app = FastAPI(title="CloudReaper POC", lifespan=lifespan)
app.include_router(router)

if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = FRONTEND_DIST / path
        if path and f.is_file() and FRONTEND_DIST in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(FRONTEND_DIST / "index.html")
