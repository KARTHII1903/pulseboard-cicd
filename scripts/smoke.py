"""Exercise an isolated PulseBoard instance configured to probe its own health."""

import json
import time
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"


def request(path, method="GET"):
    with urlopen(Request(BASE + path, method=method), timeout=5) as response:
        return response.read()


def main():
    deadline = time.monotonic() + 25
    while True:
        try:
            ready = json.loads(request("/readyz"))
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)
    if ready["status"] != "ready":
        raise RuntimeError("Database unavailable")
    if b"PulseBoard" not in request("/dashboard/"):
        raise RuntimeError("Missing dashboard")
    for asset in ("style.css", "dashboard.js"):
        if not request("/dashboard/" + asset):
            raise RuntimeError(f"Empty dashboard asset: {asset}")

    # Check the intended target before issuing a POST.
    previous = json.loads(request("/services"))["services"]
    if len(previous) != 1 or previous[0]["name"] != "Self":
        raise RuntimeError("Expected an isolated instance with one Self target")
    (result,) = json.loads(request("/probes/run", "POST"))["results"]
    if not result["healthy"] or result["status_code"] != 200:
        raise RuntimeError("Self probe failed")
    latest = json.loads(request("/services"))["services"][0]["checks"][-1]
    if latest["checked_at"] != result["checked_at"] or not latest["healthy"]:
        raise RuntimeError("Missing stored check")
    if b'path="/healthz"' not in request("/metrics"):
        raise RuntimeError("Missing Prometheus counter")
    print("Passed: readiness, dashboard, self probe, SQLite history and metrics")


if __name__ == "__main__":
    main()
