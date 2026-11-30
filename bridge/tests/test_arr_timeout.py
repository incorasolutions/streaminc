"""A whole-season search can take Sonarr minutes: the bridge waits long enough and says clearly when it gives up."""
import asyncio

import httpx
import pytest

from app.arr import ArrClient, ArrError


def test_release_search_waits_longer_and_timeouts_are_readable():
    seen = {}

    def handler(request: httpx.Request):
        seen["read"] = request.extensions["timeout"]["read"]
        if request.url.path.endswith("/release"):
            raise httpx.ReadTimeout("", request=request)          # httpx timeouts have no text: "unreachable: " before
        raise httpx.ConnectError("", request=request)

    c = ArrClient("Sonarr", "http://sonarr:8989", "key")
    c._client = httpx.AsyncClient(base_url="http://sonarr:8989/api/v3", transport=httpx.MockTransport(handler),
                                  timeout=httpx.Timeout(60.0, connect=10.0))
    with pytest.raises(ArrError) as e:
        asyncio.run(c.releases(seriesId=1, seasonNumber=5))
    assert seen["read"] == 170.0 and "took too long" in str(e.value)
    with pytest.raises(ArrError) as e:
        asyncio.run(c.get("/series"))
    assert seen["read"] == 60.0 and str(e.value) == "Sonarr unreachable: ConnectError"
