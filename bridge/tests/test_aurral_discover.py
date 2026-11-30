"""aurral's Discover page on the TV (playlists, releases, news, artists) and its songs relayed by the bridge."""
import httpx

from app import main
from app import music_requests as R

REC = [{"id": f"ar-{i}", "name": f"Artist {i}", "tags": ["indie rock" if i % 2 else "soul"], "image": f"/api/image-proxy?u={i}"}
       for i in range(30)]


def fake_aurral(log):
    def handler(req: httpx.Request):
        if req.headers.get("x-api-key") != "user-key":
            return httpx.Response(401, json={"error": "Unauthorized"})
        p, m = req.url.path, req.method
        log.append((m, p, dict(req.url.params), req.headers.get("range")))
        if p == "/api/discover/playlists/made-for-you":
            return httpx.Response(200, json={"discovery": [{"provider": "discovery", "id": "new-to-you", "name": "New to You",
                                                            "trackCount": 30, "artworkUrl": "/api/discover/playlists/discovery/new-to-you/cover?v=a1"}],
                                             "mixes": []})
        if p == "/api/discover/playlists":
            return httpx.Response(200, json={"forYou": [{"provider": "deezer", "id": "123", "name": "10s Pop", "trackCount": 100,
                                                         "artworkUrl": "https://cdn.deezer/10s.jpg"}], "categories": []})
        if p == "/api/library/recent-releases":
            return httpx.Response(200, json=[{"mbid": "rg-1", "title": "No Punctuation", "artistName": "beabadoobee",
                                              "artistMbid": "ar-b", "releaseDate": "2026-11-19", "coverUrl": "https://c/rg-1.jpg"}])
        if p == "/api/news":
            return httpx.Response(200, json={"articles": [{"title": "Festival announced", "source": "NME",
                                                           "publishedAt": "2026-11-22T10:00:00Z", "imageUrl": None}]})
        if p == "/api/discover/trending":
            return httpx.Response(500, json={"error": "charts not ready"})  # one broken part doesn't break the page
        if p == "/api/discover":
            return httpx.Response(200, json={"recommendations": REC, "globalTop": [], "topGenres": ["indie rock", "jazz"]})
        if p == "/api/discover/playlists/discovery/new-to-you":
            return httpx.Response(200, json={"name": "New to You", "curator": "Aurral", "libraryPlaylistId": None, "tracks": [
                {"artistName": "A", "trackName": "Owned song", "durationMs": 200000,
                 "owned": {"id": "77", "streamPath": "/library/stream/5/77", "durationMs": 201000}},
                {"artistName": "B", "trackName": "Not yet", "preview_url": "/api/deezer/preview?artist=B&track=Not+yet"},
                {"artistName": "C", "trackName": "No audio at all"}]})
        if p == "/api/discover/playlists/discovery/new-to-you/library" and m == "POST":
            return httpx.Response(200, json={"id": 9})
        if p == "/api/library/stream/5/77":
            rng = req.headers.get("range")
            return httpx.Response(206 if rng else 200, content=b"FLAC", headers={"content-type": "audio/flac",
                                                                                   "accept-ranges": "bytes"})
        if p == "/api/deezer/preview":
            return httpx.Response(302, headers={"location": "https://cdnt-preview.dzcdn.net/clip.mp3?hdnea=x"})
        if p == "/api/discover/playlists/discovery/new-to-you/cover":
            return httpx.Response(200, content=b"COVER", headers={"content-type": "image/webp"})
        return httpx.Response(404, json={"error": "no"})
    return httpx.MockTransport(handler)


def setup(monkeypatch, log):
    monkeypatch.setattr(main, "music_req", R.AurralRequests("http://aurral:3001", "user-key", transport=fake_aurral(log)))
    monkeypatch.setattr(main.settings, "api_key", "")


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_discover_page(monkeypatch):
    log = []
    setup(monkeypatch, log)
    async with client() as c:
        d = (await c.get("/api/music/discover")).json()
    assert d["madeForYou"][0] == {"id": "discovery:new-to-you", "name": "New to You", "subtitle": "30 tracks",
                                  "cover": "/music/aurral/api/discover/playlists/discovery/new-to-you/cover?v=a1"}
    assert d["playlists"][0]["id"] == "deezer:123" and d["playlists"][0]["cover"] == "https://cdn.deezer/10s.jpg"
    rel = d["releases"][0]
    assert (rel["foreignAlbumId"], rel["foreignArtistId"], rel["releaseDate"]) == ("rg-1", "ar-b", "2026-11-19")
    assert d["news"][0]["source"] == "NME"
    assert len(d["recommended"]) == 12 and d["recommended"][0]["image"] == "/music/aurral/api/image-proxy?u=0"
    # "Because you like" rows only use artists not already shown, and only genres with enough artists
    assert [g["title"] for g in d["genres"]] == ["Because you like indie rock"]
    assert not {a["id"] for a in d["genres"][0]["artists"]} & {a["id"] for a in d["recommended"]}
    assert "trending" not in d


async def test_discover_off_without_key(monkeypatch):
    monkeypatch.setattr(main, "music_req", R.AurralRequests("http://aurral:3001", ""))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        assert (await c.get("/api/music/discover")).json() == {"enabled": False}


async def test_playlist_songs_audio_and_get(monkeypatch):
    log, deezer = [], []
    setup(monkeypatch, log)

    def cdn(req: httpx.Request):
        assert req.url.host == "cdnt-preview.dzcdn.net"
        deezer.append(req.headers.get("x-api-key"))
        return httpx.Response(200, content=b"MP3CLIP", headers={"content-type": "audio/mpeg"})
    monkeypatch.setattr(main, "_PLAIN_TRANSPORT", httpx.MockTransport(cdn))
    async with client() as c:
        pl = (await c.get("/api/music/discover/playlist/discovery:new-to-you")).json()
        assert (pl["total"], pl["owned"], pl["saved"]) == (3, 1, False)
        full, prev = pl["songs"]  # the song with no audio at all is left out
        assert full["stream"] == "/music/aurral-audio/api/library/stream/5/77" and not full["preview"] and full["duration"] == 201
        assert prev["stream"].startswith("/music/aurral-audio/api/deezer/preview") and prev["preview"]
        # full song: relayed with seeking, key kept on the bridge
        r = await c.get(full["stream"], headers={"Range": "bytes=0-"})
        assert r.status_code == 206 and r.content == b"FLAC" and r.headers["accept-ranges"] == "bytes"
        assert [x[3] for x in log if x[1] == "/api/library/stream/5/77"] == ["bytes=0-"]
        # preview: aurral points to Deezer; the bridge fetches the clip without any key
        r = await c.get(prev["stream"])
        assert r.status_code == 200 and r.content == b"MP3CLIP"
        assert deezer == [None]
        assert [x[2] for x in log if x[1] == "/api/deezer/preview"] == [{"artist": "B", "track": "Not yet"}]
        # playlist cover keeps its query
        cov = await c.get("/music/aurral/api/discover/playlists/discovery/new-to-you/cover", params={"v": "a1"})
        assert cov.content == b"COVER"
        assert (await c.post("/api/music/discover/playlist/discovery:new-to-you/get")).json() == {"state": "saved"}
        assert ("POST", "/api/discover/playlists/discovery/new-to-you/library", {}, None) in log


async def test_only_audio_paths_relayed(monkeypatch):
    setup(monkeypatch, [])
    async with client() as c:
        assert (await c.get("/music/aurral-audio/api/users/me")).status_code == 404
        assert (await c.get("/api/music/discover/playlist/evil:x")).status_code == 502
        assert (await c.get("/api/music/discover/playlist/deezer:..%2F..%2Fapi")).status_code in (404, 502)
