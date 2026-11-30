"""The box's screens, driven with remote keys against the fake bridge, under a virtual display (needs xvfb-run,
ffmpeg and libmpv; skipped otherwise). Screenshots land in the pytest temp folder."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(not (shutil.which("xvfb-run") and shutil.which("ffmpeg")), reason="needs xvfb-run and ffmpeg")
def test_screens_with_the_remote(tmp_path):
    pytest.importorskip("PySide6")
    pytest.importorskip("mpv")
    clip = tmp_path / "clip.mkv"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=300",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=300", "-f", "lavfi", "-i", "sine=frequency=660:duration=300",
                    "-map", "0", "-map", "1", "-map", "2", "-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=rus",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)], check=True)
    port = _free_port()
    env = {**os.environ, "STREAMINC_TEST_CLIP": str(clip)}
    bridge = subprocess.Popen([sys.executable, os.path.join(HERE, "fake_bridge.py"), str(port)], env=env)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/_state", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        out = tmp_path / "shots"
        out.mkdir()
        home = tmp_path / "home"
        home.mkdir()
        r = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24", sys.executable, os.path.join(HERE, "ui_driver.py"),
                            f"http://127.0.0.1:{port}", str(out)],
                           env={**env, "STREAMINC_HOME": str(home), "STREAMINC_MPV_AO": "null", "QT_QPA_PLATFORM": "xcb",
                                "STREAMINC_MPV": os.environ.get("STREAMINC_MPV") or (f"{sys.executable} {os.path.join(HERE, 'mpv_shim.py')}" if not shutil.which("mpv") else "")}, capture_output=True, text=True, timeout=240)
        text = r.stdout
        open(os.path.join(str(out), "driver.log"), "w").write(r.stdout + "\n----- stderr\n" + r.stderr)
        report = json.loads(text[text.index("{\n"):text.rindex("}") + 1])
        bad = [c for c in report["checks"] if not c["ok"]]
        assert not bad, bad
        assert r.returncode == 0
        assert len(report["checks"]) >= 20
    finally:
        bridge.terminate()
        bridge.wait(10)


@pytest.mark.skipif(not (shutil.which("xvfb-run") and shutil.which("ffmpeg")), reason="needs xvfb-run and ffmpeg")
def test_player_opened_and_closed_many_times(tmp_path):
    """The Pi crashed (SIGSEGV) during/after playback: opening, closing and resizing the player must be safe."""
    pytest.importorskip("PySide6")
    pytest.importorskip("mpv")
    clip = tmp_path / "clip.mkv"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=60",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)], check=True)
    port = _free_port()
    env = {**os.environ, "STREAMINC_TEST_CLIP": str(clip)}
    bridge = subprocess.Popen([sys.executable, os.path.join(HERE, "fake_bridge.py"), str(port)], env=env)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/_state", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        home = tmp_path / "home"
        home.mkdir()
        r = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24", sys.executable, os.path.join(HERE, "stress_driver.py"),
                            f"http://127.0.0.1:{port}"],
                           env={**env, "STREAMINC_HOME": str(home), "STREAMINC_MPV_AO": "null", "QT_QPA_PLATFORM": "xcb",
                                "STREAMINC_MPV": os.environ.get("STREAMINC_MPV") or (f"{sys.executable} {os.path.join(HERE, 'mpv_shim.py')}" if not shutil.which("mpv") else "")},
                           capture_output=True, text=True, timeout=240)
        assert r.returncode == 0, (r.returncode, r.stdout[-2000:], r.stderr[-4000:])
    finally:
        bridge.terminate()
        bridge.wait(10)
