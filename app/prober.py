"""Prober: checks whether monitored services respond over HTTP."""

import asyncio
import time

import httpx

from app.config import settings
from app.db import ProbeResult, SessionLocal


async def probe_one(client: httpx.AsyncClient, name: str, url: str) -> ProbeResult:
    start = time.perf_counter()
    try:
        # HTTPX read timeouts apply per chunk. Bound the whole check too.
        async with asyncio.timeout(settings.probe_timeout):
            response = await client.get(url)
        elapsed = (time.perf_counter() - start) * 1000
        return ProbeResult(
            name=name,
            url=url,
            status_code=response.status_code,
            response_time_ms=round(elapsed, 2),
            healthy=200 <= response.status_code < 400,
        )
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError) as exc:
        elapsed = (time.perf_counter() - start) * 1000
        return ProbeResult(
            name=name,
            url=url,
            status_code=None,
            response_time_ms=round(elapsed, 2),
            healthy=False,
            error=f"{type(exc).__name__}: {exc}"[:500],
        )


async def run_probes(targets: list[dict[str, str]] | None = None) -> list[ProbeResult]:
    """Probe all targets concurrently, store results, and return them."""
    targets = targets if targets is not None else settings.probe_targets
    async with httpx.AsyncClient(
        timeout=settings.probe_timeout, follow_redirects=True
    ) as client:
        results = await asyncio.gather(
            *(probe_one(client, t["name"], t["url"]) for t in targets)
        )

    await asyncio.to_thread(_store_results, results)
    return list(results)


def _store_results(results: list[ProbeResult]) -> None:
    """Commit the batch together, off the event loop."""
    with SessionLocal() as session:
        session.add_all(results)
        session.commit()
