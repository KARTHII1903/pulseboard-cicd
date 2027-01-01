"""API, persistence and dashboard regressions. No external requests."""

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app import main, prober
from app.config import _parse_targets, _timeout
from app.db import ProbeResult, SessionLocal, engine, history_index, init_db


@pytest.fixture
def client():
    with TestClient(main.app) as client:
        yield client


def test_dashboard_and_api_coexist(client):
    assert "/dashboard/" in client.get("/").json()["endpoints"]
    for asset in ("", "style.css", "dashboard.js"):
        r = client.get("/dashboard/" + asset)
        assert r.is_success and r.content
    assert client.get("/services").json() == {
        "services": [{"name": "Test", "checks": []}]
    }


def test_failed_readiness_does_not_fail_liveness(client, monkeypatch):
    monkeypatch.setattr(main, "check_db", lambda: False)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": {"database": False}}
    assert client.get("/healthz").status_code == 200


@pytest.mark.parametrize("limit", [-1, 0, 101])
def test_invalid_limits(client, limit):
    assert client.get(f"/probes?limit={limit}").status_code == 422


def test_history_is_per_target_ordered_and_bounded(client, monkeypatch):
    targets = _parse_targets("Cart|http://cart.test,Auth|http://auth.test")
    monkeypatch.setattr(main, "settings", SimpleNamespace(probe_targets=targets))
    with SessionLocal.begin() as session:
        for i in range(35):
            session.add(ProbeResult(**targets[0], healthy=True, response_time_ms=i))
        session.add(ProbeResult(name="Cart", url="http://old.test", healthy=False))
        session.add(ProbeResult(**targets[1], healthy=False, error="private details"))
    cart, auth = client.get("/services").json()["services"]
    assert [r["response_time_ms"] for r in cart["checks"]] == list(range(5, 35))
    assert len(auth["checks"]) == 1
    assert not auth["checks"][0]["healthy"]
    assert "error" not in auth["checks"][0] and "url" not in auth["checks"][0]
    assert client.get("/probes?limit=1").json()["results"][0]["name"] == "Auth"


def test_run_persists_utc_and_failure(client, monkeypatch):
    async def fake_get(self, url):
        return httpx.Response(503)

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    response = client.post("/probes/run")
    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result == client.get("/probes").json()["results"][0]
    assert datetime.fromisoformat(result["checked_at"]).utcoffset() == timedelta(0)
    sample = client.get("/services").json()["services"][0]["checks"][0]
    assert sample["status_code"] == 503 and not sample["healthy"]


def test_parallel_checks_and_timeout(monkeypatch):
    # Both checks must start before either can return.
    started = asyncio.Event()

    async def fake_get(self, url):
        if url.endswith("slow"):
            started.set()
            await asyncio.sleep(10)
        await started.wait()
        return httpx.Response(200)

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    monkeypatch.setattr(prober, "settings", SimpleNamespace(probe_timeout=0.1))
    targets = _parse_targets("Healthy|http://test/fast,Slow|http://test/slow")
    fast, slow = asyncio.run(prober.run_probes(targets))
    assert fast.healthy and not slow.healthy
    assert slow.status_code is None and "TimeoutError" in slow.error


def test_overlap_rejected_then_lock_released(client, monkeypatch):
    async def overlap():
        with pytest.raises(main.HTTPException) as exc:
            await main.trigger_probes()
        assert exc.value.status_code == 409
        return []

    monkeypatch.setattr(main, "run_probes", overlap)
    assert client.post("/probes/run").status_code == 200
    assert not main.probe_lock.locked()


def test_existing_table_gets_index_without_losing_data():
    with SessionLocal.begin() as session:
        session.add(ProbeResult(name="test", url="http://test", healthy=True))
    history_index.drop(engine)
    init_db()
    indexes = inspect(engine).get_indexes("probe_results")
    assert history_index.name in {i["name"] for i in indexes}
    with SessionLocal() as session:
        assert session.get(ProbeResult, 1).healthy


@pytest.mark.parametrize(
    "bad",
    [
        "no-url",
        "x|file:///tmp/file",
        "A|http://a,a|http://b",
        "x|https://user:password@example.test",
        "|https://example.test",
    ],
)
def test_invalid_target_configuration(bad):
    with pytest.raises(ValueError):
        _parse_targets(bad)


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
def test_invalid_timeout(value):
    with pytest.raises(ValueError):
        _timeout(value)
