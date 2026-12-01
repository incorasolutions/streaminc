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
    assert "--volume=100" in args
    assert "--fs" in args and "--hwdec=no" in args and "--input-ipc-server=/run/x.sock" in args and "--input-conf=/conf" in args
    keys = open(os.path.join(os.path.dirname(HERE), "streaminc_tv", "mpv", "movie.conf")).read()
    for line in ("ENTER       script-binding streaminc/ok", "ESC         quit", "LEFT        script-binding streaminc/ok", "UP          script-binding streaminc/ok",
                 "DOWN        script-binding streaminc/ok", "MENU        script-message streaminc subtitles"):
        assert line in keys
    live = open(os.path.join(os.path.dirname(HERE), "streaminc_tv", "mpv", "live.conf")).read()
    assert "DOWN        playlist-next" in live and "ENTER       script-binding streaminc/channels" in live
    assert "LEFT        script-binding streaminc/audio" in live and "RIGHT       script-binding streaminc/subs" in live
    assert any(a.endswith("streaminc.lua") and a.startswith("--scripts-append=") for a in args) and "--osc=no" in args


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
p.playFile({str(clip)!r}, 3.0, "Test", "", "", "[]", "no")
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


@needs
def test_remote_menus_in_mpv(tmp_path):
    """The overlay script: ↑ audio menu (↓ OK picks the next track), ↓ subtitles menu (Off / tracks / Find more…),
    OK pauses and plays. Keys are pressed in mpv itself."""
    mpv = pytest.importorskip("mpv")
    clip = tmp_path / "c.mkv"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=30", "-f", "lavfi", "-i", "sine=frequency=660:duration=30",
                    "-map", "0", "-map", "1", "-map", "2", "-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=rus",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)], check=True)
    srt = tmp_path / "s.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:29,000\nHello\n")
    mpvdir = os.path.join(os.path.dirname(HERE), "streaminc_tv", "mpv")
    script = tmp_path / "run.py"
    script.write_text(f'''
import mpv, time, json
got = []
p = mpv.MPV(ao="null", input_conf={os.path.join(mpvdir, "movie.conf")!r}, input_default_bindings=True, osc="no",
            scripts={os.path.join(mpvdir, "streaminc.lua")!r})
@p.event_callback("client-message")
def cm(ev): got.append(1)
p.loadfile({str(clip)!r}); p.wait_until_playing(); time.sleep(0.8)
p.command("sub-add", {str(srt)!r}, "auto", "Test", "en"); time.sleep(0.3)
def k(x): p.command("keypress", x); time.sleep(0.4)
out = {{"a0": p.aid}}
k("DOWN"); out["down_opens_bar"] = p.sid                     # an arrow opens the bar (not the subtitles menu)
k("RIGHT"); k("RIGHT"); k("RIGHT"); k("ENTER")               # ▶ → ↻10 → CC → Audio: the audio menu
k("DOWN"); k("ENTER"); out["a1"] = p.aid                     # its second track
k("ENTER"); k("UP"); k("ENTER"); out["a2"] = p.aid           # Audio again: back to the first
k("LEFT"); k("ENTER")                                        # CC: Off, Find more…, Test
k("DOWN"); k("DOWN"); k("ENTER"); out["s1"] = p.sid
k("ENTER"); k("UP"); k("UP"); k("ENTER"); out["s2"] = p.sid  # from Test up to Off
k("ENTER"); k("DOWN"); k("ENTER"); time.sleep(0.4); out["more"] = len(got)   # Find more subtitles…
k("LEFT"); k("LEFT"); k("ENTER"); out["paused"] = p.pause    # ▶
k("ENTER"); out["playing"] = not p.pause
# the progress bar: ↑ selects it, ←/→ move the knob, OK (or a pause in pressing) jumps there
p.command("seek", "25", "absolute"); time.sleep(0.6)
k("UP"); k("LEFT"); k("LEFT"); out["not_yet"] = p.time_pos; k("ENTER"); time.sleep(0.5); out["jumped"] = p.time_pos
k("LEFT"); time.sleep(1.3); out["by_itself"] = p.time_pos       # stop pressing: it jumps by itself
k("DOWN"); k("ENTER"); out["back_on_play"] = p.pause             # ↓: the controls again, ▶ focused
print(json.dumps(out)); p.terminate()
''')
    r = subprocess.run(["xvfb-run", "-a", sys.executable, str(script)], capture_output=True, text=True, timeout=60)
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["down_opens_bar"] is False, out               # ↓ opened the bar, no subtitle switched on
    assert out["a0"] == 1 and out["a1"] == 2 and out["a2"] == 1, out   # the bar's Audio menu
    assert out["s1"] == 1 and out["s2"] is False, out        # subtitles menu: on, then Off
    assert out["more"] == 1, out                             # "Find more subtitles…" asks streaminc
    assert out["paused"] and out["playing"], out             # ▶ in the bar pauses and plays
    assert out["not_yet"] > 22, out                          # moving the knob doesn't jump yet
    assert 3 <= out["jumped"] <= 9, out                      # OK: 25 s − 2 × 10 s
    assert out["by_itself"] < out["jumped"] - 5, out         # one more ← and a short wait: jumped back (to the start)
    assert out["back_on_play"], out                          # ↓ then OK: ▶ pauses


def test_full_volume_is_set_before_playing(tmp_path, monkeypatch):
    """PipeWire's 40% start volume made films quiet: wpctl sets the output to 100% before each video."""
    from streaminc_tv import extplayer
    calls = []
    monkeypatch.setattr(extplayer.shutil, "which", lambda n: "/usr/bin/wpctl" if n == "wpctl" else None)
    monkeypatch.setattr(extplayer.subprocess, "run", lambda args, **kw: calls.append(args))
    extplayer.full_volume()
    assert calls == [["/usr/bin/wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "1.0"]]
