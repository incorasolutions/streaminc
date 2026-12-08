import asyncio
import subprocess

import httpx
import pytest

from app import detect, main, streaming

pytestmark = pytest.mark.skipif(not detect.available(), reason="needs ffmpeg")


@pytest.fixture(params=["chromaprint", "built-in"])
def method(request, monkeypatch):
    """Every detection test runs with Chromaprint (when this ffmpeg has it) and with the built-in fingerprint."""
    if request.param == "chromaprint" and not detect.has_chromaprint():
        pytest.skip("this ffmpeg has no chromaprint")
    monkeypatch.setattr(detect, "BUILTIN_ONLY", request.param == "built-in")
    assert detect.method() == request.param
    return request.param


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
        cold, body = 10 + i * 9.37, 120 - i * 10  # frames never line up exactly between files
        c, b, out = d / f"c{i}.wav", d / f"b{i}.wav", d / f"S01E0{i}.mkv"
        ffmpeg("-f", "lavfi", "-i", f"anoisesrc=seed={100 + i}:a=0.3:d={cold}", str(c))
        ffmpeg("-f", "lavfi", "-i", f"anoisesrc=seed={200 + i}:color=pink:a=0.3:d={body}", str(b))
        ffmpeg("-i", str(c), "-i", str(intro), "-i", str(b), "-i", str(credits),
               "-filter_complex", "[0][1][2][3]concat=n=4:v=0:a=1", "-c:a", "flac", str(out))
        eps.append(str(out))
        truth.append((cold, cold + 30, cold + 30 + body))
    return eps, truth


def test_finds_intro_and_credits(season, method):
    eps, truth = season
    res = detect.analyze_season(eps)
    for path, (i0, i1, cr) in zip(eps, truth):
        r = res[path]
        assert abs(r["introStartMs"] / 1000 - i0) < 2, (path, r, method)
        assert abs(r["introEndMs"] / 1000 - i1) < 2, (path, r, method)
        assert abs(r["creditsMs"] / 1000 - cr) < 2, (path, r)


def test_no_false_intro_between_unrelated_files(tmp_path, method):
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
    main._detect_state.update(current=None, queued={}, done=0, problem=None)
    monkeypatch.setattr(main, "_detect_queue", asyncio.PriorityQueue())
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


def test_single_episode_season_uses_the_neighbouring_season(season, method):
    eps, truth = season
    res = detect.analyze_season([eps[2]], refs=[eps[0]])
    assert list(res) == [eps[2]]
    r = res[eps[2]]
    assert abs(r["introStartMs"] / 1000 - truth[2][0]) < 2 and abs(r["introEndMs"] / 1000 - truth[2][1]) < 2


def test_movie_credits_on_black(tmp_path):
    m = tmp_path / "movie.mkv"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=600", "-f", "lavfi", "-i", "color=black:s=320x180:r=10:d=120",
           "-filter_complex", "[0][1]concat=n=2:v=1:a=0", "-g", "20", "-c:v", "libx264", "-preset", "ultrafast", str(m))
    r = detect.analyze_movie(str(m))
    assert abs(r["creditsMs"] / 1000 - 600) < 5, r


async def test_watching_goes_before_the_library_sweep(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main, "_detect_store", None)
    monkeypatch.setattr(main.settings, "auto_detect", "on")
    main._detect_state.update(current=None, queued={}, done=0, problem=None, available=True)
    monkeypatch.setattr(main, "_detect_queue", asyncio.PriorityQueue())
    order = []

    async def fake(series_id, season, force):
        order.append((series_id, season))
    monkeypatch.setattr(main, "_analyze_season", fake)
    for se in (1, 2, 3):
        main.queue_season(5, se, prio=main.PRIO_SWEEP)
    main.queue_season(9, 1)                         # you press play: first
    main.queue_season(5, 3, prio=main.PRIO_WATCH)   # a swept season you start watching moves up
    worker = asyncio.create_task(main._detect_worker())
    try:
        for _ in range(50):
            await asyncio.sleep(0.01)
            if len(order) == 4:
                break
    finally:
        worker.cancel()
    assert order == [(9, 1), (5, 3), (5, 1), (5, 2)]  # and no second run of (5, 3)


async def test_unreachable_files_are_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main, "_detect_store", None)
    monkeypatch.setattr(main, "sonarr", Sonarr(["/nowhere/S01E01.mkv", "/nowhere/S01E02.mkv"]))
    main._detect_state["problem"] = None
    await main._analyze_season(3, 1, False)
    assert "/nowhere/S01E01.mkv" in main._detect_state["problem"] and "path mappings" in main._detect_state["problem"]
