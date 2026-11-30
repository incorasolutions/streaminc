"""A downloaded subtitle is remembered per movie/episode, so playing again doesn't download it again."""
import httpx

from app import main
from app import subtitles as s


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_saved_subtitle_round_trip(monkeypatch, tmp_path):
    monkeypatch.setattr(s, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    (tmp_path / "subtitles").mkdir()
    (tmp_path / "subtitles" / "abc123.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nSalut\n", encoding="utf-8")
    async with client() as c:
        assert (await c.get("/api/subtitles/saved/movie/603")).json() == {"saved": None}
        # not downloaded -> refused
        assert (await c.put("/api/subtitles/saved/movie/603", json={"id": "nope"})).status_code == 404
        r = await c.put("/api/subtitles/saved/movie/603", json={"id": "abc123", "lang": "ro", "langName": "Romanian",
                                                                 "provider": "Subs.ro", "offset": 1500})
        assert r.json()["saved"]["offset"] == 1500
        got = (await c.get("/api/subtitles/saved/movie/603")).json()["saved"]
        assert (got["id"], got["lang"], got["offset"]) == ("abc123", "ro", 1500)
        # the file itself comes from the bridge's own copy (no subtitle site involved)
        assert "Salut" in (await c.get("/api/subtitles/file/abc123")).text
        # "off" is remembered too; other titles are separate
        await c.put("/api/subtitles/saved/episode/77", json={"off": True})
        assert (await c.get("/api/subtitles/saved/episode/77")).json()["saved"]["off"] is True
        assert (await c.get("/api/subtitles/saved/movie/604")).json() == {"saved": None}
