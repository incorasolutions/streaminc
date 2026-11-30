import hashlib

import httpx

from app import main
from app import music as M

AUDIO = bytes(range(256)) * 40  # 10240 bytes


def fake_subsonic(password="secret", log=None):
    def ok(**body):
        return httpx.Response(200, json={"subsonic-response": {"status": "ok", "version": "1.16.1", "type": "aurral",
                                                               "serverVersion": "3.0", **body}})

    def handler(req: httpx.Request):
        q = req.url.params
        if log is not None:
            log.append(req.url.path)
        # Salted token login, like every Subsonic server: t = md5(password + s).
        if q.get("t") != hashlib.md5((password + q.get("s", "")).encode()).hexdigest() or "p" in q:
            return httpx.Response(200, json={"subsonic-response": {"status": "failed",
                                                                   "error": {"code": 40, "message": "Wrong username or password"}}})
        m = req.url.path.split("/")[-1].removesuffix(".view")
        if m == "ping":
            return ok()
        if m == "getAlbumList2":
            t = q["type"]
            if t == "frequent":
                return httpx.Response(200, json={"subsonic-response": {"status": "failed", "error": {"code": 0, "message": "no history"}}})
            return ok(albumList2={"album": [{"id": "al1", "name": "Abbey Road", "artist": "The Beatles", "artistId": "ar1",
                                             "year": 1969, "coverArt": "al-al1", "songCount": 17}]})
        if m == "getPlaylists":
            return ok(playlists={"playlist": [{"id": "p1", "name": "Road trip", "songCount": 2, "coverArt": "pl-p1"}]})
        if m == "getArtists":
            return ok(artists={"index": [{"name": "B", "artist": [{"id": "ar1", "name": "The Beatles", "albumCount": 1}]}]})
        if m == "getArtist":
            return ok(artist={"id": "ar1", "name": "The Beatles", "album": [{"id": "al1", "name": "Abbey Road", "year": 1969},
                                                                            {"id": "al0", "name": "Help!", "year": 1965}]})
        if m == "getAlbum":
            return ok(album={"id": "al1", "name": "Abbey Road", "artist": "The Beatles", "coverArt": "al-al1",
                             "song": [{"id": "s1", "title": "Come Together", "track": 1, "duration": 259, "albumId": "al1"},
                                      {"id": "s2", "title": "Something", "track": 2, "duration": 182, "albumId": "al1"}]})
        if m == "search3":
            return ok(searchResult3={"artist": [{"id": "ar1", "name": "The Beatles"}], "album": [], "song": [{"id": "s1", "title": "Come Together"}]})
        if m == "getLyricsBySongId":
            return ok(lyricsList={"structuredLyrics": [
                {"lang": "en", "synced": False, "line": [{"value": "plain"}]},
                {"lang": "en", "synced": True, "line": [{"start": 0, "value": "Here come old flat-top"}, {"start": 4100, "value": "He come grooving up slowly"}]}]})
        if m == "scrobble":
            return ok()
        if m == "stream":
            rng = req.headers.get("range")
            if rng:
                a = int(rng.split("=")[1].split("-")[0])
                return httpx.Response(206, content=AUDIO[a:], headers={"content-type": "audio/mpeg", "accept-ranges": "bytes",
                                      "content-range": f"bytes {a}-{len(AUDIO) - 1}/{len(AUDIO)}"})
            return httpx.Response(200, content=AUDIO, headers={"content-type": "audio/mpeg", "accept-ranges": "bytes"})
        if m == "getCoverArt":
            return httpx.Response(200, content=b"JPEG", headers={"content-type": "image/jpeg"})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def setup(monkeypatch, password="secret", log=None):
    monkeypatch.setattr(main, "music", M.Subsonic("http://music:3001", "me", password, transport=fake_subsonic(log=log)))
    monkeypatch.setattr(main.settings, "api_key", "")


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_home_rows_survive_a_failing_row(monkeypatch):
    setup(monkeypatch)
    async with client() as c:
        h = (await c.get("/api/music/home")).json()
    assert h["enabled"] and h["newest"][0]["name"] == "Abbey Road" and h["newest"][0]["cover"] == "/music/cover/al-al1?size=300"
    assert h["frequent"] == []  # that row failed; the others still show
    assert h["playlists"][0]["name"] == "Road trip"


async def test_browse_search_lyrics(monkeypatch):
    setup(monkeypatch)
    async with client() as c:
        assert (await c.get("/api/music/artists")).json()["artists"][0]["name"] == "The Beatles"
        art = (await c.get("/api/music/artist/ar1")).json()
        assert [a["name"] for a in art["albums"]] == ["Abbey Road", "Help!"]  # newest first
        album = (await c.get("/api/music/album/al1")).json()
        assert [s["title"] for s in album["songs"]] == ["Come Together", "Something"]
        assert (await c.get("/api/music/search", params={"q": "beat"})).json()["songs"][0]["id"] == "s1"
        ly = (await c.get("/api/music/lyrics/s1")).json()
        assert ly["synced"] is True and ly["lines"][1] == {"start": 4100, "text": "He come grooving up slowly"}
        assert (await c.post("/api/music/played/s1")).json() == {"ok": True}


async def test_stream_relay_supports_seeking_and_covers(monkeypatch):
    setup(monkeypatch)
    async with client() as c:
        full = await c.get("/music/stream/s1")
        assert full.status_code == 200 and full.content == AUDIO
        part = await c.get("/music/stream/s1", headers={"Range": "bytes=10000-"})
        assert part.status_code == 206 and part.content == AUDIO[10000:]
        assert part.headers["content-range"] == f"bytes 10000-{len(AUDIO) - 1}/{len(AUDIO)}"
        cover = await c.get("/music/cover/al-al1", params={"size": 600})
        assert cover.content == b"JPEG" and "max-age" in cover.headers["cache-control"]


async def test_wrong_password_and_optional(monkeypatch):
    monkeypatch.setattr(main, "music", M.Subsonic("http://music:3001", "me", "wrong", transport=fake_subsonic()))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        r = await c.get("/api/music/home")
        assert r.status_code == 502 and "Wrong username or password" in r.json()["detail"]
        monkeypatch.setattr(main, "music", M.Subsonic(""))
        assert (await c.get("/api/music/home")).json() == {"enabled": False}
        assert (await c.get("/api/music/artists")).status_code == 404


async def test_setup_test_button(monkeypatch):
    monkeypatch.setattr(main, "make_music", lambda s: M.Subsonic(s.music_url, s.music_user, s.music_pass,
                                                               transport=fake_subsonic()))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        r = (await c.post("/api/config/test/music",
                          json={"music_url": "http://music:3001", "music_user": "me", "music_pass": "secret"})).json()
    assert r["ok"] and "1 artists" in r["message"] and "aurral" in r["message"]
