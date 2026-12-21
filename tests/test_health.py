import os

os.environ["DATABASE_URL"] = "sqlite:///./test_pulseboard.db"

from fastapi.testclient import TestClient

from app.main import app


def test_healthz():
    with TestClient(app) as client:
        r = client.get("/healthz")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}


def test_readyz():
    with TestClient(app) as client:
        r = client.get("/readyz")
        assert r.status_code == 200
        assert r.json()["checks"]["database"] is True


def test_root_and_probes():
    with TestClient(app) as client:
        assert client.get("/").json()["name"] == "PulseBoard"
        r = client.get("/probes")
        assert r.status_code == 200
        assert "results" in r.json()