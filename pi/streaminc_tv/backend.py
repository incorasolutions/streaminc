"""What the screens (QML) talk to: every bridge call runs in the background and answers through a `Reply`
(finished(ok, json)), so the screen never freezes. Pictures and video go through the box's own relay."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot

from . import cache as cache_mod
from . import display

from . import VERSION
from .bridge import Bridge, BridgeError, home_url

# Two- and three-letter codes of the same language (mpv reports what the file says: "ru", "rus", "Russian"…).
_LANG = {"ro": "rum ron romanian", "ru": "rus russian", "en": "eng english", "uk": "ukr ukrainian", "fr": "fre fra french",
         "de": "ger deu german", "es": "spa spanish", "it": "ita italian", "hu": "hun hungarian", "pl": "pol polish",
         "pt": "por portuguese", "tr": "tur turkish", "bg": "bul bulgarian", "sr": "srp serbian", "hr": "hrv croatian",
         "cs": "cze ces czech", "nl": "dut nld dutch", "el": "gre ell greek", "ja": "jpn japanese", "ko": "kor korean",
         "zh": "chi zho chinese", "ar": "ara arabic", "he": "heb hebrew", "sv": "swe swedish", "fi": "fin finnish",
         "da": "dan danish", "no": "nor nob norwegian", "md": "mol rum ron moldovan"}


def same_language(a: str, b: str) -> bool:
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    for k, v in _LANG.items():
        names = {k, *v.split()}
        if a in names and b in names:
            return True
    return False


def _on_the_box() -> bool:
    """Running as the TV box's own user (the streaminc service), not in a window on a PC."""
    import getpass
    try:
        return getpass.getuser() == "streaminc" and os.path.exists("/usr/lib/streaminc-tv/install-update")
    except Exception:  # noqa: BLE001
        return False


def version_tuple(v: str) -> tuple:
    out = []
    for part in re.split(r"[.-]", v or "0"):     # 0.50.0, and from 1.0 on: 1.0-v0000.s0000.t0000.m0000.b0001.os0000
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits or 0))
    return tuple(out)


class Reply(QObject):
    finished = Signal(bool, str)     # ok, JSON (or the error message)


class Backend(QObject):
    _deliver = Signal(QObject, bool, str)
    stateChanged = Signal()

    def __init__(self, bridge: Bridge, device_name: str | None = None):
        super().__init__()
        self.bridge = bridge
        self.device = device_name or bridge.store.get("deviceName") or f"streaminc box ({socket.gethostname()})"
        self.pool = ThreadPoolExecutor(6)
        self._live: set[Reply] = set()
        self._deliver.connect(self._on_deliver, Qt.QueuedConnection)
        self._health: dict = {}
        bridge.device_name = self.device
        self._fails = 0                    # connection tries that failed since the last success (activity log)
        self._fail_since = 0.0
        self._last_error = ""
        self._connected_once = False
        self._watching = False
        self._apply_control(bridge.store.get("control") or {}, save=False)

    # ---------------------------------------------------------------- background calls

    def _run(self, fn) -> Reply:
        reply = Reply()
        self._live.add(reply)

        def work():
            try:
                result = fn()
                self._deliver.emit(reply, True, json.dumps(result))
            except BridgeError as e:
                self._deliver.emit(reply, False, str(e))
            except Exception as e:  # noqa: BLE001
                self._deliver.emit(reply, False, f"{e.__class__.__name__}: {e}")
        self.pool.submit(work)
        return reply

    def _on_deliver(self, reply: Reply, ok: bool, payload: str):
        reply.finished.emit(ok, payload)
        self._live.discard(reply)
        reply.deleteLater()

    cache = None                      # cache.Cache (set at start): information kept on the box

    def _cache_key(self, path: str) -> str:
        return (getattr(self.bridge, "profile", "") or "") + " " + path

    def _fetch_meta(self, path: str):
        """For pre-loading: ask the bridge unless the box has a fresh copy; keep it."""
        key = self._cache_key(path)
        if self.cache.meta_get(key, cache_mod.META_MAX_AGE) is not None:
            return
        self.cache.meta_put(key, self.bridge.call("GET", path, timeout=45))

    def _cached_get(self, path: str, kind: str) -> Reply:
        key = self._cache_key(path)
        if kind == "cache":
            fresh = self.cache.meta_get(key, cache_mod.META_MAX_AGE)
            if fresh is not None:
                return self._run(lambda: fresh)

        def go():
            try:
                r = self.bridge.call("GET", path, timeout=45 if kind == "cache" else 20)
            except BridgeError:
                old = self.cache.meta_get(key)          # the bridge is slow or away: the box's copy
                if old is not None:
                    return old
                raise
            self.cache.meta_put(key, r)
            if path == "/api/library" and isinstance(r, dict):   # pre-load the library's pictures and details
                self.cache.warm(r, self.bridge.fetch_image, self._fetch_meta)
            return r
        return self._run(go)

    @Slot(str, str, str, result=QObject)
    def request(self, method: str, path: str, body: str = "") -> Reply:
        if method == "GET" and self.cache is not None and "/releases" not in path:
            kind = self.cache.kind(path)
            if kind:
                return self._cached_get(path, kind)
        data = json.loads(body) if body else None
        # release searches ask every indexer (a whole season can take minutes; the bridge gives up at 170 s)
        slow = method != "GET" or "/releases" in path
        return self._run(lambda: self.bridge.call(method, path, json=data, timeout=180 if "/releases" in path else 120 if slow else 45))

    @Slot(str, result=QObject)
    def get(self, path: str) -> Reply:
        return self.request("GET", path, "")

    # ---------------------------------------------------------------- connecting

    def _remember(self, h: dict) -> dict:
        self._health = h
        fails, since, err = self._fails, self._fail_since, self._last_error
        self._fails, self._fail_since, self._last_error = 0, 0.0, ""
        self.pool.submit(self._after_connect, fails, since, err)
        self.stateChanged.emit()
        return {**h, "route": self.bridge.route, "secureError": self.bridge.secure_error}

    @Slot(result=QObject)
    def connectBridge(self) -> Reply:
        def go():
            try:
                h = self.bridge.connect(self.device)
            except Exception as e:
                self._fails += 1
                self._fail_since = self._fail_since or time.time()
                self._last_error = str(e)[:160]
                raise
            return self._remember(h)
        return self._run(go)

    @Slot(str, str, result=QObject)
    def pair(self, address: str, key: str) -> Reply:
        """At home with the bridge's address and its key (the owner's), like the TV app's setup."""
        def go():
            self.bridge.store.set(bridgeUrl=home_url(address), apiKey=key.strip())
            return self._remember(self.bridge.connect(self.device))
        return self._run(go)

    @Slot(str, str, result=QObject)
    def join(self, address: str, code: str) -> Reply:
        def go():
            self.bridge.join(address, code, self.device)
            return self._remember(self.bridge.connect(self.device))
        return self._run(go)

    @Slot()
    def forget(self):
        """Unpair this box (only here: nothing on the server is touched)."""
        s = self.bridge.store
        for k in ("apiKey", "deviceKey", "deviceCert", "bridgeCa", "remoteHost", "remotePort", "activeHost", "activePort",
                  "lastRoute", "profileId", "profileName", "profileKids"):
            s.data.pop(k, None)
        s.set()
        self.bridge.route = ""
        self._health = {}
        self.stateChanged.emit()

    configured = Property(bool, lambda s: bool(s.bridge.url and s.bridge.key), notify=stateChanged)
    route = Property(str, lambda s: s.bridge.route, notify=stateChanged)
    health = Property(str, lambda s: json.dumps(s._health), notify=stateChanged)
    version = Property(str, lambda s: VERSION, constant=True)
    deviceName = Property(str, lambda s: s.device, constant=True)
    bridgeAddress = Property(str, lambda s: s.bridge.address, notify=stateChanged)

    # ---------------------------------------------------------------- Control (set on the bridge) + activity log

    def _apply_control(self, c: dict, save: bool = True) -> None:
        """What the bridge's setup page (Control) says this box does by itself."""
        if not isinstance(c, dict):
            return
        if save and c != self.bridge.store.get("control"):
            self.bridge.store.set(control=c)

        def num(key, default, lo, hi):
            try:
                return max(lo, min(hi, int(c.get(key, default))))
            except (TypeError, ValueError):
                return default
        cache_mod.IMG_LIMIT = num("cacheGb", 3, 1, 100) * 1024 ** 3
        cache_mod.META_MAX_AGE = num("detailsDays", 3, 1, 60) * 86400
        self._retry = num("retrySeconds", 15, 5, 600)
        display.ENABLED = c.get("refresh", "match") != "off"     # the TV's refresh rate follows the video
        saver = (num("screensaverMinutes", 10, 0, 240), c.get("sleepTv") if c.get("sleepTv") in ("standby", "keep") else "standby")
        if saver != getattr(self, "_saver", None):
            self._saver = saver
            self.stateChanged.emit()
        look = {k: c.get(k, d) != "off" for k, d in (("tint", "on"), ("motion", "on"), ("sounds", "off"), ("welcome", "on"))}
        look["off"] = [str(x) for x in c.get("off") or [] if isinstance(x, str)]
        if look != getattr(self, "_look", None):
            self._look = look
            self.stateChanged.emit()
        # system updates: streamincos reads this file (strictly: mode=restart|install|off, time=HH:MM)
        mode = c.get("osUpdates") if c.get("osUpdates") in ("restart", "install", "off") else None
        at = c.get("osUpdateTime") if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(c.get("osUpdateTime", ""))) else None
        protect = c.get("protect") if c.get("protect") in ("keep", "on", "off") else "keep"
        when = c.get("protectRestart") if c.get("protectRestart") in ("next", "now") else "next"
        screen = c.get("screen") if c.get("screen") in ("keep", "auto", "720p", "1080p", "2160p") else "keep"
        if save and mode and at:
            text = f"mode={mode}\ntime={at}\nprotect={protect}\nprotect_restart={when}\nscreen={screen}\n"
            p = os.path.join(os.path.dirname(self.bridge.store.path), "os-updates.conf")
            try:
                with open(p, encoding="utf-8") as f:
                    same = f.read() == text
            except OSError:
                same = False
            if not same:
                try:
                    with open(p + ".tmp", "w", encoding="utf-8") as f:
                        f.write(text)
                    os.chmod(p + ".tmp", 0o644)
                    os.replace(p + ".tmp", p)
                except OSError:
                    pass

    retrySeconds = Property(int, lambda s: s._retry, notify=stateChanged)
    screensaverMinutes = Property(int, lambda s: s._saver[0], notify=stateChanged)     # 0 = no screensaver
    sleepTv = Property(str, lambda s: s._saver[1], notify=stateChanged)                # the sleep timer: "standby" the TV too
    look = Property(str, lambda s: json.dumps(s._look), notify=stateChanged)            # v2.0 look and feature switches (Control)

    TAP = os.path.join(os.path.dirname(__file__), "sounds", "tap.wav")

    @Slot()
    def tap(self):
        """The soft tap sound (Control → Sounds); needs aplay, quietly nothing without it."""
        now = time.monotonic()
        if not self._look.get("sounds") or now - getattr(self, "_tapped", 0) < 0.08 or not shutil.which("aplay"):
            return
        self._tapped = now
        try:
            subprocess.Popen(["aplay", "-q", self.TAP], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    def _report(self, kind: str, text: str, level: str = "info") -> None:
        """Tell the bridge what the box did by itself (the owner's activity log). Never fails."""
        try:
            self.bridge.call("POST", "/api/log", json={"kind": kind, "text": text, "level": level}, timeout=15)
        except Exception:  # noqa: BLE001 — an older bridge, or away: nothing to do
            pass

    def _os_update_report(self) -> None:
        p = os.path.join(os.path.dirname(self.bridge.store.path), "os-update-last.json")
        try:
            with open(p, encoding="utf-8") as f:
                last = json.load(f)
        except (OSError, ValueError):
            return
        at = int(last.get("at") or 0)
        if at and at > int(self.bridge.store.get("osReportedAt") or 0):
            self._report("updates", f"System update ({last.get('how', '')}): {last.get('message', '')}",
                         "warning" if last.get("state") == "failed" else "info")
            self.bridge.store.set(osReportedAt=at)

    def _protect_report(self) -> None:
        """The protected system's and the screen's state (written by streamincos every 15 minutes), when it changed."""
        for name, kind, label in (("os-protect.json", "protection", "Protected system"), ("os-screen.json", "screen", "TV picture")):
            p = os.path.join(os.path.dirname(self.bridge.store.path), name)
            try:
                with open(p, encoding="utf-8") as f:
                    st = json.load(f)
            except (OSError, ValueError):
                continue
            key = f"{st.get('now')}/{st.get('next')}/{st.get('message', '')}"
            if key == self.bridge.store.get(f"{kind}Reported"):
                continue
            now, nxt, msg = st.get("now"), st.get("next"), st.get("message") or ""
            text = f"{label}: {now}" + ("" if nxt == now else f" now, {nxt} from the next restart")
            if msg:
                text += f" ({msg})"
            failed = st.get("wanted") not in ("keep", None, nxt)
            self._report(kind, text, "warning" if failed else "info")
            self.bridge.store.set(**{f"{kind}Reported": key})

    def _after_connect(self, fails: int, since: float, err: str) -> None:
        try:
            self._apply_control(self.bridge.call("GET", "/api/box/control", timeout=15))
        except Exception:  # noqa: BLE001 — an older bridge: the box keeps its own defaults
            pass
        where = f"{self.bridge.route}, {self.bridge.address}"
        text = (f"Connected ({where})" if self._connected_once else f"Box started ({VERSION}), connected ({where})")
        if fails:
            text += f" after {fails} failed tries in {int(time.time() - since)} s (last: {err})"
        self._connected_once = True
        self._report("connection", text, "warning" if fails >= 5 else "info")
        self._os_update_report()
        self._protect_report()
        if not self._watching:          # then every 30 minutes: Control changes and system update results
            self._watching = True

            def loop():
                while True:
                    time.sleep(1800)
                    try:
                        self._apply_control(self.bridge.call("GET", "/api/box/control", timeout=15))
                        self.stateChanged.emit()
                    except Exception:  # noqa: BLE001
                        pass
                    self._os_update_report()
                    self._protect_report()
            threading.Thread(target=loop, daemon=True).start()

    # ---------------------------------------------------------------- profiles

    @Slot(str)
    def useProfile(self, profile_json: str):
        self.bridge.switch_profile(json.loads(profile_json))
        self.stateChanged.emit()

    profileId = Property(str, lambda s: s.bridge.profile or "main", notify=stateChanged)
    profileName = Property(str, lambda s: s.bridge.store.get("profileName", ""), notify=stateChanged)
    profileKids = Property(bool, lambda s: bool(s.bridge.store.get("profileKids")), notify=stateChanged)

    # ---------------------------------------------------------------- pictures, video, progress

    @Slot(str, result=str)
    def asset(self, path: str) -> str:
        return self.bridge.asset(path)

    @Slot(str, result=str)
    def relay(self, path: str) -> str:
        return self.bridge.relay_url(path)

    @Slot(str, float, float)
    def saveProgress(self, target_json: str, position_s: float, duration_s: float):
        target = json.loads(target_json)
        if not target.get("id") or duration_s <= 0:
            return
        self._run(lambda: self.bridge.save_progress(target, int(position_s * 1000), int(duration_s * 1000)) or {})

    @Slot(str, result=str)
    def mpvLanguages(self, lang: str) -> str:
        """'ru' → 'ru,rus,russian' for mpv's --alang (files say it in different ways)."""
        lang = (lang or "").strip().lower()
        if not lang:
            return ""
        for k, v in _LANG.items():
            names = [k, *v.split()]
            if lang in names:
                return ",".join(names)
        return lang

    @Slot(str, str, result=bool)
    def sameLanguage(self, a: str, b: str) -> bool:
        return same_language(a, b)

    # ---------------------------------------------------------------- YouTube (yt-dlp on the box, no account)

    @Slot(str, result=QObject)
    def youtubeSearch(self, query: str) -> Reply:
        from . import youtube
        from .extplayer import prefs_folder
        return self._run(lambda: youtube.search(query, prefs_folder()))

    # ---------------------------------------------------------------- this box's own settings

    @Slot(str, result=str)
    def setting(self, key: str) -> str:
        v = self.bridge.store.get("ui." + key, "")
        return v if isinstance(v, str) else json.dumps(v)

    @Slot(str, str)
    def setSetting(self, key: str, value: str):
        self.bridge.store.set(**{"ui." + key: value})

    # ---------------------------------------------------------------- updates (from the bridge, installed by apt)

    @Slot(result=QObject)
    def checkUpdate(self) -> Reply:
        """{"available": bool, "version": "0.38.1"}: the bridge's newer streaminc for this box, if any."""
        def go():
            apps = self.bridge.call("GET", "/api/apps")
            pi = apps.get("pi") or {}
            newer = bool(pi.get("versionName")) and version_tuple(pi["versionName"]) > version_tuple(VERSION)
            return {"available": newer and os.path.exists("/usr/lib/streaminc-tv/install-update"), "version": pi.get("versionName", ""),
                    "newer": newer}
        return self._run(go)

    @Slot(result=QObject)
    def installUpdate(self) -> Reply:
        """Download through the bridge (secure connection), check SHA-256, and let apt install it (streaminc restarts)."""
        def go():
            pi = (self.bridge.call("GET", "/api/apps").get("pi") or {})
            if not pi.get("url"):
                raise RuntimeError("The bridge has no update for this box.")
            folder = os.path.join(os.path.dirname(self.bridge.store.path), "update")
            os.makedirs(folder, mode=0o700, exist_ok=True)
            path = os.path.join(folder, "streaminc-tv.deb")
            h = hashlib.sha256()
            with self.bridge.http().stream("GET", self.bridge.base() + pi["url"], headers=self.bridge.headers(), timeout=600) as r:
                if r.status_code != 200:
                    raise RuntimeError(f"Download failed (HTTP {r.status_code}).")
                with open(path, "wb") as f:
                    for chunk in r.iter_bytes(1 << 20):
                        h.update(chunk)
                        f.write(chunk)
            if pi.get("sha256") and h.hexdigest() != pi["sha256"]:
                os.remove(path)
                raise RuntimeError("The download was damaged (checksum). Try again.")
            res = subprocess.run(["sudo", "-n", "/usr/lib/streaminc-tv/install-update"], capture_output=True, text=True, timeout=60)
            if res.returncode != 0:
                raise RuntimeError("Couldn't start the install: " + (res.stderr.strip() or f"code {res.returncode}"))
            return {"version": pi.get("versionName", "")}
        return self._run(go)

    # ---------------------------------------------------------------- the box: restart streaminc, restart / turn off

    canPower = Property(bool, lambda s: _on_the_box(), constant=True)

    @Slot()
    def restartApp(self):
        """streaminc quits; the service starts it again at once (on the TV box)."""
        from PySide6.QtCore import QCoreApplication
        QCoreApplication.exit(0)

    # ---------------------------------------------------------------- the system: apt update + upgrade from the menu

    OS_HELPER = "/usr/lib/streaminc-tv/os-update"

    canOsUpdate = Property(bool, lambda s: _on_the_box() and os.path.exists(Backend.OS_HELPER), constant=True)

    @Slot(result=QObject)
    def osUpdate(self) -> Reply:
        """Start streamincOS's system and security updates (runs outside streaminc; progress: osUpdateStatus)."""
        def go():
            if not (_on_the_box() and os.path.exists(self.OS_HELPER)):
                raise RuntimeError("System updates are only possible on the streaminc box.")
            res = subprocess.run(["sudo", "-n", self.OS_HELPER], capture_output=True, text=True, timeout=60)
            if res.returncode == 4:
                raise RuntimeError("An update is already running.")
            if res.returncode != 0:
                raise RuntimeError("Couldn't start the update: " + (res.stderr.strip() or f"code {res.returncode}"))
            return {"started": True}
        return self._run(go)

    @Slot(result=str)
    def osUpdateStatus(self) -> str:
        """The last system update's progress / result as JSON ({} when there was none)."""
        try:
            with open(os.environ.get("STREAMINC_OS_STATUS", "/var/lib/streaminc/os-update.json"), encoding="utf-8") as f:
                return json.dumps(json.load(f))
        except (OSError, ValueError):
            return "{}"

    @Slot(str)
    def power(self, action: str):
        """Restart ("reboot") or turn off ("poweroff") the box: allowed for the streaminc user by sudoers."""
        if action not in ("reboot", "poweroff") or not _on_the_box():
            return
        try:
            subprocess.Popen(["sudo", "-n", "/usr/bin/systemctl", action], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass

    @Slot()
    def tvStandby(self):
        """The sleep timer ended: ask the TV to go to standby over HDMI-CEC (v4l-utils' cec-ctl; best effort)."""
        if not _on_the_box():
            return
        import glob
        for dev in sorted(glob.glob("/dev/cec[0-9]*")):
            try:
                subprocess.Popen(["cec-ctl", "-d", dev, "--to", "0", "--standby"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    @Slot(result=float)
    def now(self) -> float:
        return time.time()
