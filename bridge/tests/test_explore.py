"""What to watch: JustWatch-style filters on top of TMDB discover."""
from app import discover as d
from app.config import settings

from .test_discover import Arr, fake_tmdb


def owned():
    return (Arr({"/movie": [{"tmdbId": 301, "hasFile": True, "title": "Owned", "added": "2025-01-01"}]}),
            Arr({"/series": []}))


async def test_filters_map_to_tmdb(monkeypatch):
    monkeypatch.setattr(settings, "tmdb_region", "RO")
    tmdb, calls = fake_tmdb()
    radarr, sonarr = owned()
    out = await d.explore(tmdb, radarr, sonarr, "movie", "top", genre=35, decade=1990, rating=7, service=337, page=2)
    path, p = calls[-1]
    assert path == "/discover/movie"
    assert p["with_genres"] == "35" and p["with_watch_providers"] == "337" and p["watch_region"] == "RO"
    assert p["primary_release_date.gte"] == "1990-01-01" and p["primary_release_date.lte"] == "1999-12-31"
    assert p["sort_by"] == "vote_average.desc" and float(p["vote_average.gte"]) == 7 and p["page"] == "2"
    assert out["items"] and out["items"][0]["title"] == "M300"
    assert next(c for c in out["items"] if c["tmdbId"] == 301)["hasFile"]  # marked as on your server


async def test_series_new_and_trending(monkeypatch):
    tmdb, calls = fake_tmdb()
    radarr, sonarr = owned()
    out = await d.explore(tmdb, radarr, sonarr, "series", "new")
    path, p = calls[-1]
    assert path == "/discover/tv" and p["sort_by"] == "first_air_date.desc" and "first_air_date.lte" in p
    assert out["items"][0]["type"] == "series"
    await d.explore(tmdb, radarr, sonarr, "movie", "trending")
    assert calls[-1][0] == "/trending/movie/week"  # plain trending uses the trending list


def test_options():
    o = d.explore_options()
    assert {"popular", "new", "top", "gems", "trending"} == {s["id"] for s in o["sorts"]}
    assert any(g["name"] == "Comedy" for g in o["genres"]["movie"]) and o["services"][0]["name"] == "Netflix"
