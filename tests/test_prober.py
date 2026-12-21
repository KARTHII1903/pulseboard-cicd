import asyncio

import httpx

from app.prober import probe_one


def _run(handler, url="http://test.local"):
    async def go():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await probe_one(client, "svc", url)

    return asyncio.run(go())


def test_probe_healthy():
    result = _run(lambda request: httpx.Response(200))
    assert result.healthy is True
    assert result.status_code == 200


def test_probe_server_error_is_unhealthy():
    result = _run(lambda request: httpx.Response(500))
    assert result.healthy is False
    assert result.status_code == 500


def test_probe_connection_error_is_unhealthy():
    def handler(request):
        raise httpx.ConnectError("boom")

    result = _run(handler)
    assert result.healthy is False
    assert result.status_code is None
    assert "ConnectError" in result.error