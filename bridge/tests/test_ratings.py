import httpx

from app import main
from app import ratings as R

REPLY = {"title": "Fight Club", "ratings": [
    {"source": "imdb", "value": 8.8, "score": 88, "votes": 2400000},
    {"source": "metacritic", "value": 67, "score": 67, "votes": 60},
    {"source": "trakt", "value": 88, "score": 88, "votes": 70000},
    {"source": "tomatoes", "value": 81, "score": 81, "votes": 180},
    {"source": "popcorn", "value": 96, "score": 96, "votes": 250000},
    {"source": "letterboxd", "value": 4.3, "score": 86, "votes": 900000},
    {"source": "rogerebert", "value": None, "score": None},
    {"source": "tmdb", "value": 84, "score": 84},
]}


def transport(log, status=200, body=REPLY):
    def handler(req: httpx.Request):
        log.append(str(req.url))
        return httpx.Response(status, json=body)
    return httpx.MockTransport(handler)


def test_normalize_order_and_display():
    out = R.normalize(REPLY)
    assert [r["source"] for r in out] == ["tomatoes", "popcorn", "metacritic", "letterboxd", "imdb", "trakt"]
    shown = {r["source"]: r["display"] for r in out}
    assert shown == {"tomatoes": "81%", "popcorn": "96%", "metacritic": "67", "letterboxd": "4.3", "imdb": "8.8",
                     "trakt": "88%"}
    assert R.normalize({"ratings": [{"source": "tomatoes", "value": None, "score": None}]}) == []


async def test_fetch_caches_and_uses_show_for_series():
    log = []
    m = R.MdbList("k", transport=transport(log))
    assert (await m.fetch("movie", 550))[0]["label"] == "Rotten Tomatoes"
    await m.fetch("movie", 550)
    await m.fetch("tv", 1399)
    assert len(log) == 2  # second movie call came from the cache
    assert "/tmdb/movie/550" in log[0] and "/tmdb/show/1399" in log[1]


async def test_daily_limit_backs_off_and_bad_key_is_reported():
    log = []
    m = R.MdbList("k", transport=transport(log, status=429))
    assert await m.fetch("movie", 1) == []
    assert await m.fetch("movie", 2) == []
    assert len(log) == 1  # no hammering after a 429
    bad = R.MdbList("k", transport=transport([], status=401))
    try:
        await bad.fetch("movie", 1)
        raise AssertionError("expected MdbListError")
    except R.MdbListError:
        pass
    assert await R.MdbList("").fetch("movie", 1) == []


async def test_meta_includes_ratings(monkeypatch):
    log = []
    monkeypatch.setattr(main, "mdblist", R.MdbList("k", transport=transport(log)))
    monkeypatch.setattr(main.settings, "api_key", "")

    class NoTmdb:
        enabled = False
    monkeypatch.setattr(main, "tmdb", NoTmdb())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        r = (await c.get("/api/meta/movie/550")).json()
    assert [x["source"] for x in r["ratings"]][:2] == ["tomatoes", "popcorn"]
    assert "apikey" not in str(r)  # the key never leaves the bridge
