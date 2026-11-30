import json

import httpx

from app import main
from app import music_requests as R


def fake_aurral(log=None):
    def handler(req: httpx.Request):
        key = req.headers.get("x-api-key")
        if key not in ("user-key", "admin-key"):
            return httpx.Response(401, json={"error": "Unauthorized"})
        p, m = req.url.path, req.method
        if log is not None:
            log.append((m, p, req.content.decode() if req.content else None))
        if p == "/api/health":
            return httpx.Response(200, json={"appVersion": "3.0"})
        if p == "/api/search" and req.url.params["scope"] == "artist":
            return httpx.Response(200, json={"items": [{"id": "ar-1", "name": "Northwind Quartet", "image": "/api/image-proxy?u=1",
                                                        "genres": ["folk"], "inLibrary": False}]})
        if p == "/api/search":
            return httpx.Response(200, json={"items": [
                {"id": "al-1", "title": "Northern Songs", "artistName": "Northwind Quartet", "artistMbid": "ar-1",
                 "releaseDate": "2024-03-01", "primaryType": "Album", "coverUrl": "https://covers/al-1.jpg"},
                {"id": "al-x", "title": "Other", "artistName": "Someone", "artistMbid": "ar-9", "primaryType": "Album"}]})
        if p == "/api/library/albums/request" and m == "POST":
            if key == "admin-key":
                return httpx.Response(403, json={"error": "Forbidden"})
            body = json.loads(req.content)
            assert set(body) == {"albumMbid", "albumName", "artistMbid", "artistName"}
            return httpx.Response(201, json={"album": {"id": 42}, "albumStatus": {"status": "queued", "counts": {"total": 10}}})
        if p == "/api/library/albums/42/status":
            return httpx.Response(200, json={"status": "downloading", "counts": {"total": 10, "available": 3}})
        if p == "/api/library/artists/ar-1" and m == "PUT":
            return httpx.Response(200, json={"ok": True})
        if p.startswith("/api/library/artists/ar-1"):
            return httpx.Response(404, json={"error": "not in library"})
        if p == "/api/image-proxy":
            return httpx.Response(200, content=b"IMG", headers={"content-type": "image/jpeg"})
        return httpx.Response(404, json={"error": "no"})
    return httpx.MockTransport(handler)


def setup(monkeypatch, tmp_path, key="user-key", log=None):
    monkeypatch.setattr(main, "music_req", R.AurralRequests("http://aurral:3001", key, transport=fake_aurral(log)))
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_search_request_follow_status(monkeypatch, tmp_path):
    log = []
    setup(monkeypatch, tmp_path, log=log)
    async with client() as c:
        cat = (await c.get("/api/music/catalog", params={"q": "northwind"})).json()
        assert cat["artists"][0]["image"] == "/music/aurral/api/image-proxy?u=1"  # relayed: the key stays on the bridge
        al = cat["albums"][0]
        assert (al["foreignAlbumId"], al["foreignArtistId"], al["year"]) == ("al-1", "ar-1", "2024")
        r = (await c.post("/api/music/request", json={"kind": "album", "id": "al-1", "title": "Northern Songs",
                                                       "artist": "Northwind Quartet", "artistId": "ar-1"})).json()
        assert r["state"] == "searching" and r["libraryId"] == 42
        st = (await c.get("/api/music/requests")).json()["requests"][0]
        assert st["status"] == "3 of 10 tracks" and st["state"] == "downloading"
        assert (await c.post("/api/music/request", json={"kind": "artist", "id": "ar-1"})).json()["state"] == "following"
        put = [x for x in log if x[0] == "PUT"][0]
        assert json.loads(put[2]) == {"monitoring": {"monitored": True, "useDefault": False,
                                                     "rules": {"catalog": "none", "newReleases": True}}}
        page = (await c.get("/api/music/catalog/artist/ar-1")).json()
        assert [a["foreignAlbumId"] for a in page["albums"]] == ["al-1"]  # only this artist's albums
        img = await c.get("/music/aurral/api/image-proxy", params={"u": "1"})
        assert img.content == b"IMG"


async def test_admin_key_explained(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, key="admin-key")
    async with client() as c:
        r = await c.post("/api/music/request", json={"kind": "album", "id": "al-1", "title": "T", "artist": "A", "artistId": "ar-1"})
    assert r.status_code == 502 and "personal key" in r.json()["detail"]


async def test_requests_off_without_key(monkeypatch):
    monkeypatch.setattr(main.settings, "music_url", "http://aurral:3001")
    monkeypatch.setattr(main.settings, "music_api_key", "")
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main, "music_req", main.make_music_requests(main.settings))
    assert not main.music_req.enabled
    async with client() as c:
        assert (await c.get("/api/music/catalog", params={"q": "x"})).status_code == 404
        assert (await c.get("/api/music/requests")).json() == {"requests": []}
