# PulseBoard · HTTP service monitor

[![GitHub Actions](https://github.com/KARTHII1903/pulseboard-cicd/actions/workflows/ci-cd.yml/badge.svg?branch=main)](https://github.com/KARTHII1903/pulseboard-cicd/actions/workflows/ci-cd.yml)
[**Download demo**](https://github.com/KARTHII1903/pulseboard-cicd/archive/refs/heads/main.zip) · [Run locally](#run-locally) · [Release workflow](.github/workflows/ci-cd.yml) · [Tests](tests/)

**Which service failed, how slow was it, and did it recover?** PulseBoard checks HTTP endpoints in parallel, stores each round in SQLite and shows the last 30 results per service. GitHub Actions tests the application and checks the container before publishing it.

![PulseBoard demo showing a failing checkout service, its response time chart and the check history for four services](docs/pulseboard.png)

**Try a failure and recovery in 30 seconds.** Extract the ZIP and open [app/dashboard/index.html](app/dashboard/index.html) in a browser. Select **Failing**, open **Checkout API** to inspect the HTTP 503 responses, then close the history and select **Simulate recovery**. The latest check passes while the earlier failures stay visible. The demo uses generated data and works offline.

## What the pipeline checks

| Stage | Evidence |
| --- | --- |
| Pull request or push to `main` | Ruff, a JavaScript syntax check and [pytest](tests/test_dashboard.py) cover the app, including timeouts, readiness and stored history. |
| Build on `main` | A [multi-stage Dockerfile](Dockerfile) runs the API as UID 10001. A [smoke test](scripts/smoke.py) runs in a network-isolated container and checks readiness, dashboard assets, a self-probe, persistence and Prometheus output. |
| Before publishing | Trivy blocks fixable HIGH and CRITICAL findings. A second scan generates a CycloneDX software bill of materials (SBOM) for the workflow artifacts. |
| Publish and verify | The workflow pushes a commit-tagged image to GHCR, signs its digest with Cosign using GitHub OIDC, attaches the SBOM as an attestation and verifies the signature. |

[Inspect the Actions runs](https://github.com/KARTHII1903/pulseboard-cicd/actions) for the result of each step. The pipeline publishes an image. Deployment is a separate, manual operation.

## Run locally

From a checkout with Docker installed, build the current source and point the monitor at its own health endpoint.

```sh
docker build -t pulseboard:local .
docker run --rm -p 127.0.0.1:8000:8000 -v pulseboard-data:/data -e "PROBE_TARGETS=Self|http://127.0.0.1:8000/healthz" pulseboard:local
```

Open [the dashboard](http://127.0.0.1:8000/dashboard/) and select **Run checks**. You should see **Self** turn healthy. Run it again to add a second reading. **Try demo** switches to the offline example without changing the database.

<details>
<summary><strong>Run from Python 3.12 or run the tests</strong></summary>

In the repository root, create an environment with `python -m venv .venv`. Activate it with `source .venv/bin/activate` on Linux or macOS, or `.\.venv\Scripts\Activate.ps1` in Windows PowerShell.

```sh
python -m pip install -r requirements-dev.txt
ruff check app tests scripts
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The tests use temporary SQLite storage and mock outbound services. CI also runs `node --check app/dashboard/dashboard.js`. The browser dashboard has no build step.

</details>

## How a check works

```mermaid
flowchart TD
  UI["Dashboard or API client"] -->|POST /probes/run| API["FastAPI"]
  API -->|In parallel| P["HTTPX probes"]
  P -->|One transaction| DB[("SQLite")]
  DB -->|GET /services| UI
  API -->|GET /metrics| M["Prometheus scraper"]
  API -->|GET /readyz| DB
```

- **Targets** come from `PROBE_TARGETS`, a comma-separated list such as `API|http://api:8000/healthz,Web|http://web:8080/`. The default targets are GitHub and example.com. Use unique names and endpoints you are allowed to check. The dashboard starts checks only when requested.
- **Status** reflects the latest check. After redirects, HTTP 200–399 passes. HTTP errors, connection failures and timeouts fail. The default `PROBE_TIMEOUT` is five seconds. Concurrent runs in the same worker return HTTP 409.
- **Pass rate** counts successful checks in the displayed sample. **P95** uses the nearest rank of recorded durations for the selected service, including failures. The chart spaces checks by order. These on-demand samples cannot establish time-based uptime.
- **Storage** uses `./pulseboard.db` locally or `/data/pulseboard.db` in the container. The dashboard window is bounded, but the underlying table retains older records.

| Interface | Purpose |
| --- | --- |
| [`GET /healthz`](http://127.0.0.1:8000/healthz) · [`GET /readyz`](http://127.0.0.1:8000/readyz) | Process health and database readiness. The latter returns 503 if the database is unavailable. |
| `POST /probes/run` | Check the configured targets once and persist the complete batch. |
| `GET /services` · `GET /probes?limit=20` | Read per-service history or raw results, newest first in the raw endpoint. Limit range is 1–100. |
| [`GET /metrics`](http://127.0.0.1:8000/metrics) · [`/docs`](http://127.0.0.1:8000/docs) | Prometheus request counters and duration histograms, plus interactive API documentation. |

## Deployment boundaries

The [staging](deploy/compose.staging.yml) and [production](deploy/compose.prod.yml) Compose examples publish ports on the host. Use separate project names (`-p pulseboard-staging` and `-p pulseboard-prod`) so the volumes remain separate. Set `PULSEBOARD_IMAGE` to the verified image digest for production.

Keep the app on a trusted network. It has no built-in login. Protect the API and metrics before external exposure, and keep secrets out of target URLs because raw probe history includes URLs and error details. The overlap guard is local to one worker. Horizontal scaling needs shared coordination and a retention policy.

---

**S P Karthik** · [GitHub](https://github.com/KARTHII1903) · Related project [Local AI Monitor](https://github.com/KARTHII1903/local-ai-monitor) measures time to first token, generation speed and cache behavior for a local LLM gateway.
