import httpx

from app import main
from app import music_requests as R


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


def test_parse_lrc():
    lines = R.parse_lrc("[00:01.50] Hello\n[00:04.00][01:00.25] Again\nno stamp")
    assert lines == [{"start": 1500, "text": "Hello"}, {"start": 4000, "text": "Again"}, {"start": 60250, "text": "Again"}]


async def test_lrclib_synced_then_without_album():
    calls = []

    def handler(req):
        calls.append(dict(req.url.params))
        if "album_name" in req.url.params:
            return httpx.Response(404)
        return httpx.Response(200, json={"syncedLyrics": "[00:00.00] First light\n[00:04.10] Ships"})
    got = await R.lrclib("Northwind", "Song", "Album", 200, transport=httpx.MockTransport(handler))
    assert got["synced"] and got["lines"][1] == {"start": 4100, "text": "Ships"} and got["source"] == "LRCLIB"
    assert len(calls) == 2 and "album_name" not in calls[1]  # retried without the album name


async def test_lyrics_fall_back_to_lrclib(monkeypatch):
    class Music:
        enabled = True

        async def lyrics(self, song_id):
            return {}

        async def song(self, song_id):
            return {"artist": "A", "title": "T", "album": "B", "duration": 100}
    monkeypatch.setattr(main, "music", Music())
    monkeypatch.setattr(main.settings, "api_key", "")

    async def fake_lrclib(artist, title, album="", duration=None):
        return {"synced": True, "lines": [{"start": 0, "text": f"{artist}-{title}"}], "source": "LRCLIB"}
    monkeypatch.setattr(main.mreq, "lrclib", fake_lrclib)
    async with client() as c:
        r = (await c.get("/api/music/lyrics/s1")).json()
    assert r["lines"][0]["text"] == "A-T" and r["source"] == "LRCLIB"
