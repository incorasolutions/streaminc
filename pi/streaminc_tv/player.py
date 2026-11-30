"""The video player: mpv (libmpv) drawn inside the Qt Quick screen with the GPU (mpv's render API on OpenGL), so the
on-screen controls sit on top of the picture. QML sees an `MpvVideo` item with a few properties and slots."""
from __future__ import annotations

import ctypes
import json
import locale
import os
import sys

from PySide6.QtCore import Property, QMetaObject, QObject, Qt, Signal, Slot
from PySide6.QtGui import QOpenGLContext
from PySide6.QtQml import QmlElement
from PySide6.QtQuick import QQuickFramebufferObject, QQuickOpenGLUtils

QML_IMPORT_NAME = "Streaminc"
QML_IMPORT_MAJOR_VERSION = 1

_mpv = None


def _lib():
    global _mpv
    if _mpv is None:
        locale.setlocale(locale.LC_NUMERIC, "C")   # libmpv needs it
        import mpv
        _mpv = mpv
    return _mpv


def _proc_address(_ctx, name):
    gl = QOpenGLContext.currentContext()
    if gl is None:
        return 0
    addr = gl.getProcAddress(name)
    return int(addr) if addr else 0


def _log(level, component, message):
    import sys
    print(f"mpv [{component}] {level}: {message.rstrip()}", file=sys.stderr)


class _Events(QObject):
    """mpv's own thread → the screen's thread."""
    changed = Signal(str, str)
    ended = Signal(str)
    redraw = Signal()
    ready = Signal()
    loaded = Signal()


class _Renderer(QQuickFramebufferObject.Renderer):
    """Draws mpv's picture. Qt creates, owns and frees the frame buffer (Python must not: a frame buffer freed by
    both crashes later). The mpv render context belongs to the video item, not to this renderer: it is made once and
    lives as long as the item (the app keeps one video item for its whole life)."""

    def __init__(self, item: "MpvVideo"):
        super().__init__()
        self.item = item

    def render(self):
        item = self.item
        if item._ctx is None:
            mpv = _lib()
            item._gpa = mpv.MpvGlGetProcAddressFn(_proc_address)       # kept on the item: mpv calls it later
            item._ctx = mpv.MpvRenderContext(item.mpv, "opengl", opengl_init_params={"get_proc_address": item._gpa})
            item._ctx.update_cb = item.events.redraw.emit
            item._renderer = self
            item.events.ready.emit()
        fbo = self.framebufferObject()
        gl = QOpenGLContext.currentContext().functions()
        for name, value in ((0x0CF2, 0), (0x0CF3, 0), (0x0CF4, 0), (0x0CF5, 4)):   # UNPACK_ROW_LENGTH/SKIP_ROWS/SKIP_PIXELS/ALIGNMENT
            gl.glPixelStorei(name, value)                                            # (Qt's text uploads leave them set)
        item._ctx.render(flip_y=False, opengl_fbo={"fbo": fbo.handle(), "w": fbo.width(), "h": fbo.height()})
        QQuickOpenGLUtils.resetOpenGLState()


@QmlElement
class MpvVideo(QQuickFramebufferObject):
    positionChanged = Signal()
    durationChanged = Signal()
    pausedChanged = Signal()
    tracksChanged = Signal()
    stateChanged = Signal()
    ended = Signal(str)            # "eof" / "error" / "stop"

    def __init__(self, parent=None):
        super().__init__(parent)
        mpv = _lib()
        # Raspberry Pi 5: the only video decoder in hardware is HEVC (H.265, through V4L2/DRM); H.264 and the rest are
        # decoded by the CPU (fast enough up to 1080p). Probing everything else (CUDA, Vulkan, VDPAU, VA-API) fails and
        # floods the log ("MESA: error: Export failed"), so only that one is tried. STREAMINC_HWDEC overrides it.
        hw = os.environ.get("STREAMINC_HWDEC") or "drm-copy"
        self.mpv = mpv.MPV(log_handler=_log, loglevel="warn", vo="libmpv", hwdec=hw, hwdec_codecs="hevc" if hw.startswith("drm") else "all",
                           keep_open="no", idle="yes", input_default_bindings=False,
                           input_vo_keyboard=False, osc=False, cache="yes", demuxer_max_bytes="150MiB",
                           network_timeout=60, sub_auto="no", audio_display="no",
                           **({"ao": os.environ["STREAMINC_MPV_AO"]} if os.environ.get("STREAMINC_MPV_AO") else {}))
        self._renderer = None
        self._ctx = None          # mpv's render context (see _Renderer)
        self._gpa = None
        self._position = 0.0
        self._duration = 0.0
        self._paused = False
        self._tracks = "[]"
        self._buffering = False
        self.events = _Events()
        self.events.redraw.connect(self.update, Qt.QueuedConnection)
        self.events.changed.connect(self._on_changed, Qt.QueuedConnection)
        self.events.ended.connect(self.ended, Qt.QueuedConnection)
        self.events.ready.connect(self._on_ready, Qt.QueuedConnection)
        self._pending: tuple[str, float] | None = None
        self._loaded = False
        self._subs_waiting: list[tuple[str, str, str]] = []
        self.events.loaded.connect(self._on_loaded, Qt.QueuedConnection)
        for prop in ("time-pos", "duration", "pause", "track-list", "paused-for-cache", "core-idle"):
            self.mpv.observe_property(prop, self._observer(prop))

        @self.mpv.event_callback("file-loaded")
        def _loaded(_ev):
            self.events.loaded.emit()

        @self.mpv.event_callback("end-file")
        def _end(ev):
            reason = getattr(ev.data, "reason", None)
            name = {0: "eof", 2: "stop", 3: "stop", 4: "error"}.get(int(reason) if reason is not None else -1, "stop")
            self.events.ended.emit(name)

    def createRenderer(self):
        return _Renderer(self)                     # Qt owns it

    # ---------------------------------------------------------------- mpv → QML

    def _observer(self, prop):
        def cb(_name, value):
            try:
                text = json.dumps(value, default=str)
            except (TypeError, ValueError):
                text = "null"
            self.events.changed.emit(prop, text)
        return cb

    def _on_changed(self, prop: str, text: str):
        value = json.loads(text)
        if prop == "time-pos":
            self._position = float(value or 0)
            self.positionChanged.emit()
        elif prop == "duration":
            self._duration = float(value or 0)
            self.durationChanged.emit()
        elif prop == "pause":
            self._paused = bool(value)
            self.pausedChanged.emit()
        elif prop == "track-list":
            tracks = [{"id": t.get("id"), "type": t.get("type"), "lang": t.get("lang") or "",
                       "title": t.get("title") or "", "codec": t.get("codec") or "", "selected": bool(t.get("selected")),
                       "channels": t.get("demux-channel-count") or 0, "external": bool(t.get("external"))}
                      for t in (value or []) if t.get("type") in ("audio", "sub")]
            self._tracks = json.dumps(tracks)
            self.tracksChanged.emit()
        elif prop == "paused-for-cache":
            self._buffering = bool(value)
            self.stateChanged.emit()

    position = Property(float, lambda s: s._position, notify=positionChanged)
    duration = Property(float, lambda s: s._duration, notify=durationChanged)
    paused = Property(bool, lambda s: s._paused, notify=pausedChanged)
    tracks = Property(str, lambda s: s._tracks, notify=tracksChanged)
    buffering = Property(bool, lambda s: s._buffering, notify=stateChanged)

    # ---------------------------------------------------------------- QML → mpv

    def _on_loaded(self):
        self._loaded = True
        waiting, self._subs_waiting = self._subs_waiting, []
        for sub in waiting:
            self.addSubtitle(*sub)

    def _on_ready(self):
        if self._pending:
            url, start = self._pending
            self._pending = None
            self.play(url, start)

    @Slot(str, float)
    def play(self, url: str, start: float = 0.0):
        if self._ctx is None:               # the picture isn't set up yet: start as soon as it is
            self._pending = (url, start)
            self.update()
            return
        self._loaded = False
        if start > 0:
            self.mpv.loadfile(url, start=f"{start:.3f}")
        else:
            self.mpv.loadfile(url)
        self.mpv.pause = False

    @Slot()
    def stop(self):
        self.mpv.command("stop")

    @Slot()
    def togglePause(self):
        self.mpv.pause = not self.mpv.pause

    @Slot(float)
    def seek(self, seconds: float):
        self.mpv.command("seek", str(seconds), "relative+exact")

    @Slot(float)
    def seekTo(self, seconds: float):
        self.mpv.command("seek", str(seconds), "absolute")

    @Slot(int)
    def setAudio(self, track_id: int):
        self.mpv.aid = track_id if track_id > 0 else "no"

    @Slot(int)
    def setSubtitle(self, track_id: int):
        self.mpv.sid = track_id if track_id > 0 else "no"

    @Slot(str, str, str)
    def addSubtitle(self, url: str, title: str, lang: str):
        if not self._loaded:                 # subtitles join the file once it is open
            self._subs_waiting.append((url, title, lang))
            return
        args = [url, "select", title or "subtitle"] + ([lang] if lang else [])
        try:
            self.mpv.command("sub-add", *args)
        except Exception as e:  # noqa: BLE001
            print(f"subtitle not added: {e}", file=sys.stderr)

    @Slot(float)
    def setSubtitleDelay(self, seconds: float):
        self.mpv.sub_delay = seconds

    @Slot(str)
    def setAspect(self, mode: str):
        """'fit' (as broadcast), 'zoom' (fill 16:9, crop), 'stretch' (force 16:9)."""
        self.mpv.video_aspect_override = "16:9" if mode == "stretch" else "-1"
        self.mpv.panscan = 1.0 if mode == "zoom" else 0.0

    @Slot(str, result=str)
    def mpvProperty(self, name: str) -> str:
        try:
            return json.dumps(self.mpv._get_property(name), default=str)
        except Exception:  # noqa: BLE001
            return "null"

    def release(self):
        """At exit: stop mpv's callbacks before anything is freed (render context first, then mpv)."""
        try:
            self.mpv.command("stop")
        except Exception:  # noqa: BLE001
            pass
        if self._ctx is not None:
            self._ctx.update_cb = None


_ = ctypes  # (kept for libmpv's ctypes callbacks)
