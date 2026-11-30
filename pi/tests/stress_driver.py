"""Opens and closes the player again and again (movies and Live TV) and resizes the window while video plays: the
paths where the player used to crash on the Pi. python stress_driver.py <bridge url>; exit 0 = no crash."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QSG_RENDER_LOOP", "basic")
import faulthandler  # noqa: E402

faulthandler.enable(all_threads=True)
from PySide6.QtCore import QObject, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
import PySide6.QtQuick  # noqa: E402,F401  (the tests read Qt Quick items from Python)
from PySide6.QtTest import QTest  # noqa: E402

app = QGuiApplication(sys.argv[:1])
from streaminc_tv.app import load  # noqa: E402
from streaminc_tv.backend import Backend  # noqa: E402
from streaminc_tv.extplayer import Player  # noqa: E402
from streaminc_tv.bridge import Bridge  # noqa: E402
from streaminc_tv.relay import Relay  # noqa: E402
from streaminc_tv.store import Store  # noqa: E402

store = Store()
store.set(bridgeUrl=sys.argv[1], apiKey="k")
bridge = Bridge(store)
relay = Relay(bridge)
engine = QQmlApplicationEngine()
backend = Backend(bridge, "Stress box")      # kept: QML uses it
player = Player(os.environ.get("STREAMINC_HOME") or "/tmp")
win = load(engine, backend, player)
nav = win.findChild(QObject, "nav")
video = player
app_item = win.findChild(QObject, "app")
played = []


def page():
    it = nav.property("currentItem")
    return it.metaObject().className().split("_")[0] if it else ""


steps = []
for n in range(8):
    steps += [(1200, lambda: app_item.play({"kind": "movie", "id": 603, "title": "Stress"}, 0, {})),
              (4500, lambda: played.append(video.property("position"))),
              (0, lambda: win.resize(1280 + 64 * len(played) % 400, 720)),
              (600, lambda: QTest.keyClick(win, Qt.Key_Escape))]
for n in range(4):
    steps += [(800, lambda: app_item.push("LivePlayerPage.qml", {"channels": [{"id": "c1", "name": "One"}, {"id": "c2", "name": "Two"}], "index": 0})),
              (1500, lambda: player.command(["playlist-next"])),
              (2500, lambda: played.append(video.property("position"))),
              (0, lambda: QTest.keyClick(win, Qt.Key_Escape))]
steps.append((800, lambda: app.quit()))


def run(i=0):
    if i < len(steps):
        d, fn = steps[i]
        QTimer.singleShot(d, lambda: (fn(), run(i + 1)))


QTimer.singleShot(2500, run)
QTimer.singleShot(200000, app.quit)
code = app.exec()
player.stop()
relay.stop()
ok = len(played) == 12 and sum(1 for p in played if p and p > 0.2) >= 9 and not player.property("running")
print("played", [round(p or 0, 1) for p in played], "page", page(), flush=True)
os._exit(0 if ok else 1)
