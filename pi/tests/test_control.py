"""The box follows the bridge's Control and tells the bridge's activity log what it did."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from streaminc_tv import backend as backend_mod, cache as cache_mod
from streaminc_tv.store import Store


class FakeBridge:
    route = "away"
    address = "https://bridge.example:8788"

    def __init__(self, store, control):
        self.store, self.control, self.posted = store, control, []

    def call(self, method, path, json=None, timeout=None, **_):
        if path == "/api/box/control":
            return self.control
        if path == "/api/log":
            self.posted.append(json)
            return {"ok": True}
        raise AssertionError(path)


def test_control_applied_and_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(cache_mod, "IMG_LIMIT", cache_mod.IMG_LIMIT)
    monkeypatch.setattr(cache_mod, "META_MAX_AGE", cache_mod.META_MAX_AGE)
    store = Store(str(tmp_path / "settings.json"))
    b = FakeBridge(store, {"osUpdates": "install", "osUpdateTime": "02:15", "retrySeconds": 40, "cacheGb": 7, "detailsDays": 5})
    be = backend_mod.Backend(b, "Living room box")
    assert be.retrySeconds == 15
    (tmp_path / "os-update-last.json").write_text(json.dumps({"state": "done", "message": "3 updates installed.", "at": 100, "how": "scheduled"}))
    be._watching = True                       # no 30-minute loop in a test
    be._fails, be._fail_since, be._last_error = 3, 1.0, "ConnectError"
    be._after_connect(3, 1.0, "ConnectError")
    assert (tmp_path / "os-updates.conf").read_text() == "mode=install\ntime=02:15\nprotect=keep\nprotect_restart=next\nscreen=keep\n"
    assert be.retrySeconds == 40 and cache_mod.IMG_LIMIT == 7 * 1024 ** 3 and cache_mod.META_MAX_AGE == 5 * 86400
    kinds = [p["kind"] for p in b.posted]
    assert kinds == ["connection", "updates"]
    assert "Box started" in b.posted[0]["text"] and "after 3 failed tries" in b.posted[0]["text"]
    assert "3 updates installed" in b.posted[1]["text"]
    be._os_update_report()                     # reported once
    assert len(b.posted) == 2
    # a bad value from the bridge never reaches the system file
    b.control = {"osUpdates": "restart; reboot", "osUpdateTime": "4am"}
    be._after_connect(0, 0, "")
    assert (tmp_path / "os-updates.conf").read_text() == "mode=install\ntime=02:15\nprotect=keep\nprotect_restart=next\nscreen=keep\n"
    assert be.retrySeconds == 15 and json.loads(json.dumps(store.get("control"))) == b.control


def test_protection_state_reported_once(tmp_path):
    store = Store(str(tmp_path / "settings.json"))
    b = FakeBridge(store, {"osUpdates": "restart", "osUpdateTime": "04:00", "protect": "off", "protectRestart": "now"})
    be = backend_mod.Backend(b, "Box")
    be._watching = True
    (tmp_path / "os-protect.json").write_text(json.dumps({"now": "on", "next": "off", "wanted": "off",
                                                          "message": "turned off by the bridge's Control", "at": 5}))
    be._after_connect(0, 0, "")
    assert "protect=off\nprotect_restart=now\n" in (tmp_path / "os-updates.conf").read_text()
    prot = [p for p in b.posted if p["kind"] == "protection"]
    assert len(prot) == 1 and prot[0]["text"].startswith("Protected system: on now, off from the next restart")
    be._protect_report()
    assert len([p for p in b.posted if p["kind"] == "protection"]) == 1
    (tmp_path / "os-protect.json").write_text(json.dumps({"now": "on", "next": "on", "wanted": "off",
                                                          "message": "streaminc's settings are not on their own data partition", "at": 9}))
    be._protect_report()
    assert b.posted[-1]["level"] == "warning"
    (tmp_path / "os-screen.json").write_text(json.dumps({"now": "1080p", "next": "2160p", "wanted": "2160p",
                                                         "message": "set to 2160p by the bridge's Control", "at": 9}))
    be._protect_report()
    assert b.posted[-1]["kind"] == "screen" and b.posted[-1]["text"].startswith("TV picture: 1080p now, 2160p from the next restart")
