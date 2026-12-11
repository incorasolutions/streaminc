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
    st = client.get("/api/transcode/status").json()           # no graphics chip in the test machine
    assert st["available"] and st["encoder"] == "" and st["name"] == "the processor" and st["jobs"] == 1


@pytest.fixture
def hw(monkeypatch):
    said = []
    monkeypatch.setattr(transcode, "report", said.append)
    transcode.reset()
    yield said
    transcode.reset()


def test_graphics_encoders_get_their_own_arguments():
    vaapi = transcode.command("in.mkv", 0, 4000, {"duration": 60, "hdr": False, "audio": []}, "", "/tmp/x", hw="vaapi")
    nvenc = transcode.command("in.mkv", 0, 4000, {"duration": 60, "hdr": False, "audio": []}, "", "/tmp/x", hw="nvenc")
    cpu = transcode.command("in.mkv", 0, 4000, {"duration": 60, "hdr": False, "audio": []}, "", "/tmp/x")
    assert "h264_vaapi" in vaapi and "-hwaccel" in vaapi and vaapi.index("-hwaccel") < vaapi.index("-i")
    assert any(a.endswith("format=nv12,hwupload") for a in vaapi)
    assert "h264_nvenc" in nvenc and "cuda" in nvenc and "-forced-idr" in nvenc
    assert "libx264" in cpu and "-hwaccel" not in cpu


def test_encoder_choice_follows_control_and_a_test_encode(monkeypatch, hw):
    tried = []

    async def fake_try(mode):
        tried.append(mode)
        return mode == "nvenc"
    monkeypatch.setattr(transcode, "_try", fake_try)
    monkeypatch.setattr(transcode, "HW", "auto")
    assert asyncio.run(transcode.encoder()) == "nvenc" and asyncio.run(transcode.encoder()) == "nvenc"
    assert tried == ["vaapi", "nvenc"] and hw == ["Transcoding on the graphics chip: NVIDIA graphics (NVENC)"]
    monkeypatch.setattr(transcode, "HW", "off")
    assert asyncio.run(transcode.encoder()) == ""
    monkeypatch.setattr(transcode, "HW", "vaapi")          # forced but it doesn't work: the processor, said once
    assert asyncio.run(transcode.encoder()) == "" and asyncio.run(transcode.encoder()) == ""
    assert len([s for s in hw if "didn't work" in s]) == 1
    transcode.failed("nvenc")                                # a real job failed: no more NVENC until Control changes
    monkeypatch.setattr(transcode, "HW", "auto")
    assert asyncio.run(transcode.encoder()) == "" and "failed" in hw[-1]


def test_a_failing_graphics_chip_hands_the_piece_to_the_processor(monkeypatch, hw, clip):
    async def run():
        transcode._works["vaapi"] = True                     # the test encode "worked", the real job won't (no chip here)
        monkeypatch.setattr(transcode, "HW", "vaapi")
        monkeypatch.setattr(transcode, "device", lambda: "/dev/dri/nonexistent")
        t = transcode.Transcoder()
        job = await t.job("film", clip, 1000, "")
        assert job.hw == "vaapi"
        path = await job.segment(1, timeout=60)
        assert path and job.hw == "" and start_of(path)[1]["video"]["codec_name"] == "h264"
        assert "failed" in hw[-1] and await transcode.encoder() == ""
        await t.close()
    asyncio.run(run())
