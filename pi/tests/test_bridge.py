"""The Pi app's bridge client against the real bridge (in-process): pairing, secure port, invite from outside,
profiles, Watched / Continue watching, and the local relay with Range."""
import asyncio
import os
import sys
import threading
import time

import httpx
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "bridge"))
sys.path.insert(0, os.path.join(ROOT, "pi"))

from streaminc_tv.bridge import Bridge, parse_secure_address  # noqa: E402
from streaminc_tv.relay import Relay  # noqa: E402
from streaminc_tv.store import Store  # noqa: E402


@pytest.fixture()
def live_bridge(tmp_path, monkeypatch):
    """The real bridge app + its TLS gate on free ports, in a background thread."""
    import uvicorn
    from app import main, tls
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "bridge" / "settings.json"))
    os.makedirs(tmp_path / "bridge", exist_ok=True)
    monkeypatch.setattr(main.settings, "api_key", "owner-key")
    monkeypatch.setattr(main, "users_store", main.users_mod.Users(str(tmp_path / "bridge" / "users.json")))
    monkeypatch.setattr(main, "_join_fails", {})
    loop = asyncio.new_event_loop()
    state = {}

    async def run():
        server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=0, log_level="warning", lifespan="off"))
        task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.05)
        up = server.servers[0].sockets[0].getsockname()[1]
        gate = tls.Gate(main.authority(), 0, up, host="127.0.0.1")
        await gate.start()
        monkeypatch.setattr(main, "_gate", gate)
        monkeypatch.setattr(main.settings, "secure_port", gate.bound_port)      # what devices are told (Control → Ports)
        monkeypatch.setattr(main.settings, "secure_listen", gate.bound_port)
        state.update(http=up, tls=gate.bound_port, server=server, task=task, gate=gate)
        while not state.get("stop"):
            await asyncio.sleep(0.05)
        await gate.stop()
        server.should_exit = True
        await task

    t = threading.Thread(target=lambda: loop.run_until_complete(run()), daemon=True)
    t.start()
    while "tls" not in state:
        time.sleep(0.05)
    yield main, state
    state["stop"] = True
    t.join(10)


def test_addresses():
    assert parse_secure_address("https://myhome.example.com:8788") == ("myhome.example.com", 8788)
    assert parse_secure_address("myhome.example.com:8788") == ("myhome.example.com", 8788)
    assert parse_secure_address("http://192.168.7.101:8787") is None


def test_pairs_at_home_and_uses_the_secure_port(tmp_path, live_bridge):
    main, st = live_bridge
    b = Bridge(Store(str(tmp_path / "box" / "settings.json")) if os.makedirs(tmp_path / "box") is None else None)
    b.store.set(bridgeUrl=f"http://127.0.0.1:{st['http']}", apiKey="owner-key")
    h = b.connect("Living room Pi")
    assert b.paired and b.route == "home" and b.base().startswith("https://") and "features" in h
    assert any(d["name"] == "Living room Pi" for d in main.authority().devices())
    # profiles + Watched / Continue watching through the secure port
    kid = b.call("POST", "/api/profiles", json={"name": "Ana", "kids": True})
    b.switch_profile(kid)
    assert b.call("GET", "/api/health")["profile"]["kids"]
    target = {"kind": "movie", "id": 603, "title": "The Matrix"}
    b.save_progress(target, 60_000, 8_000_000)
    assert b.watch()["progress"]["movie:603"]["p"]["positionMs"] == 60_000
    b.save_progress(target, 7_990_000, 8_000_000)                        # the end: watched
    w = b.watch()
    assert w["marks"]["movie:603"]["w"] and w["progress"]["movie:603"]["p"] is None
    b.switch_profile({"id": "main"})
    assert "movie:603" not in b.watch().get("marks", {})                 # the other profile's history is separate


def test_join_from_outside_and_relay(tmp_path, live_bridge, monkeypatch):
    main, st = live_bridge
    inv = main.users_store.create_invite("Pi", "standard", True, False, False, 7, 1, 0)
    os.makedirs(tmp_path / "box2")
    b = Bridge(Store(str(tmp_path / "box2" / "settings.json")))
    b.join(f"https://127.0.0.1:{st['tls']}", inv["code"], "Bedroom Pi")
    assert b.paired and b.key
    b.connect("Bedroom Pi")
    assert b.route in ("home", "away") and b.base().startswith("https://")
    # the relay: a bridge file with Range, through this box's certificate
    f = tmp_path / "movie.mkv"
    f.write_bytes(bytes(range(256)) * 4000)

    class Radarr:
        enabled = True
        async def get(self, path, **kw):
            return [{"id": 1, "tmdbId": 603, "hasFile": True, "movieFile": {"path": str(f), "size": f.stat().st_size}}]
        async def queue_details(self, **kw):
            return []
    monkeypatch.setattr(main, "radarr", Radarr())
    monkeypatch.setattr(main.settings, "path_mappings", [])
    relay = Relay(b)
    try:
        r = httpx.get(relay.url("/stream/movie/603"), headers={"Range": "bytes=256-511"})
        assert r.status_code == 206 and r.content == bytes(range(256))
        assert httpx.get(relay.url("/stream/movie/603").replace(relay.token, "nope")).status_code == 404
    finally:
        relay.stop()
