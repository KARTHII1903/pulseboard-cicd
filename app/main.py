"""PulseBoard: an on-demand HTTP monitor with a local dashboard."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.config import settings
from app.db import ProbeResult, SessionLocal, check_db, init_db
from app.metrics import metrics_response, record_metrics
from app.prober import run_probes

HISTORY_SIZE = 30
probe_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)
app.middleware("http")(record_metrics)
app.mount(
    "/dashboard",
    StaticFiles(directory=Path(__file__).with_name("dashboard"), html=True),
    name="dashboard",
)


def _sample(r: ProbeResult) -> dict:
    # SQLite drops the timezone on read. The writer always uses UTC.
    stamp = r.checked_at
    if stamp is not None and stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return {
        "status_code": r.status_code,
        "response_time_ms": r.response_time_ms,
        "healthy": r.healthy,
        "checked_at": stamp.isoformat() if stamp else None,
    }


def _serialize(r: ProbeResult) -> dict:
    return {"name": r.name, "url": r.url, "error": r.error, **_sample(r)}


@app.get("/")
def root():
    return {
        "name": settings.app_name,
        "version": settings.version,
        "endpoints": [
            "/dashboard/",
            "/healthz",
            "/readyz",
            "/probes",
            "/probes/run",
            "/services",
            "/metrics",
            "/docs",
        ],
    }


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Prometheus scrape endpoint."""
    return metrics_response()


@app.get("/healthz")
def healthz():
    """Liveness: is the process running?"""
    return {"status": "ok"}


@app.get("/readyz")
def readyz(response: Response):
    """Readiness: can we accept traffic (dependencies reachable)?"""
    db_ok = check_db()
    if not db_ok:
        response.status_code = 503
    return {"status": "ready" if db_ok else "not_ready", "checks": {"database": db_ok}}


@app.get("/probes")
def get_probes(limit: int = Query(20, ge=1, le=100)):
    """Most recent stored probe results, newest first."""
    with SessionLocal() as session:
        rows = session.scalars(
            select(ProbeResult).order_by(ProbeResult.id.desc()).limit(limit)
        ).all()
    return {"count": len(rows), "results": [_serialize(r) for r in rows]}


@app.get("/services")
def service_history():
    """Return up to 30 checks per configured service, oldest first, without URLs."""
    services = []
    with SessionLocal() as session:
        for target in settings.probe_targets:
            # Match both keys so reusing a name never merges two endpoints.
            rows = session.scalars(
                select(ProbeResult)
                .filter_by(name=target["name"], url=target["url"])
                .order_by(ProbeResult.id.desc())
                .limit(HISTORY_SIZE)
            ).all()
            services.append(
                {
                    "name": target["name"],
                    "checks": [_sample(row) for row in reversed(rows)],
                }
            )
    return {"services": services}


@app.post("/probes/run")
async def trigger_probes():
    """Probe configured targets once. Reject overlap in the same worker."""
    if probe_lock.locked():
        raise HTTPException(409, "A check is already running.")
    async with probe_lock:
        results = await run_probes()
    return {"count": len(results), "results": [_serialize(r) for r in results]}
