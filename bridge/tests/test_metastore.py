"""The library's metadata on the bridge (Emby-style): pictures kept once and served by the bridge, TMDB answers kept
on disk (used when TMDB is away), picture addresses on the bridge only for devices that ask, and the library scan."""
import asyncio
import os
import time

import httpx
from fastapi.testclient import TestClient

from app import discover, main, metastore

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 100


def fresh_store(tmp_path, monkeypatch, handler):
    st = metastore.Store(str(tmp_path / "metadata"))
    st._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(metastore, "store", st)
    monkeypatch.setattr(discover.Tmdb, "disk", st)
    return st


def test_addresses_rewritten_to_the_bridge():
    text = '{"poster": "https://image.tmdb.org/t/p/w342/abc.jpg", "still": "https://artworks.thetvdb.com/banners/e/1.jpg", "x": "https://example.com/a.jpg"}'
    out = metastore.to_bridge(text)
    assert '"/img/tmdb/w342/abc.jpg"' in out and '"/img/tvdb/banners/e/1.jpg"' in out and "https://example.com/a.jpg" in out


def test_picture_fetched_once_then_from_the_bridge(tmp_path, monkeypatch):
    calls = []
    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
    st = fresh_store(tmp_path, monkeypatch, handler)
    monkeypatch.setattr(main.settings, "api_key", "")
    c = TestClient(main.app)
    for _ in range(2):
        r = c.get("/img/tmdb/w342/abc.jpg")
        assert r.status_code == 200 and r.content == PNG and "immutable" in r.headers["cache-control"]
    assert calls == ["https://image.tmdb.org/t/p/w342/abc.jpg"]          # the internet once, then the bridge's copy
    assert os.path.isfile(os.path.join(st.img, "tmdb", "w342", "abc.jpg"))
    assert c.get("/img/tmdb/../../etc/passwd").status_code == 404 and c.get("/img/other/a.jpg").status_code == 404


def test_only_devices_that_ask_get_bridge_addresses(tmp_path, monkeypatch):
    fresh_store(tmp_path, monkeypatch, lambda req: httpx.Response(404))
    monkeypatch.setattr(main.settings, "api_key", "")
    async def fake_meta(kind, tmdb_id):
        return {"cast": [{"id": 1, "photo": "https://image.tmdb.org/t/p/w185/p.jpg"}]}
    @main.app.get("/api/_test_pictures")
    async def _t():
        return await fake_meta("movie", 1)
    c = TestClient(main.app)
    assert "https://image.tmdb.org" in c.get("/api/_test_pictures").text                       # TV, phone, PC: as before
    assert '"/img/tmdb/w185/p.jpg"' in c.get("/api/_test_pictures", headers={"X-Streaminc-Images": "bridge"}).text


def test_tmdb_answers_kept_on_disk_and_used_when_tmdb_is_away(tmp_path, monkeypatch):
    fresh_store(tmp_path, monkeypatch, lambda req: httpx.Response(404))
    calls = []
    def tmdb_handler(req):
        calls.append(req.url.path)
        if len(calls) > 1:
            raise httpx.ConnectError("away", request=req)
        return httpx.Response(200, json={"title": "Heat"})
    t = discover.Tmdb("k" * 32)
    t._client = httpx.AsyncClient(base_url="https://api.themoviedb.org/3", transport=httpx.MockTransport(tmdb_handler))
    assert asyncio.run(t.get("/movie/949", ttl=60)) == {"title": "Heat"}
    t2 = discover.Tmdb("k" * 32)                                     # a bridge restart: memory empty, disk kept
    t2._client = t._client
    assert asyncio.run(t2.get("/movie/949", ttl=60)) == {"title": "Heat"} and len(calls) == 1
    key = next(iter(t2._cache))
    metastore.store.tmdb_put(key, time.time() - 1, {"title": "Heat"})  # expired, and TMDB is away now
    t3 = discover.Tmdb("k" * 32)
    t3._client = t._client
    assert asyncio.run(t3.get("/movie/949", ttl=60)) == {"title": "Heat"}   # the bridge's copy, not an error


def test_library_scan_keeps_every_picture(tmp_path, monkeypatch):
    got = []
    def handler(req):
        got.append(str(req.url))
        return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
    st = fresh_store(tmp_path, monkeypatch, handler)

    class FakeArr:
        enabled = True
        def __init__(self, data): self.data = data
        async def get(self, path, **kw):
            return self.data[path]
    monkeypatch.setattr(main, "radarr", FakeArr({"/movie": [{"tmdbId": 949, "images": [{"coverType": "poster", "remoteUrl": "https://image.tmdb.org/t/p/original/p1.jpg"}]}]}))
    monkeypatch.setattr(main, "sonarr", FakeArr({"/series": [{"id": 5, "tvdbId": 81189, "images": [{"coverType": "poster", "remoteUrl": "https://artworks.thetvdb.com/banners/s.jpg"}]}],
                                                 "/episode": [{"images": [{"coverType": "screenshot", "remoteUrl": "https://artworks.thetvdb.com/banners/e1.jpg"}]}]}))
    monkeypatch.setattr(main.tmdb, "key", "")
    asyncio.run(main._scan_library())
    assert st.scan["done"] == 2 and st.scan["total"] == 2 and not st.scan["running"]
    assert sorted(got) == ["https://artworks.thetvdb.com/banners/e1.jpg", "https://artworks.thetvdb.com/banners/s.jpg",
                           "https://image.tmdb.org/t/p/original/p1.jpg"]
