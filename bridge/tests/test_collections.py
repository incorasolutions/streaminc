import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import collections as colls
from app import main

TODAY = dt.date(2026, 12, 10)
COLL = {"id": 87359, "name": "Mission: Impossible Collection", "overview": "Ethan Hunt.", "poster_path": "/p.jpg",
        "backdrop_path": "/b.jpg", "parts": [
            {"id": 3, "title": "MI 3", "release_date": "2006-05-03"},
            {"id": 1, "title": "MI", "release_date": "1996-05-22"},
            {"id": 9, "title": "MI 9", "release_date": "2027-05-21"},
            {"id": 2, "title": "MI 2", "release_date": "2000-05-24"}]}
HAVE = {1, 3}


def card(p):
    return {"type": "movie", "id": p["id"], "tmdbId": p["id"], "title": p["title"], "hasFile": p["id"] in HAVE}


def test_library_collections_counts_films_on_disk():
    movies = [{"collection": {"tmdbId": 5}, "hasFile": True}, {"collection": {"tmdbId": 5}, "hasFile": True},
              {"collection": {"tmdbId": 6}, "hasFile": False}, {"hasFile": True}]
    assert colls.library_collections(movies) == {5: 2}


def test_page_orders_by_release_and_lists_missing():
    p = colls.page(COLL, card, TODAY)
    assert [c["title"] for c in p["items"]] == ["MI", "MI 2", "MI 3", "MI 9"]       # not out yet: last
    assert p["have"] == 2 and p["total"] == 3 and p["caption"] == "2 of 3 on your server"
    assert p["missing"] == [{"tmdbId": 2, "title": "MI 2"}]                         # the unreleased one isn't missing
    assert p["items"][-1]["caption"] == "Coming 2027-05-21"
    assert p["poster"].endswith("w342/p.jpg") and p["fanart"].endswith("w1280/b.jpg")


def test_home_row_started_and_incomplete_closest_first():
    a = colls.page(COLL, card, TODAY)                                             # 2 of 3
    done = {**a, "title": "Done", "missing": []}
    none = {**a, "title": "None", "have": 0}
    b = {**a, "title": "Half", "have": 1, "total": 4, "missing": [{}, {}, {}]}
    row = colls.home_row([b, done, none, a])
    assert [c["title"] for c in row] == ["Mission: Impossible Collection", "Half"]
    assert row[0]["type"] == "collection" and row[0]["caption"] == "2 of 3 on your server"


def test_get_the_missing_ones(monkeypatch):
    asked = []

    async def page(cid, library=None):
        return colls.page(COLL, card, TODAY)

    async def req(body):
        asked.append(body.tmdbId)
        return {}
    monkeypatch.setattr(main, "_collection_page", page)
    monkeypatch.setattr(main, "make_request", req)
    monkeypatch.setattr(main.settings, "api_key", "k")
    monkeypatch.setattr(type(main.tmdb), "enabled", property(lambda self: True))
    monkeypatch.setattr(main.radarr, "enabled", True)
    c = TestClient(main.app)
    r = c.post("/api/collection/87359/get", headers={"X-Api-Key": "k"})
    assert r.status_code == 200 and r.json()["requested"] == ["MI 2"] and asked == [2]
    r = c.get("/api/collection/87359", headers={"X-Api-Key": "k"})
    assert r.status_code == 200 and r.json()["title"] == "Mission: Impossible Collection"
