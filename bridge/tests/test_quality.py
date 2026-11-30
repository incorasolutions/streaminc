"""Download quality limit (e.g. 720p–1080p): release lists, automatic picks, season packs, failures."""
import asyncio

import httpx

from app import main
from app import quality as q


def rel(title, qname, seeders=50, approved=True, guid=None, full=False):
    return {"guid": guid or title, "indexerId": 1, "indexer": "X", "title": title, "size": 1, "seeders": seeders,
            "leechers": 0, "quality": {"quality": {"name": qname}}, "protocol": "torrent", "approved": approved,
            "fullSeason": full, "languages": []}


RELEASES = [
    rel("Dune.2021.2160p.UHD.BluRay", "Bluray-2160p", 900),
    rel("Dune.2021.1080p.WEB-DL", "WEBDL-1080p", 120),
    rel("Dune.2021.720p.BluRay", "Bluray-720p", 300),
    rel("Dune.2021.DVDRip", "DVD", 40),
    rel("Dune.2021.Unknown", "Unknown", 10),
]


def test_resolution_and_limits():
    assert q.resolution("WEBDL-1080p") == 1080 and q.resolution("Bluray-2160p") == 2160
    assert q.resolution("Unknown", "Movie.2020.720p.x264") == 720 and q.resolution("DVD") == 480
    rows = [main.release_row(r) for r in RELEASES]
    keep, hidden = q.filter_rows(rows, "720-1080")
    assert [r["quality"] for r in keep] == ["WEBDL-1080p", "Bluray-720p"] and hidden == 3
    assert len(q.filter_rows(rows, "any")[0]) == 5
    assert [r["quality"] for r in q.filter_rows(rows, "max1080")[0]] == ["WEBDL-1080p", "Bluray-720p", "DVD"]
    # best pick: within the limit, well seeded, highest resolution (not the 900-seeder 4K one)
    assert q.pick(rows, "720-1080")["quality"] == "WEBDL-1080p"


class Radarr:
    enabled = True

    def __init__(self):
        self.grabbed, self.commands = [], []
        self.movie = {"id": 5, "tmdbId": 438631, "title": "Dune", "hasFile": False}

    async def get(self, path, **kw):
        if path == "/movie":
            return [self.movie]
        raise KeyError(path)

    async def releases(self, **kw):
        await asyncio.sleep(0.05)
        return RELEASES

    async def grab(self, guid, indexer_id):
        self.grabbed.append(guid)

    async def command(self, name, **kw):
        self.commands.append(name)

    async def queue_details(self, **kw):
        return []


async def test_lists_and_automatic_download_respect_the_limit(monkeypatch):
    r = Radarr()
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "quality_range", "720-1080")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        lst = (await c.get("/api/movie/438631/releases")).json()
        assert sorted(x["quality"] for x in lst["releases"]) == ["Bluray-720p", "WEBDL-1080p"]   # most seeders first
        assert lst["hidden"] == 3 and lst["limit"] == "720p–1080p"
        out = (await c.post("/api/movie/438631/auto")).json()
        assert out["limit"] == "720p–1080p"
        for _ in range(50):
            if r.grabbed:
                break
            await asyncio.sleep(0.02)
        assert r.grabbed == ["Dune.2021.1080p.WEB-DL"] and r.commands == []   # Radarr didn't pick by itself


async def test_nothing_in_range_is_explained(monkeypatch):
    r = Radarr()
    r.releases = lambda **kw: asyncio.sleep(0, result=[rel("X.2160p", "Bluray-2160p")])
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main.settings, "quality_range", "720-1080")
    main._auto_failed.clear()
    await main._auto_pick(("movie", 5), r.releases, lambda x: r.grab(x["guid"], 1))
    assert r.grabbed == [] and "No 720p–1080p release found" in main._auto_failed[("movie", 5)]


def test_season_packs_first():
    rows = [main.release_row(x) | {"fullSeason": x["fullSeason"]} for x in [
        rel("Show.S01E03.1080p", "WEBDL-1080p", 500), rel("Show.S01.1080p.Pack", "WEBDL-1080p", 40, full=True)]]
    assert q.pick(rows, "720-1080", season_pack=True)["title"] == "Show.S01.1080p.Pack"
