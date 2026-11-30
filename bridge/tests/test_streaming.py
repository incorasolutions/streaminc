import asyncio
import os

import httpx
import pytest
from fastapi import FastAPI, Request

from app import streaming
from app.config import Settings, _parse_mappings, settings


class FakeQbit:
    """Pretends to be qBittorrent: a 2-file torrent where pieces 'arrive' over time."""

    enabled = True

    def __init__(self, root, piece_size=1024):
        self.root = root
        self.piece_size = piece_size
        self.files_ = [
            {"index": 0, "name": "Show.S01/Show.S01E01.1080p.mkv", "size": 3000, "priority": 1},
            {"index": 1, "name": "Show.S01/Show.S01E02.1080p.mkv", "size": 5000, "priority": 1},
            {"index": 2, "name": "Show.S01/sample.mkv", "size": 9000, "priority": 1},
        ]
        total = sum(f["size"] for f in self.files_)
        self.states = [0] * (-(-total // piece_size))

    async def torrent(self, h):
        return {"hash": h, "content_path": "/downloads/Show.S01", "save_path": "/downloads",
                "progress": 0.1, "seq_dl": True, "f_l_piece_prio": True, "state": "downloading"}

    async def files(self, h):
        return [dict(f) for f in self.files_]

    async def properties(self, h):
        return {"piece_size": self.piece_size}

    async def piece_states(self, h, max_age=0):
        return list(self.states)

    async def ensure_streaming_mode(self, h, idx=None):
        pass


def test_path_mapping():
    s = Settings()
    s.path_mappings = _parse_mappings("/downloads=/data/dl;/downloads/tv=/mnt/tv")
    assert s.map_path("/downloads/tv/a.mkv") == "/mnt/tv/a.mkv"
    assert s.map_path("/downloads/x/a.mkv") == "/data/dl/x/a.mkv"
    assert s.map_path("/downloadsX/a.mkv") == "/downloadsX/a.mkv"
    assert s.map_path("D:\\downloads\\a.mkv") == "D:/downloads/a.mkv"


def test_episode_pattern():
    p = streaming.episode_pattern(1, 2)
    assert p.search("Show.S01E02.mkv")
    assert p.search("show 1x02 hdtv.mkv")
    assert not p.search("Show.S01E12.mkv")
    assert not p.search("Show.S01E20.mkv")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    dl = tmp_path / "dl" / "Show.S01"
    dl.mkdir(parents=True)
    data = os.urandom(3000 + 5000)
    (dl / "Show.S01E01.1080p.mkv").write_bytes(data[:3000])
    # Episode 2 still downloading: qBittorrent's .!qB suffix, sparse/zeros where missing.
    (dl / "Show.S01E02.1080p.mkv.!qB").write_bytes(data[3000:])
    monkeypatch.setattr(settings, "path_mappings", _parse_mappings(f"/downloads={tmp_path}/dl"))
    monkeypatch.setattr(settings, "stream_wait_seconds", 5)
    q = FakeQbit(tmp_path)
    app = FastAPI()

    @app.get("/s/{season}/{ep}")
    async def s(season: int, ep: int, request: Request):
        src = await streaming.torrent_source(q, "abc", season, ep)
        return await streaming.serve(src, request, q)

    return app, q, data


async def test_episode_selection_and_offsets(setup):
    _, q, _ = setup
    src = await streaming.torrent_source(q, "abc", 1, 2)
    assert src.name == "Show.S01E02.1080p.mkv"
    assert src.torrent.file_offset == 3000
    assert src.size == 5000
    assert src.existing_path().endswith(".!qB")
    assert await streaming.torrent_source(q, "abc", 1, 9) is None


async def test_range_waits_for_pieces(setup):
    app, q, data = setup
    ep2 = data[3000:]
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        # bytes 1000-1999 of E02 = torrent bytes 4000-4999 = pieces 3 and 4
        async def release_pieces():
            await asyncio.sleep(0.8)
            q.states[3] = 2
            await asyncio.sleep(0.8)
            q.states[4] = 2

        task = asyncio.create_task(release_pieces())
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        r = await c.get("/s/1/2", headers={"Range": "bytes=1000-1999"})
        await task
        assert r.status_code == 206
        assert r.headers["content-range"] == "bytes 1000-1999/5000"
        assert r.content == ep2[1000:2000]
        assert loop.time() - t0 >= 1.5  # it really waited for both pieces


async def test_complete_torrent_full_read(setup):
    app, q, data = setup
    q.states = [2] * len(q.states)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/s/1/1")
        assert r.status_code == 200 and r.content == data[:3000]
        r = await c.get("/s/1/2", headers={"Range": "bytes=-100"})
        assert r.status_code == 206 and r.content == data[-100:]
        r = await c.get("/s/1/2", headers={"Range": "bytes=6000-"})
        assert r.status_code == 416


async def test_timeout_returns_504(setup, monkeypatch):
    app, q, _ = setup
    monkeypatch.setattr(settings, "stream_wait_seconds", 1)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/s/1/2")
        assert r.status_code == 504
