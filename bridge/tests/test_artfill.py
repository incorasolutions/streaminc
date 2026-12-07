import asyncio
import datetime as dt

import httpx

from app import artfill
from app import discover as d
from tests.test_discover import Arr, fake_tmdb


def tmdb_with(handler):
    t = d.Tmdb("k")
    t._client = httpx.AsyncClient(base_url="https://api.themoviedb.org/3", transport=httpx.MockTransport(handler))
    return t


def handler(req: httpx.Request):
    p = req.url.path.removeprefix("/3")
    if p == "/movie/10":
        return httpx.Response(200, json={"id": 10, "poster_path": "/p10.jpg", "backdrop_path": "/b10.jpg", "overview": "Plot"})
    if p == "/find/9300" and req.url.params.get("external_source") == "tvdb_id":
        return httpx.Response(200, json={"tv_results": [{"id": 77}]})
    if p == "/find/tt0133093":
        return httpx.Response(200, json={"movie_results": [{"id": 603, "title": "The Matrix", "poster_path": "/m.jpg",
                                                            "release_date": "1999-03-31"}], "tv_results": []})
    if p == "/tv/77":
        return httpx.Response(200, json={"id": 77, "poster_path": "/p77.jpg", "backdrop_path": None, "overview": ""})
    return httpx.Response(404, json={})


async def test_fills_missing_pictures_and_plot():
    tmdb = tmdb_with(handler)
    cards = [
        {"type": "movie", "tmdbId": 10, "poster": None, "fanart": None, "overview": ""},
        {"type": "series", "id": 9300, "tvdbId": 9300, "tmdbId": None, "poster": None, "fanart": "http://f", "overview": "x"},
        {"type": "movie", "tmdbId": 11, "poster": "http://keep", "fanart": "http://keep", "overview": "keep"},
        {"type": "movie", "tmdbId": 404, "poster": None, "fanart": None, "overview": ""},  # unknown: left as is
    ]
    await artfill.fill(tmdb, cards)
    assert cards[0]["poster"].endswith("w342/p10.jpg") and cards[0]["fanart"].endswith("w1280/b10.jpg")
    assert cards[0]["overview"] == "Plot"
    assert cards[1]["poster"].endswith("/p77.jpg") and cards[1]["fanart"] == "http://f" and cards[1]["tmdbId"] == 77
    assert cards[2]["poster"] == "http://keep"
    assert cards[3]["poster"] is None


async def test_slow_lookups_do_not_hold_the_answer():
    async def slow(req):
        await asyncio.sleep(1)
        return handler(req)
    tmdb = tmdb_with(slow)
    cards = [{"type": "movie", "tmdbId": 10, "poster": None, "fanart": None, "overview": ""}]
    t = asyncio.get_running_loop().time()
    await artfill.fill(tmdb, cards, wait=0.05)
    assert asyncio.get_running_loop().time() - t < 0.5 and cards[0]["poster"] is None
    await asyncio.gather(*artfill._background)  # finishes in the background, warming the cache
    assert cards[0]["poster"]


async def test_no_key_no_lookups():
    cards = [{"type": "movie", "tmdbId": 10, "poster": None}]
    assert await artfill.fill(d.Tmdb(""), cards) == cards


async def test_by_imdb_id():
    tmdb = tmdb_with(handler)
    hit = await d.by_imdb(tmdb, Arr({"/movie": [{"tmdbId": 603, "hasFile": True, "title": "The Matrix"}]}), Arr({}, False), "tt0133093")
    assert [m["title"] for m in hit["movies"]] == ["The Matrix"] and hit["series"] == []
    assert hit["movies"][0]["inLibrary"] and not hit["movies"][0]["upcoming"]


async def test_upcoming_rows():
    tmdb, calls = fake_tmdb()
    home = await d.build_home(tmdb, Arr({}, False), Arr({}, False))
    titles = [r["title"] for r in home["rows"]]
    assert "Most anticipated movies" in titles and "Upcoming series" in titles
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    assert any(p == "/discover/movie" and q.get("primary_release_date.gte") == tomorrow for p, q in calls)
    assert any(p == "/discover/tv" and q.get("first_air_date.gte") == tomorrow for p, q in calls)
