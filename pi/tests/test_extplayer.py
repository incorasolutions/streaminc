"""The video player is mpv as its own program, driven over its control socket."""
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
pytest.importorskip("PySide6")

needs = pytest.mark.skipif(not (shutil.which("xvfb-run") and shutil.which("ffmpeg")), reason="needs xvfb-run and ffmpeg")


def test_mpv_options(tmp_path):
    from streaminc_tv.extplayer import Player
    p = Player(str(tmp_path))
    args = p._common("/run/x.sock", "/conf", "no")
    assert "--vo=gpu," in args and "--gpu-api=opengl" in args and "--scale=bilinear" in args
    assert "--fs" in args and "--hwdec=no" in args and "--input-ipc-server=/run/x.sock" in args and "--input-conf=/conf" in args
    keys = open(os.path.join(os.path.dirname(HERE), "streaminc_tv", "mpv", "movie.conf")).read()
    for line in ("ENTER       cycle pause", "ESC         quit", "LEFT        seek -10", "UP          cycle audio", "DOWN        cycle sub", "MENU        script-message streaminc subtitles"):
        assert line in keys
    live = open(os.path.join(os.path.dirname(HERE), "streaminc_tv", "mpv", "live.conf")).read()
    assert "DOWN        playlist-next" in live and "ENTER       script-binding select/select-playlist" in live
    assert "LEFT        cycle audio" in live and "RIGHT       cycle sub" in live


def test_languages_for_mpv():
    from streaminc_tv.backend import Backend
    from streaminc_tv.bridge import Bridge
    from streaminc_tv.store import Store
    import tempfile
    b = Backend(Bridge(Store(os.path.join(tempfile.mkdtemp(), "s.json"))), "x")
    assert b.mpvLanguages("ru") == "ru,rus,russian" and b.mpvLanguages("") == ""


@needs
def test_plays_reports_position_and_stops(tmp_path):
    clip = tmp_path / "c.mkv"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=30",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)], check=True)
    script = tmp_path / "run.py"
    script.write_text(f'''
import os, sys, json
sys.path.insert(0, {os.path.dirname(HERE)!r})
from PySide6.QtCore import QCoreApplication, QTimer
app = QCoreApplication([])
from streaminc_tv.extplayer import Player
p = Player({str(tmp_path)!r})
out = {{}}
p.finished.connect(lambda r, pos, dur: (out.update(reason=r, pos=pos, dur=dur), app.quit()))
p.playFile({str(clip)!r}, 3.0, "Test", "", "[]", "no")
QTimer.singleShot(6000, lambda: (out.update(mid=p.position, running=p.running), p.stop()))
QTimer.singleShot(40000, app.quit)
app.exec()
print(json.dumps(out))
''')
    mpv = os.environ.get("STREAMINC_MPV") or ("" if shutil.which("mpv") else f"{sys.executable} {os.path.join(HERE, 'mpv_shim.py')}")
    r = subprocess.run(["xvfb-run", "-a", sys.executable, str(script)], capture_output=True, text=True, timeout=90,
                       env={**os.environ, "STREAMINC_MPV": mpv, "STREAMINC_MPV_AO": "null"})
    assert r.stdout.strip(), r.stderr[-3000:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out.get("running") and out["mid"] > 3.5, (out, r.stderr[-3000:])          # started where asked (3 s) and plays
    assert out["reason"] == "quit" and out["dur"] > 29, out   # Back = stop: progress can be saved
