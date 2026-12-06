import json

import httpx
import pytest

from app import DeliveryError, GeoClient, GeoUnavailable


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client_with(handler):
    return GeoClient("http://geo.test", transport=httpx.MockTransport(handler))


@pytest.mark.anyio
async def test_sends_exact_geo_request():
    async def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/v1/zones:classify"
        assert request.headers["content-type"].startswith("application/json")
        assert "application/json" in request.headers["accept"]
        assert json.loads(request.content) == {
            "address": "Санкт-Петербург, Невский проспект, 1"
        }
        return httpx.Response(200, json={"zone": "LOCAL"})

    assert await client_with(handler).classify(
        "Санкт-Петербург, Невский проспект, 1"
    ) == "LOCAL"


@pytest.mark.anyio
@pytest.mark.parametrize("zone", ["LOCAL", "REGIONAL", "REMOTE"])
async def test_reads_all_agreed_zones(zone):
    async def handler(request):
        return httpx.Response(200, json={"zone": zone})

    assert await client_with(handler).classify("address") == zone


@pytest.mark.anyio
async def test_404_means_address_not_serviceable():
    async def handler(request):
        return httpx.Response(404)

    with pytest.raises(DeliveryError, match="ADDRESS_NOT_SERVICEABLE"):
        await client_with(handler).classify("unknown")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "response",
    [httpx.Response(503), httpx.Response(200, json={}), httpx.Response(200, json={"zone": "UNKNOWN"})],
)
async def test_invalid_or_failed_geo_response_is_technical_error(response):
    async def handler(request):
        return response

    with pytest.raises(GeoUnavailable):
        await client_with(handler).classify("address")
