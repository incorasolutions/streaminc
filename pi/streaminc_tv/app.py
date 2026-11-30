"""Start streaminc on the box: full screen on the TV (eglfs, straight on the GPU, no desktop), or in a window with
--window (for trying it on a PC)."""
from __future__ import annotations

import argparse
import os
import signal
import sys


def _kms_config() -> None:
    """Raspberry Pi 5 (and others) have a render-only GPU card next to the display card: point Qt at the card with
    a connected screen."""
    if os.environ.get("QT_QPA_EGLFS_KMS_CONFIG"):
        return
    import glob
    import json
    cards = sorted({p.split("/")[-1].split("-")[0] for p in glob.glob("/sys/class/drm/card*-*")})
    chosen = None
    for card in cards:
        for status in glob.glob(f"/sys/class/drm/{card}-*/status"):
            try:
                if open(status).read().strip() == "connected":
                    chosen = card
                    break
            except OSError:
                pass
        if chosen:
            break
    chosen = chosen or (cards[0] if cards else None)
    if not chosen:
        return
    from .store import folder
    path = os.path.join(folder(), "kms.json")
    with open(path, "w") as f:
        json.dump({"device": f"/dev/dri/{chosen}", "hwcursor": False}, f)
    os.environ["QT_QPA_EGLFS_KMS_CONFIG"] = path


def load(engine, backend):
    """Main.qml with `api` (the backend) and `app` (navigation + bridge calls) visible to every screen."""
    from PySide6.QtCore import QObject, QUrl
    engine.rootContext().setContextProperty("api", backend)
    engine.load(QUrl.fromLocalFile(os.path.join(os.path.dirname(__file__), "qml", "Main.qml")))
    if not engine.rootObjects():
        return None
    win = engine.rootObjects()[0]
    engine.rootContext().setContextProperty("app", win.findChild(QObject, "app"))
    return win


def main(argv: list[str] | None = None) -> int:
    import faulthandler
    faulthandler.enable(all_threads=True)       # a crash prints where it happened (journalctl -u streaminc-tv)
    ap = argparse.ArgumentParser(prog="streaminc-tv")
    ap.add_argument("--window", action="store_true", help="run in a window (not full screen)")
    ap.add_argument("--name", help="this box's name on the bridge (default: from the host name)")
    args = ap.parse_args(argv)

    # mpv draws inside Qt Quick: OpenGL, and one render thread (mpv and Qt's threaded loop don't mix well).
    os.environ.setdefault("QSG_RENDER_LOOP", "basic")
    os.environ["QT_QPA_PLATFORMTHEME"] = ""          # streaminc has its own look (no desktop theme, no qt6ct warnings)
    if not args.window and not os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "eglfs")
        os.environ.setdefault("QT_QPA_EGLFS_HIDECURSOR", "1")
        os.environ.setdefault("QT_QPA_EGLFS_ALWAYS_SET_MODE", "1")
        _kms_config()

    from PySide6.QtCore import QObject, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("streaminc")
    app.setOrganizationName("streaminc")
    from PySide6.QtGui import QFont
    font = QFont("Inter")                     # falls back to the system font when Inter isn't installed
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)

    # A crash while a video played (the Pi's hardware decoder or graphics driver): next time, play with the
    # processor only, and say so. Settings → Hardware video decoding turns it back on.
    from .store import Store as _Store
    _st = _Store()
    crashed_playing = bool(_st.get("ui.playing"))
    if crashed_playing:
        _st.set(**{"ui.playing": "", "ui.hwdec": "no", "ui.crashNotice": "1"})
    if not os.environ.get("STREAMINC_HWDEC") and _st.get("ui.hwdec") == "no":
        os.environ["STREAMINC_HWDEC"] = "no"
    from . import keys
    remote = keys.install(app)                # the TV remote's OK / Back / CH± even when Qt doesn't know them  # noqa: F841
    from . import player  # noqa: F401  (registers MpvVideo for QML)
    from .backend import Backend
    from .bridge import Bridge
    from .relay import Relay
    from .store import Store

    bridge = Bridge(Store())
    relay = Relay(bridge)
    backend = Backend(bridge, args.name)

    engine = QQmlApplicationEngine()
    win = load(engine, backend)
    if win is None:
        return 1
    if not args.window:
        win.showFullScreen()

    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick = QTimer()          # lets Python see the signals while Qt runs
    tick.start(500)
    tick.timeout.connect(lambda: None)
    code = app.exec()
    bridge.store.set(**{"ui.playing": ""})     # a normal stop (restart, update, shutdown) isn't a crash
    video = win.findChild(QObject, "video")
    if video is not None:
        video.release()                         # mpv stops calling back before anything is freed
    relay.stop()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)                              # no teardown races between Qt, mpv and Python at exit


if __name__ == "__main__":
    sys.exit(main())
