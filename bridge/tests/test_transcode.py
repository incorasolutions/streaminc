"""Transcoding for slow connections: real ffmpeg on a short clip (skipped when the machine has no ffmpeg)."""
import asyncio
import json
import subprocess

import pytest

from app import transcode

pytestmark = pytest.mark.skipif(not transcode.available(), reason="needs ffmpeg")


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    p = tmp_path_factory.mktemp("clip") / "film.mkv"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24:duration=20",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=20", "-metadata:s:a:0", "language=eng",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(p)], check=True)
    return str(p)


def start_of(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
                         capture_output=True, check=True).stdout
    d = json.loads(out)
    return float(d["format"]["start_time"]), {s["codec_type"]: s for s in d["streams"]}


def test_playlist_lists_every_piece():
    m3u = transcode.playlist(20.0)
    assert m3u.count(".ts") == 4 and "#EXT-X-ENDLIST" in m3u and "#EXTINF:2.000," in m3u
    assert transcode.playlist(18.0).count(".ts") == 3


def test_pieces_made_on_demand_and_a_jump_restarts_there(clip):
    async def run():
        t = transcode.Transcoder()
        info = await t.info("film", clip)
        assert round(info["duration"]) == 20 and info["audio"] == ["eng"] and not info["hdr"]
        job = await t.job("film", clip, 1000, "")
        first = await job.segment(0)
        start, streams = start_of(first)
        assert start < 1.5 and streams["video"]["codec_name"] == "h264" and streams["video"]["height"] == 480
        assert streams["audio"]["codec_name"] == "aac" and streams["audio"]["channels"] == 2
        later = await job.segment(3)                       # the last piece: from 18 s
        assert start_of(later)[0] >= 17.5
        assert await job.segment(4) is None                 # past the end
        d = job.dir
        await t.sweep()                                     # still in use: kept
        assert t.jobs
        job.used -= transcode.IDLE + 1
        await t.sweep()
        import os
        assert not t.jobs and not os.path.exists(d)        # nobody watches: stopped, pieces deleted
    asyncio.run(run())


def test_hls_routes_and_health(monkeypatch, clip, tmp_path):
    from fastapi.testclient import TestClient
    from app import config as cfg, main
    from app.streaming import Source
    monkeypatch.setattr(cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "transcode_home", "original")
    monkeypatch.setattr(main.settings, "transcode_away", "4000")

    async def src(_id):
        return Source(candidates=[clip], size=1, name="film.mkv"), None, {"id": 1}
    monkeypatch.setattr(main, "_movie_source", src)
    with TestClient(main.app) as client:
        check(client, main)


def check(client, main):
    assert client.get("/api/health").json()["transcode"] == {"home": 0, "away": 4000}
    r = client.get("/stream/movie/603/hls/2000/index.m3u8")
    assert r.status_code == 200 and r.text.count(".ts") == 4
    r = client.get("/stream/movie/603/hls/2000/0.ts")
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp2t" and len(r.content) > 10000
    assert client.get("/stream/movie/603/hls/lots/0.ts").status_code == 404
