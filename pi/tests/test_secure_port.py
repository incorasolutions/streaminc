"""The bridge's secure port changed (its Control): a paired box moves to it by itself, without pairing again."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from streaminc_tv.bridge import Bridge, BridgeError
from streaminc_tv.store import Store


def test_box_follows_a_new_secure_port(tmp_path, monkeypatch):
    store = Store(str(tmp_path / "settings.json"))
    store.set(bridgeUrl="http://192.168.1.10:8787", apiKey="k", deviceCert="x", deviceKey="y", bridgeCa="z",
              securePort=8788, lastRoute="home")
    b = Bridge(store)
    tried = []

    def call(self, method, path, json=None, params=None, timeout=None):
        route = self.route
        port = self.store.get("activePort") if route != "plain" else 8787
        tried.append((route, port))
        if route == "plain" or port == 9443:
            return {"ok": True, "secure": {"port": 9443, "running": True}}
        raise BridgeError("no answer")
    monkeypatch.setattr(Bridge, "call", call)
    h = b.connect("Box")
    assert h["ok"] and b.route == "home" and store.get("securePort") == 9443 and store.get("activePort") == 9443
    assert tried == [("home", 8788), ("plain", 8787), ("home", 9443)]
    assert store.get("deviceCert") == "x"                       # still paired
