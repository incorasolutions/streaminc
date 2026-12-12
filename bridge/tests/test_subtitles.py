import io
import zipfile

import httpx

from app import subtitles as s
from app.config import settings


def test_decode_cp1250_romanian():
    raw = "Bună ziua, ştiu".encode("cp1250")
    assert s.decode(raw, "ro") == "Bună ziua, ştiu"
    assert s._fix_romanian("ştiu ţară") == "știu țară"
    assert s.decode("é".encode("utf-8"), "fr") == "é"
    assert s.decode(b"\xef\xbb\xbfhi", "en") == "hi"


def test_vtt_to_srt():
    vtt = "WEBVTT\n\n00:01.000 --> 00:02.500 align:start\nHello\n\n01:00:03.000 --> 01:00:04.000\nBye\n"
    out = s.to_srt(vtt)
    assert out.startswith("1\n00:00:01,000 --> 00:00:02,500\nHello")
    assert "2\n01:00:03,000 --> 01:00:04,000\nBye" in out


def test_zip_prefers_srt():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("readme.txt", "x")
        z.writestr("a.sub", "y" * 50)
        z.writestr("Movie.srt", "1\n00:00:01,000 --> 00:00:02,000\nok\n")
    data, name = s._pick_from_zip(buf.getvalue())
    assert name == "Movie.srt"


def test_addon_bases(monkeypatch):
    monkeypatch.setattr(settings, "subtitle_addons",
                        "https://a.example/manifest.json\nstremio://b.example/cfg/manifest.json")
    assert s.addon_bases() == ["https://a.example", "https://b.example/cfg"]


async def test_search_and_fetch_sorted_by_language(monkeypatch, tmp_path):
    monkeypatch.setattr(s, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "subtitle_addons", "https://subs.example/manifest.json")
    srt_ro = "1\r\n00:00:01,000 --> 00:00:02,000\r\nBună\r\n".encode("cp1250")

    def handler(req):
        p = req.url.path
        if p.endswith("manifest.json"):
            return httpx.Response(200, json={"name": "Fake subs"})
        if "/subtitles/movie/tt1" in p:
            return httpx.Response(200, json={"subtitles": [
                {"id": "1", "url": "https://subs.example/f/en", "lang": "eng", "subtitleFileName": "Film.2020.WEB.srt"},
                {"id": "2", "url": "https://subs.example/f/ro", "lang": "rum", "subtitleFileName": "Film.2020.1080p.WEB.srt"},
            ]})
        if p == "/f/ro":
            return httpx.Response(200, content=srt_ro)
        return httpx.Response(404)

    monkeypatch.setattr(s, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    from app import providers
    providers._addons.clear()
    s._list_cache.clear()
    found = await s.search(s.Query(kind="movie", imdb_id="tt1", filename="Film.2020.1080p.WEB.mkv",
                                   languages=["ro", "en"]))
    assert [f["lang"] for f in found] == ["ro", "en"] and found[0]["provider"] == "Fake subs"
    text, mime = await s.fetch(found[0]["id"])
    assert mime == "application/x-subrip" and "Bună" in text and "\r" not in text
    assert (tmp_path / "subtitles" / (found[0]["id"] + ".srt")).exists()


async def test_custom_provider_is_used(monkeypatch, tmp_path):
    from app import providers
    from app.providers.base import Found, Provider

    class Mine(Provider):
        name = "My site"

        async def search(self, q):
            assert q.imdb_id == "tt9" and q.season == 1 and q.episode == 2
            return [Found(url="https://my.example/1", lang="Romanian", label="Show.S01E02.srt")]

        async def download(self, item):
            return "1\n00:00:01,000 --> 00:00:02,000\nSalut\n".encode()

    monkeypatch.setattr(s, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "subtitle_addons", "")
    monkeypatch.setattr(providers, "CUSTOM_PROVIDERS", [Mine])
    s._list_cache.clear()
    found = await s.search(s.Query(kind="series", imdb_id="tt9", season=1, episode=2, languages=["ro"]))
    assert found[0]["provider"] == "My site" and found[0]["lang"] == "ro"
    text, _ = await s.fetch(found[0]["id"])
    assert "Salut" in text


async def test_rate_limit_is_explained_and_remembered(monkeypatch, tmp_path):
    import httpx as hx

    def handler(req):
        p = req.url.path
        if p.endswith("manifest.json"):
            return hx.Response(200, json={"name": "OpenSubtitles v3"})
        if "/subtitles/" in p:
            return hx.Response(200, json={"subtitles": [
                {"url": "https://subs.example/f/a", "lang": "rum", "subtitleFileName": "A.srt"},
                {"url": "https://subs.example/f/b", "lang": "rum", "subtitleFileName": "B.srt"}]})
        return hx.Response(402, text="Payment Required")

    from app import providers
    providers._addons.clear()
    monkeypatch.setattr(s, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings, "subtitle_addons", "https://subs.example/manifest.json")
    monkeypatch.setattr(s, "_http", hx.AsyncClient(transport=hx.MockTransport(handler)))
    s._list_cache.clear()
    s._limited.clear()
    found = await s.search(s.Query(kind="movie", imdb_id="tt1", languages=["ro"]))
    assert not found[0]["limited"]
    try:
        await s.fetch(found[0]["id"])
        raise AssertionError("expected SubtitleError")
    except s.SubtitleError as e:
        assert "daily download limit" in str(e) and "OpenSubtitles v3" in str(e)
    again = await s.search(s.Query(kind="movie", imdb_id="tt1", languages=["ro"]))
    assert all(x["limited"] for x in again)


def test_microdvd_converted_to_srt():
    sub = "{1}{1}25\n{100}{150}{Y:i}Hello|world\n{200}{250}Bye\n"
    out = s.to_srt(sub)
    assert out.startswith("1\n00:00:04,000 --> 00:00:06,000\nHello\nworld")
    assert "2\n00:00:08,000 --> 00:00:10,000\nBye" in out


async def test_http_download_route_is_not_mistaken_for_search(monkeypatch, tmp_path):
    """Regression: GET /api/subtitles/file/<id> used to hit the search route -> HTTP 422."""
    import httpx as hx

    from app import main

    async def fake_fetch(sid):
        assert sid == "abc123def4567890"
        return "1\n00:00:01,000 --> 00:00:02,000\nSalut\n", "application/x-subrip"

    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.subs, "fetch", fake_fetch)
    async with hx.AsyncClient(transport=hx.ASGITransport(app=main.app), base_url="http://t") as c:
        r = await c.get("/api/subtitles/file/abc123def4567890")
        assert r.status_code == 200 and "Salut" in r.text
        r = await c.get("/api/subtitles/file/abc123def4567890", params={"offset": 500})
        assert r.status_code == 200 and "00:00:01,500" in r.text
        # the search route still works for numeric ids (fails later on missing Radarr, not with 422)
        r = await c.get("/api/subtitles/movie/notanumber")
        assert r.status_code == 404


async def test_grouped_by_service_romanian_sites_first(monkeypatch):
    """Within a language the list is grouped by service (Subs.ro, Titrari.ro, RegieLive, Subtitrari-noi.ro,
    OpenSubtitles, then the others), best match first inside each; "group" names the section."""
    from app.providers.base import Found, Provider

    class P(Provider):
        def __init__(self, name, rows):
            self.name, self.rows = name, rows
        async def search(self, q):
            return [Found(url=f"https://{self.name}/{lng}/{lab}", lang=lng, label=lab) for lng, lab in self.rows]

    provs = [P("OpenSubtitles v3", [("ro", "Film.2020.WEB"), ("en", "Film.2020.WEB")]),
             P("Zeta subs", [("ro", "Film.2020.1080p.WEB")]),
             P("Titrari.ro", [("ro", "Film.2020.DVD"), ("ro", "Film.2020.1080p.WEB")]),
             P("Subs.ro", [("ro", "Film.2020.BluRay")])]
    monkeypatch.setattr(s, "all_providers", lambda http: provs)
    monkeypatch.setattr(s, "_limited", {})          # no service over its daily limit here
    s._list_cache.clear()
    found = await s.search(s.Query(kind="movie", imdb_id="tt7", filename="Film.2020.1080p.WEB.mkv", languages=["ro", "en"]))
    assert [(f["provider"], f["lang"]) for f in found] == [
        ("Subs.ro", "ro"), ("Titrari.ro", "ro"), ("Titrari.ro", "ro"), ("OpenSubtitles v3", "ro"), ("Zeta subs", "ro"),
        ("OpenSubtitles v3", "en")]
    assert found[1]["label"] == "Film.2020.1080p.WEB" and found[0]["group"].endswith("· Subs.ro")   # best match first


def test_file_hash_matches_opensubtitles(tmp_path):
    import struct
    p = tmp_path / "v.mkv"
    data = bytearray(200000)
    struct.pack_into("<Q", data, 0, 7)
    struct.pack_into("<Q", data, 200000 - 8, 5)
    p.write_bytes(bytes(data))
    assert s.file_hash(str(p)) == f"{200000 + 7 + 5:016x}"
    small = tmp_path / "s.mkv"
    small.write_bytes(b"x" * 100)
    assert s.file_hash(str(small)) == "" and s.file_hash(str(tmp_path / "missing")) == ""
