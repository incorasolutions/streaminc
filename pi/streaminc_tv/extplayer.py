"""The video player: mpv as its own program, full screen on top of streaminc (on the TV box both run inside the
`cage` kiosk display server). Video never goes through streaminc's own picture, the way LibreELEC/Kodi and the Pi's
own media players work. streaminc drives mpv over its control socket (resume, preferred dub, subtitles, progress,
next episode); the TV remote goes to mpv while it plays (keys in mpv/movie.conf and mpv/live.conf)."""
from __future__ import annotations

import json
import os
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

from PySide6.QtCore import Property, QObject, Signal, Slot

from . import display

HERE = os.path.dirname(os.path.abspath(__file__))


def full_volume() -> None:
    """PipeWire starts a new sound output at 40%: streaminc's (the TV's volume does the rest). Best effort."""
    wpctl = shutil.which("wpctl")
    if not wpctl:
        return
    try:
        subprocess.run([wpctl, "set-volume", "@DEFAULT_AUDIO_SINK@", "1.0"], timeout=3,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def prefs_folder() -> str:
    from .store import folder
    return folder()


def _mpv_command() -> list[str]:
    """The mpv program (STREAMINC_MPV may give another command, e.g. in tests)."""
    if os.environ.get("STREAMINC_MPV"):
        return shlex.split(os.environ["STREAMINC_MPV"])
    return [shutil.which("mpv") or "mpv"]


class Player(QObject):
    """One mpv at a time. finished(reason, position, duration): reason 'eof' (the end), 'quit' (Back / stopped),
    'error' (couldn't play)."""
    finished = Signal(str, float, float)
    asked = Signal(str, str)       # mpv asked streaminc for something: ("subtitles", ""), ("pick", subtitle id)
    changed = Signal()
    _ipc_event = Signal(str)

    def __init__(self, folder: str | None = None):
        super().__init__()
        self.folder = folder or tempfile.gettempdir()
        self._proc: subprocess.Popen | None = None
        self._sock: socket.socket | None = None
        self._sock_lock = threading.Lock()
        self._pending_subs: list[tuple[str, str, str]] = []
        self._position = 0.0
        self._duration = 0.0
        self._tracks = "[]"
        self._playlist_pos = -1
        self._paused = False
        self._music = False
        self._end_reason = ""
        self._ipc_event.connect(self._on_event)
        self._req = 0
        self._gen = 0             # which mpv run an event belongs to (a closed earlier run is ignored)

    # ---------------------------------------------------------------- state for the screens

    position = Property(float, lambda s: s._position, notify=changed)
    duration = Property(float, lambda s: s._duration, notify=changed)
    tracks = Property(str, lambda s: s._tracks, notify=changed)
    playlistPos = Property(int, lambda s: s._playlist_pos, notify=changed)
    running = Property(bool, lambda s: s._proc is not None and s._proc.poll() is None, notify=changed)
    paused = Property(bool, lambda s: s._paused, notify=changed)
    music = Property(bool, lambda s: s._music, notify=changed)        # the current run is music (no picture)

    # ---------------------------------------------------------------- starting

    def _common(self, ipc: str, conf: str, hwdec: str) -> list[str]:
        return _mpv_command() + ["--fs", "--force-window=immediate", "--no-terminal", "--idle=no", "--keep-open=no",
                f"--input-ipc-server={ipc}", f"--input-conf={conf}", "--input-default-bindings=yes",
                "--cursor-autohide=always",
                # Light settings for small boxes like the Raspberry Pi (as Pi media players use): OpenGL instead of
                # mpv's newer Vulkan output, simple scaling (mpv's "fast" profile), all cores for decoding, and drop a
                # frame rather than fall behind. A ~/.config/mpv/mpv.conf can still change anything.
                "--vo=gpu,", "--gpu-api=opengl", "--scale=bilinear", "--dscale=bilinear", "--cscale=bilinear",
                "--dither=no", "--correct-downscaling=no", "--linear-downscaling=no", "--sigmoid-upscaling=no",
                "--deband=no", "--vd-lavc-threads=4", "--framedrop=vo",
                f"--hwdec={hwdec}", "--cache=yes", "--volume=100", "--demuxer-max-bytes=150MiB", "--network-timeout=60",
                "--sub-auto=no", "--audio-display=no", "--screenshot-template=", "--save-position-on-quit=no",
                "--osd-duration=2500", "--native-keyrepeat=no", "--input-ar-delay=600", "--input-ar-rate=5", "--osd-font-size=40", "--osd-on-seek=no",
                # streaminc's overlay and menus for the remote (mpv's own controls need a mouse)
                "--osc=no", f"--scripts-append={os.path.join(HERE, 'mpv', 'streaminc.lua')}",
                # subtitle background and size chosen in the player (⚙), kept on the box
                f"--script-opts-append=streaminc-prefs={os.path.join(prefs_folder(), 'player.json')}"]

    def _launch(self, args: list[str]) -> None:
        self.stop()
        self._position = self._duration = 0.0
        self._tracks = "[]"
        self._end_reason = ""
        self._playlist_pos = -1
        self._paused = False
        self._music = False
        self._gen += 1
        gen = self._gen
        full_volume()
        env = dict(os.environ)
        env.pop("QT_QPA_PLATFORM", None)
        try:
            self._proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sys.stderr, env=env)
        except OSError as e:
            print(f"mpv didn't start: {e}", file=sys.stderr, flush=True)
            self.finished.emit("error", 0.0, 0.0)
            return
        proc = self._proc
        ipc = args[[i for i, a in enumerate(args) if a.startswith("--input-ipc-server=")][0]].split("=", 1)[1]
        threading.Thread(target=self._reader, args=(proc, ipc, gen), daemon=True).start()
        self.changed.emit()

    @Slot(str, float, str, str, str, str, str, str)
    def playFile(self, url: str, start: float, title: str, alang: str, slang: str, subs_json: str, hwdec: str,
                 info_json: str = "{}"):
        """A movie or an episode. subs_json: [[url, title, lang], ...] added (and the first selected) once it opens."""
        ipc = os.path.join(self.folder, f"mpv-{secrets.token_hex(4)}.sock")
        args = self._common(ipc, os.path.join(HERE, "mpv", "movie.conf"), hwdec or "no")
        info = os.path.join(self.folder, "streaminc-info.json")   # year and overview for the bar's Info
        try:
            with open(info, "w", encoding="utf-8") as f:
                f.write(info_json or "{}")
            args.append(f"--script-opts-append=streaminc-info={info}")
        except OSError:
            pass
        args += [f"--force-media-title={title}"]
        if start > 1:
            args.append(f"--start={start:.1f}")
        if alang:
            args.append(f"--alang={alang}")
        if slang:                       # the subtitle language from Settings: a matching track in the file is shown
            args.append(f"--slang={slang}")
        self._pending_subs = [tuple(x) for x in json.loads(subs_json or "[]")]
        if display.ENABLED:             # the TV's refresh rate follows the film (streaminc.lua asks: "rate <fps>")
            args.append("--script-opts-append=streaminc-rate=yes")
        args.append(url)
        self._launch(args)

    @Slot(str, int, str, str)
    def playLive(self, channels_json: str, index: int, aspect: str, hwdec: str):
        """Live TV: every channel in one playlist, so ↑/↓ and CH+/CH- change channel inside mpv."""
        channels = json.loads(channels_json)
        playlist = os.path.join(self.folder, "live.m3u")
        with open(playlist, "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n")
            for ch in channels:
                name = (str(ch.get("number") or "") + "  " + str(ch.get("name") or "")).strip()
                f.write(f"#EXTINF:-1,{name}\n{ch['url']}\n")
        ipc = os.path.join(self.folder, f"mpv-{secrets.token_hex(4)}.sock")
        args = self._common(ipc, os.path.join(HERE, "mpv", "live.conf"), hwdec or "no")
        args += [f"--playlist={playlist}", f"--playlist-start={max(0, index)}", "--loop-playlist=inf",
                 f"--video-aspect-override={'16:9' if aspect != 'fit' else 'no'}", "--cache-secs=4",
                 "--script-opts-append=streaminc-live=yes"] + (["--script-opts-append=streaminc-rate=yes"] if display.ENABLED else [])
        self._pending_subs = []
        self._launch(args)

    @Slot(str, str, str)
    def playTrailer(self, url: str, title: str, hwdec: str):
        """A trailer from YouTube: yt-dlp finds the video (no account); up to 1080p, H.264 first (smooth on a Pi)."""
        from . import ytdlp
        ipc = os.path.join(self.folder, f"mpv-{secrets.token_hex(4)}.sock")
        args = self._common(ipc, os.path.join(HERE, "mpv", "movie.conf"), hwdec or "no")
        args += [f"--force-media-title={title}", "--ytdl=yes",
                 "--ytdl-format=bestvideo[height<=1080][vcodec^=avc1]+bestaudio[ext=m4a]/best[height<=1080][vcodec^=avc1]/best[height<=1080]/best"]
        own = ytdlp.usable(prefs_folder())
        if own:
            args.append(f"--script-opts-append=ytdl_hook-ytdl_path={own}")
        self._pending_subs = []
        args.append(url)
        self._launch(args)

    @Slot(str, str, str)
    def playYoutube(self, url: str, title: str, hwdec: str):
        """A video from the YouTube page (its own call: the trailers' stays as it is). yt-dlp finds it (no account);
        up to 1080p, H.264 first (smooth on a Pi); the player's bar for seeking."""
        from . import ytdlp
        ipc = os.path.join(self.folder, f"mpv-{secrets.token_hex(4)}.sock")
        args = self._common(ipc, os.path.join(HERE, "mpv", "movie.conf"), hwdec or "no")
        args += [f"--force-media-title={title}", "--ytdl=yes",
                 "--ytdl-format=bestvideo[height<=1080][vcodec^=avc1]+bestaudio[ext=m4a]/best[height<=1080][vcodec^=avc1]/best[height<=1080]/best"]
        own = ytdlp.usable(prefs_folder())
        if own:
            args.append(f"--script-opts-append=ytdl_hook-ytdl_path={own}")
        self._pending_subs = []
        args.append(url)
        self._launch(args)

    @Slot(str, int)
    def playMusic(self, urls_json: str, index: int):
        """Music: the songs in one playlist, sound only (no window), so streaminc's screens stay on the TV and you
        can keep browsing while it plays. A movie or Live TV replaces it."""
        playlist = os.path.join(self.folder, "music.m3u")
        with open(playlist, "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n")
            for u in json.loads(urls_json):
                f.write(u + "\n")
        ipc = os.path.join(self.folder, f"mpv-{secrets.token_hex(4)}.sock")
        args = _mpv_command() + ["--video=no", "--force-window=no", "--no-terminal", "--idle=no", "--keep-open=no",
                                 f"--input-ipc-server={ipc}", "--input-default-bindings=no", "--osc=no",
                                 "--cache=yes", "--volume=100", "--network-timeout=60", "--gapless-audio=weak",
                                 "--save-position-on-quit=no", f"--playlist={playlist}",
                                 f"--playlist-start={max(0, index)}"]
        self._pending_subs = []
        self._launch(args)
        self._music = True
        self.changed.emit()

    @Slot()
    def stop(self):
        proc = self._proc
        if proc is None:
            return
        self.command(["quit"])
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.kill()

    # ---------------------------------------------------------------- talking to mpv

    def _match_rate(self, fps: str) -> None:
        """mpv waits (paused) while the TV changes to the film's rate and shows a picture again, then plays."""
        try:
            if display.match(float(fps)):
                time.sleep(2.0)
        except ValueError:
            pass
        self.command(["script-message", "streaminc-rate-done"])

    @Slot("QVariantList")
    def command(self, cmd) -> None:
        with self._sock_lock:
            s = self._sock
            if s is None:
                return
            self._req += 1
            try:
                s.sendall((json.dumps({"command": list(cmd), "request_id": self._req}) + "\n").encode())
            except OSError:
                pass

    def _reader(self, proc: subprocess.Popen, ipc: str, gen: int) -> None:
        sock = None
        for _ in range(200):                       # mpv makes the socket as it starts
            if proc.poll() is not None:
                break
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(ipc)
                break
            except OSError:
                sock.close()
                sock = None
                time.sleep(0.05)
        if sock is not None:
            with self._sock_lock:
                self._sock = sock
            for i, prop in enumerate(("time-pos", "duration", "track-list", "playlist-pos", "pause"), start=1):
                self.command(["observe_property", i, prop])
            buf = b""
            while True:
                try:
                    data = sock.recv(65536)
                except OSError:
                    break
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    self._ipc_event.emit(json.dumps({"gen": gen, "line": line.decode("utf-8", "replace")}))
        proc.wait()
        with self._sock_lock:
            if self._sock is sock:
                self._sock = None
        try:
            os.remove(ipc)
        except OSError:
            pass
        self._ipc_event.emit(json.dumps({"gen": gen, "line": json.dumps({"event": "_exited", "code": proc.returncode})}))

    def _on_event(self, wrapped: str) -> None:
        try:
            outer = json.loads(wrapped)
            ev = json.loads(outer["line"])
        except (ValueError, KeyError):
            return
        if outer.get("gen") != self._gen:      # an earlier mpv that was replaced
            return
        name = ev.get("event")
        if name == "property-change":
            v = ev.get("data")
            p = ev.get("name")
            if p == "time-pos" and v is not None:
                self._position = float(v)
            elif p == "duration" and v is not None:
                self._duration = float(v)
            elif p == "track-list":
                self._tracks = json.dumps([{"id": t.get("id"), "type": t.get("type"), "lang": t.get("lang") or "",
                                            "title": t.get("title") or "", "selected": bool(t.get("selected")),
                                            "external": bool(t.get("external"))} for t in (v or [])
                                           if t.get("type") in ("audio", "sub")])
            elif p == "playlist-pos" and v is not None:
                self._playlist_pos = int(v)
            elif p == "pause":
                self._paused = bool(v)
            self.changed.emit()
        elif name == "file-loaded":
            subs, self._pending_subs = self._pending_subs, []
            for i, (url, title, lang) in enumerate(subs):
                self.command(["sub-add", url, "select" if i == 0 else "auto", title or "subtitle"] + ([lang] if lang else []))
        elif name == "client-message":
            args = ev.get("args") or []
            if len(args) >= 3 and args[0] == "streaminc" and args[1] == "rate":
                threading.Thread(target=self._match_rate, args=(args[2],), daemon=True).start()
            elif len(args) >= 2 and args[0] == "streaminc":
                self.asked.emit(str(args[1]), str(args[2]) if len(args) > 2 else "")
        elif name == "end-file":
            r = ev.get("reason") or ""
            if r in ("eof", "error", "quit", "stop") and not self._end_reason:
                self._end_reason = r
        elif name == "_exited":
            if self._proc is not None:
                self._proc = None
                reason = self._end_reason or ("error" if ev.get("code") not in (0, 4) else "quit")
                if reason == "stop":
                    reason = "quit"
                self.changed.emit()
                threading.Thread(target=display.restore, daemon=True).start()     # the TV's own refresh rate again
                self.finished.emit(reason, self._position, self._duration)
