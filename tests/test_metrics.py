import os

os.environ["DATABASE_URL"] = "sqlite:///./test_pulseboard.db"

from fastapi.testclient import TestClient

from app.main import app


def test_metrics_endpoint_counts_requests():
    with TestClient(app) as client:
        client.get("/healthz")
        client.get("/healthz")
        body = client.get("/metrics").text
        assert "http_requests_total" in body
        assert 'path="/healthz"' in body
        assert "http_request_duration_seconds_bucket" in body


def test_metrics_endpoint_does_not_count_itself():
    with TestClient(app) as client:
        client.get("/metrics")
        body = client.get("/metrics").text
        assert 'path="/metrics"' not in body