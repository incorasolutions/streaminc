"""Start streaminc on the box: full screen on the TV inside the `cage` kiosk display server (the service does that;
mpv opens on top of it for video), or in a window with --window (for trying it on a PC)."""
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


def load(engine, backend, player=None, idle=None):
    """Main.qml with `api` (the backend), `player` (mpv) and `app` (navigation + bridge calls) for every screen."""
    from PySide6.QtCore import QObject, QUrl
    engine.rootContext().setContextProperty("api", backend)
    engine.rootContext().setContextProperty("player", player)
    engine.rootContext().setContextProperty("idle", idle)
    engine.load(QUrl.fromLocalFile(os.path.join(os.path.dirname(__file__), "qml", "Main.qml")))
    if not engine.rootObjects():
        return None
    win = engine.rootObjects()[0]
    engine.rootContext().setContextProperty("app", win.findChild(QObject, "app"))
    return win


def main(argv: list[str] | None = None) -> int:
    import faulthandler
    from .store import folder as _folder
    # The log (and where a crash happened) also goes to a file: on the TV box the app runs in its own login session,
    # so its output is filed under the streaminc user, not the service (journalctl -b _UID=$(id -u streaminc)).
    try:
        if sys.stderr.isatty():                 # started by hand in a terminal: keep the output there
            raise OSError
        _logf = open(os.path.join(_folder(), "streaminc.log"), "a", buffering=1)
        if _logf.tell() > 2_000_000:
            _logf.truncate(0)
        os.dup2(_logf.fileno(), 2)
        sys.stderr = os.fdopen(2, "w", buffering=1)
    except OSError:
        pass
    faulthandler.enable(all_threads=True)       # a crash prints where it happened
    ap = argparse.ArgumentParser(prog="streaminc-tv")
    ap.add_argument("--window", action="store_true", help="run in a window (not full screen)")
    ap.add_argument("--name", help="this box's name on the bridge (default: from the host name)")
    args = ap.parse_args(argv)

    os.environ["QT_QPA_PLATFORMTHEME"] = ""          # streaminc has its own look (no desktop theme, no qt6ct warnings)
    if os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "wayland")
        os.environ.setdefault("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1")
    elif not args.window and not os.environ.get("DISPLAY"):
        # No display server: Qt alone on the screen (video then can't open on top; the service uses cage).
        os.environ.setdefault("QT_QPA_PLATFORM", "eglfs")
        os.environ.setdefault("QT_QPA_EGLFS_HIDECURSOR", "1")
        os.environ.setdefault("QT_QPA_EGLFS_ALWAYS_SET_MODE", "1")
        _kms_config()

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("streaminc")
    app.setOrganizationName("streaminc")
    from PySide6.QtGui import QCursor, QFont
    if not args.window:                       # on the TV: no mouse pointer over streaminc
        from PySide6.QtCore import Qt as _Qt
        app.setOverrideCursor(QCursor(_Qt.BlankCursor))
    font = QFont("Inter")                     # falls back to the system font when Inter isn't installed
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)

    from . import keys
    remote = keys.install(app)                # the TV remote's OK / Back / CH± even when Qt doesn't know them; idle time
    from .backend import Backend
    from .extplayer import Player
    from .store import folder
    from .bridge import Bridge
    from .relay import Relay
    from .store import Store

    bridge = Bridge(Store())
    relay = Relay(bridge)
    backend = Backend(bridge, args.name)
    remote.tap = backend.tap
    player = Player(os.environ.get("XDG_RUNTIME_DIR") or folder())
    from . import ytdlp
    ytdlp.refresh_in_background(folder())     # trailers: an up-to-date yt-dlp (weekly)
    from .cache import Cache                  # pictures and information kept on the box: everything loads instantly
    import threading
    box_cache = Cache(folder())
    bridge.cache = box_cache
    backend.cache = box_cache
    threading.Thread(target=box_cache.prune, daemon=True).start()

    engine = QQmlApplicationEngine()
    win = load(engine, backend, player, remote)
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
    player.stop()
    relay.stop()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)                              # no teardown races between Qt and Python threads at exit


if __name__ == "__main__":
    sys.exit(main())
