"""Romanian subtitle providers, tested against saved pages from the real sites."""
import io
import os
import zipfile

import httpx

from app import subtitles as s
from app.providers.base import Query
from app.providers.romanian import RegieLive, SubsRo, SubtitrariNoi, TitrariRo

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def page(name):
    return open(os.path.join(FIX, name), "rb").read()


async def test_titrari_matches_imdb_and_builds_download_link():
    def handler(req):
        assert "cautare" in str(req.url) and "Matrix" in req.url.params["z2"]
        return httpx.Response(200, content=page("titrari_search.html"))

    p = TitrariRo(client(handler))
    found = await p.search(Query(kind="movie", imdb_id="tt10838180", title="The Matrix Resurrections"))
    assert len(found) == 1
    assert found[0].url == "https://www.titrari.ro/get.php?id=142169"
    assert "Matrix Resurrections" in found[0].label and "RETAIL" in found[0].label and found[0].lang == "ro"
    assert await p.search(Query(kind="movie", imdb_id="tt0000001", title="The Matrix Resurrections")) == []


async def test_subtitrarinoi_matches_imdb():
    def handler(req):
        assert req.method == "POST"
        return httpx.Response(200, content=page("subtitrarinoi_search.html"))

    p = SubtitrariNoi(client(handler))
    found = await p.search(Query(kind="movie", imdb_id="tt0234215", title="The Matrix Reloaded"))
    assert len(found) == 1 and found[0].url.startswith("https://www.subtitrari-noi.ro/41429-")
    assert "Matrix Reloaded" in found[0].label
    assert await p.search(Query(kind="movie", imdb_id="tt0133093", title="The Matrix")) == []


async def test_regielive_flow_with_season_page():
    # Same shape as the real page: alt text is "Title (Year)"
    search = ('<div class="imagine"><a href="https://subtitrari.regielive.ro/el-camino-1/">'
              '<img alt="El Camino: A Breaking Bad Movie (2019)" src="x"></a><span class="tag-an"></span></div>'
              '<div class="imagine"><a href="https://subtitrari.regielive.ro/breaking-bad-12/">'
              '<img alt="Breaking Bad (2008)" src="x"></a><span class="tag-an"></span></div>')
    season = ('<li class="subtitrare" id="s1">Breaking.Bad.S01E03.720p.srt</a>'
              '<a href="https://subtitrari.regielive.ro/descarca-111.html">x</a></li>'
              '<li class="subtitrare" id="s2">Breaking.Bad.S01E04.720p.srt</a>'
              '<a href="https://subtitrari.regielive.ro/descarca-222.html">x</a></li>')
    seen = []

    def handler(req):
        seen.append(str(req.url))
        if "cauta.html" in str(req.url):
            return httpx.Response(200, text=search)
        if str(req.url).endswith("/breaking-bad-12/sezonul-1/"):
            return httpx.Response(200, text=season)
        if str(req.url).endswith("descarca-111.zip"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("Breaking.Bad.S01E03.srt", "1\n00:00:01,000 --> 00:00:02,000\nSalut\n")
            return httpx.Response(200, content=buf.getvalue())
        return httpx.Response(404)

    p = RegieLive(client(handler))
    found = await p.search(Query(kind="series", imdb_id="tt0903747", title="Breaking Bad", year=2008, season=1, episode=3))
    assert [f.label for f in found] == ["Breaking.Bad.S01E03.720p.srt"]
    data = await p.download(found[0])
    assert data[:2] == b"PK" and any(u.endswith("descarca-111.zip") for u in seen)


async def test_subsro_api_uses_key_and_filters_season():
    def handler(req):
        assert req.headers["X-Subs-Api-Key"] == "KEY"
        return httpx.Response(200, json={"items": [
            {"id": 1, "title": "Show - Sezonul 1", "description": "complet", "language": "ro",
             "translator": "jarvis", "downloadLink": "https://subs.ro/api/v1.0/subtitle/1/download"},
            {"id": 2, "title": "Show - Sezonul 2", "description": "", "language": "ro",
             "downloadLink": "https://subs.ro/api/v1.0/subtitle/2/download"},
        ]})

    p = SubsRo(client(handler), "KEY")
    found = await p.search(Query(kind="series", imdb_id="tt1", title="Show", season=2, episode=1))
    assert [f.url.rsplit("/", 2)[-2] for f in found] == ["2"]


def test_archive_picks_episode_and_right_film():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Show.S01E02.srt", "a")
        z.writestr("Show.S01E03.srt", "b")
        z.writestr("readme.txt", "x")
    data, name = s._pick_from_archive(buf.getvalue(), 1, 3)
    assert name == "Show.S01E03.srt"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("The.Matrix.Resurrections.2021.srt", "x" * 900)
        z.writestr("The.Matrix.1999.1080p.srt", "y" * 500)
    data, name = s._pick_from_archive(buf.getvalue(), title="The Matrix", year=1999,
                                      filename="The.Matrix.1999.1080p.BluRay.mkv")
    assert name == "The.Matrix.1999.1080p.srt"
