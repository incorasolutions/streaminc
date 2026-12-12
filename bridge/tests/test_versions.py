"""Versions and extras on the details page."""
import httpx

from app import main


async def test_versions_and_extras(monkeypatch, tmp_path):
    film = tmp_path / "Matrix (1999)"
    (film / "Featurettes").mkdir(parents=True)
    (film / "Deleted Scenes").mkdir()
    (film / "Matrix.mkv").write_bytes(b"x" * 10)
    (film / "Featurettes" / "Making.of.mkv").write_bytes(b"y" * 2000)
    (film / "Featurettes" / "notes.txt").write_text("no")
    (film / "Deleted Scenes" / "Lobby.mp4").write_bytes(b"z" * 3000)
    (tmp_path / "Other.mkv").write_bytes(b"q")
    m = {"id": 1, "tmdbId": 603, "hasFile": True, "movieFile": {
        "path": str(film / "Matrix.mkv"), "size": 10, "quality": {"quality": {"name": "Bluray-2160p"}},
        "mediaInfo": {"resolution": "3840x2160", "videoCodec": "x265", "videoDynamicRangeType": "HDR10",
                      "audioCodec": "EAC3", "audioChannels": 5.1}}}

    async def inlib(tid):
        return m if tid == 603 else None
    monkeypatch.setattr(main, "_movie_in_library", inlib)
    monkeypatch.setattr(main.settings, "api_key", "k")
    h = {"X-Api-Key": "k"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        d = (await c.get("/api/movie/603/versions", headers=h)).json()
        assert d["versions"][0]["quality"] == "Bluray-2160p" and d["versions"][0]["hdr"] == "HDR10"
        assert [(e["kind"], e["title"]) for e in d["extras"]] == [("Deleted scene", "Lobby"), ("Featurette", "Making of")]
        assert "path" not in d["extras"][0]
        r = await c.get("/stream/extra/603/1", headers=h)
        assert r.status_code in (200, 206) and r.content == b"y" * 2000
        assert (await c.get("/stream/extra/603/9", headers=h)).status_code == 404
        assert (await c.get("/api/movie/1/versions", headers=h)).json() == {"versions": [], "extras": []}
