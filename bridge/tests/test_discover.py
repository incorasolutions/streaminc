import httpx

from app import discover as d
from app.config import settings


def item(i, kind="movie", backdrop=True):
    base = {"id": i, "poster_path": f"/p{i}.jpg", "vote_average": 7.44, "genre_ids": [28, 35],
            "overview": "o", "popularity": i}
    if backdrop:
        base["backdrop_path"] = f"/b{i}.jpg"
    if kind == "movie":
        base.update(title=f"M{i}", release_date="2025-03-01")
    else:
        base.update(name=f"S{i}", first_air_date="2024-01-01")
    return base


def fake_tmdb():
    calls = []

    def handler(req: httpx.Request):
        p = req.url.path.removeprefix("/3")
        calls.append((p, dict(req.url.params)))
        if p == "/trending/all/day":
            res = [{**item(i), "media_type": "movie"} for i in range(1, 8)] + \
                  [{**item(100 + i, "tv"), "media_type": "tv"} for i in range(5)] + \
                  [{"id": 999, "media_type": "person"}]
        elif p.startswith("/discover/tv") or p.startswith("/tv/"):
            res = [item(200 + i, "tv") for i in range(12)]
        elif p == "/discover/movie" and req.url.params.get("with_watch_providers") == "8":
            res = []  # e.g. Netflix not available in region -> row still has tv items
        else:
            res = [item(300 + i) for i in range(25)] + [{"id": 5000, "title": "no poster"}]
        return httpx.Response(200, json={"results": res})

    t = d.Tmdb("k")
    t._client = httpx.AsyncClient(base_url="https://api.themoviedb.org/3", transport=httpx.MockTransport(handler))
    return t, calls


class Arr:
    def __init__(self, routes, enabled=True):
        self.routes, self.enabled = routes, enabled

    async def get(self, path, **kw):
        return self.routes[path]


async def test_build_home(monkeypatch):
    monkeypatch.setattr(settings, "tmdb_region", "RO")
    tmdb, calls = fake_tmdb()
    radarr = Arr({
        "/movie": [{"tmdbId": 301, "hasFile": True, "title": "Owned", "added": "2025-01-01"}],
        "/importlist/movie": [{"tmdbId": 77, "title": "Rec", "year": 2020,
                               "images": [{"coverType": "poster", "remoteUrl": "http://p"}]},
                              {"tmdbId": 78, "title": "No art", "images": []},
                              {"tmdbId": 301, "title": "Owned already"}],
    })
    sonarr = Arr({"/series": [{"tmdbId": 201, "tvdbId": 9201, "title": "Show",
                               "statistics": {"episodeFileCount": 3}, "added": "2025-02-01"}]})
    home = await d.build_home(tmdb, radarr, sonarr)

    titles = [r["title"] for r in home["rows"]]
    assert titles[0] == "Top 10 today" and "In cinemas now" in titles and "Top 10 series today" in titles
    assert sum(t.startswith("Popular on ") for t in titles) == 3
    assert any(t.startswith("Because you watched") for t in titles)
    assert titles[-1] == "Radarr recommends"
    top10 = home["rows"][0]
    assert top10["style"] == "top10" and len(top10["items"]) == 10
    assert all(r["items"] and len(r["items"]) <= 30 for r in home["rows"])
    assert "Popular movies" in titles and any(t.startswith("Best of the") for t in titles)
    assert 1 <= len(home["hero"]) <= 5 and all(h["fanart"] for h in home["hero"])

    allitems = [i for r in home["rows"] for i in r["items"]]
    owned = next(i for i in allitems if i["tmdbId"] == 301 and i["type"] == "movie")
    assert owned["hasFile"] and owned["inLibrary"]
    show = next(i for i in allitems if i["tmdbId"] == 201)
    assert show["type"] == "series" and show["id"] == 9201 and show["inLibrary"]
    other = next(i for i in allitems if i["type"] == "series" and i["tmdbId"] != 201)
    assert other["id"] is None  # resolved via /api/series/tmdb/{id} when opened
    assert all(i["poster"] for i in allitems)
    rec = next(r for r in home["rows"] if r["title"] == "Radarr recommends")
    assert [i["tmdbId"] for i in rec["items"]] == [77]
    assert ("/movie/now_playing", {"api_key": "k", "language": "en-US", "region": "RO"}) in calls


async def test_same_rows_all_day_cached():
    tmdb, calls = fake_tmdb()
    a = await d.build_home(tmdb, Arr({}, False), Arr({}, False))
    n = len(calls)
    b = await d.build_home(tmdb, Arr({}, False), Arr({}, False))
    assert [r["title"] for r in a["rows"]] == [r["title"] for r in b["rows"]]
    assert len(calls) == n  # TMDB responses cached


async def test_no_tmdb_key_still_has_radarr_row():
    home = await d.build_home(d.Tmdb(""), Arr({"/movie": [], "/importlist/movie": [
        {"tmdbId": 5, "title": "X", "images": [{"coverType": "poster", "remoteUrl": "http://p"}]}]}), Arr({}, False))
    assert [r["title"] for r in home["rows"]] == ["Radarr recommends"] and home["hero"] == []
