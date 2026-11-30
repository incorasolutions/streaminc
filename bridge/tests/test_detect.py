import asyncio
import subprocess

import httpx
import pytest

from app import detect, main, streaming

pytestmark = pytest.mark.skipif(not detect.available(), reason="needs ffmpeg with chromaprint")


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="module")
def season(tmp_path_factory):
    """Three 'episodes': different cold open, the same 30 s intro, different story, the same 25 s credits."""
    d = tmp_path_factory.mktemp("season")
    intro, credits = d / "intro.wav", d / "credits.wav"
    ffmpeg("-f", "lavfi", "-i", "aevalsrc='0.4*sin(2*PI*(220+110*floor(mod(t*2,4)))*t)':s=22050:d=30", str(intro))
    ffmpeg("-f", "lavfi", "-i", "aevalsrc='0.3*sin(2*PI*(330+55*floor(mod(t*3,5)))*t)':s=22050:d=25", str(credits))
    eps, truth = [], []
    for i in (1, 2, 3):
        cold, body = 10 + i * 9, 120 - i * 10
        c, b, out = d / f"c{i}.wav", d / f"b{i}.wav", d / f"S01E0{i}.mkv"
        ffmpeg("-f", "lavfi", "-i", f"anoisesrc=seed={100 + i}:a=0.3:d={cold}", str(c))
        ffmpeg("-f", "lavfi", "-i", f"anoisesrc=seed={200 + i}:color=pink:a=0.3:d={body}", str(b))
        ffmpeg("-i", str(c), "-i", str(intro), "-i", str(b), "-i", str(credits),
               "-filter_complex", "[0][1][2][3]concat=n=4:v=0:a=1", "-c:a", "flac", str(out))
        eps.append(str(out))
        truth.append((cold, cold + 30, cold + 30 + body))
    return eps, truth


def test_finds_intro_and_credits(season):
    eps, truth = season
    res = detect.analyze_season(eps)
    for path, (i0, i1, cr) in zip(eps, truth):
        r = res[path]
        assert abs(r["introStartMs"] / 1000 - i0) < 2, (path, r)
        assert abs(r["introEndMs"] / 1000 - i1) < 2, (path, r)
        assert abs(r["creditsMs"] / 1000 - cr) < 2, (path, r)


def test_no_false_intro_between_unrelated_files(tmp_path):
    a, b = tmp_path / "a.wav", tmp_path / "b.wav"
    ffmpeg("-f", "lavfi", "-i", "anoisesrc=seed=1:a=0.3:d=150", str(a))
    ffmpeg("-f", "lavfi", "-i", "aevalsrc='0.3*sin(2*PI*440*t*(1+0.2*sin(t)))':s=22050:d=150", str(b))
    res = detect.analyze_season([str(a), str(b)])
    assert all("introEndMs" not in r for r in res.values())


class Sonarr:
    enabled = True

    def __init__(self, paths):
        self.paths = paths

    async def get(self, path, **kw):
        if path == "/episode":
            return [{"id": 10 + i, "episodeNumber": i + 1, "hasFile": True, "episodeFileId": 100 + i}
                    for i in range(len(self.paths))]
        if path == "/episodefile":
            return [{"id": 100 + i, "path": p} for i, p in enumerate(self.paths)]
        raise KeyError(path)


async def test_worker_stores_results_and_segments_use_them(season, tmp_path, monkeypatch):
    eps, truth = season
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main, "_detect_store", None)
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "auto_detect", "on")
    monkeypatch.setattr(main, "sonarr", Sonarr(eps))
    main._detect_state.update(current=None, queued=[], done=0)
    monkeypatch.setattr(main, "_detect_queue", asyncio.Queue())
    worker = asyncio.create_task(main._detect_worker())

    async def source(episode_id):
        return streaming.Source(candidates=[eps[1]], size=0, name="S01E02.mkv"), None, {"seriesId": 3, "seasonNumber": 1}
    monkeypatch.setattr(main, "_episode_source", source)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
            first = (await c.get("/api/episode/11/segments")).json()  # unknown yet → queues the season
            assert first["intro"] is None
            for _ in range(300):
                await asyncio.sleep(0.1)
                if main._detect_state["done"] and main._detect_state["current"] is None:
                    break
            seg = (await c.get("/api/episode/11/segments")).json()
            assert seg["intro"]["source"] == "auto" and abs(seg["intro"]["startMs"] / 1000 - truth[1][0]) < 2
            assert seg["creditsSource"] == "auto" and abs(seg["creditsMs"] / 1000 - truth[1][2]) < 2
            # Your own markers win over automatic results.
            await c.put("/api/markers/series/77", json={"introStartMs": 5000, "introEndMs": 9000})
            seg = (await c.get("/api/episode/11/segments", params={"tvdb": 77})).json()
            assert seg["intro"]["source"] == "series"
            # Analyzed already: asking again doesn't re-queue work.
            assert main._detect_state["done"] == 1
    finally:
        worker.cancel()
