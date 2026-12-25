"""PulseBoard: a small service-monitoring backend."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from sqlalchemy import select

from app.config import settings
from app.db import ProbeResult, SessionLocal, check_db, init_db
from app.metrics import metrics_response, record_metrics
from app.prober import run_probes


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)
app.middleware("http")(record_metrics)


def _serialize(r: ProbeResult) -> dict:
    return {
        "name": r.name,
        "url": r.url,
        "status_code": r.status_code,
        "response_time_ms": r.response_time_ms,
        "healthy": r.healthy,
        "error": r.error,
        "checked_at": r.checked_at.isoformat() if r.checked_at else None,
    }


@app.get("/")
def root():
    return {
        "name": settings.app_name,
        "version": settings.version,
        "endpoints": ["/healthz", "/readyz", "/probes", "/docs"],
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
def get_probes(limit: int = 20):
    """Most recent stored probe results."""
    with SessionLocal() as session:
        rows = session.scalars(
            select(ProbeResult).order_by(ProbeResult.id.desc()).limit(limit)
        ).all()
    return {"count": len(rows), "results": [_serialize(r) for r in rows]}


@app.post("/probes/run")
async def trigger_probes():
    """Probe all configured targets now and return the fresh results."""
    results = await run_probes()
    return {"count": len(results), "results": [_serialize(r) for r in results]}