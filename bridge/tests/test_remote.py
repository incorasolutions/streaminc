"""Remote access: public name, DuckDNS, and the check that your own bridge answers on the public name."""
import asyncio
import socket

import httpx
import pytest

from app import config as cfg
from app import main
from app import remote
from app import tls


def test_settings_clean_up_the_name_and_port():
    s = cfg.Settings()
    cfg.apply(s, {"remote_host": "https://MyHome.duckdns.org:8788/x", "remote_port": ""})
    assert (s.remote_host, s.remote_port) == ("myhome.duckdns.org", "8788")
    with pytest.raises(ValueError):
        cfg.apply(s, {"remote_port": "99999"})


async def test_duckdns_update():
    seen = []

    def handler(req):
        seen.append(dict(req.url.params))
        return httpx.Response(200, text="OK" if req.url.params["token"] == "good" else "KO")
    d = remote.DuckDns()
    r = await d.update("MyHome.duckdns.org", "good", transport=httpx.MockTransport(handler))
    assert r["ok"] and r["name"] == "myhome.duckdns.org" and seen[0]["domains"] == "myhome"
    assert not (await d.update("myhome", "bad", transport=httpx.MockTransport(handler)))["ok"]
    assert await d.update("", "") == {}


async def gate_for(a, tmp_path):
    async def handle(r, w):
        w.close()
    up = await asyncio.start_server(handle, "127.0.0.1", 0)
    g = tls.Gate(a, 0, up.sockets[0].getsockname()[1], host="127.0.0.1")
    await g.start()
    return g, up


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


async def test_reach_knows_its_own_bridge(tmp_path):
    a = tls.Authority(str(tmp_path / "mine"))
    other = tls.Authority(str(tmp_path / "other"))
    g, up = await gate_for(a, tmp_path)
    try:
        ok, msg = await remote.reach("127.0.0.1", g.bound_port, a.ca_pem())
        assert ok, msg
        ok, msg = await remote.reach("127.0.0.1", g.bound_port, other.ca_pem())   # someone else's server
        assert not ok and "isn't your bridge" in msg
        ok, _ = await remote.reach("127.0.0.1", free_port(), a.ca_pem(), timeout=3)  # nothing there
        assert not ok
    finally:
        await g.stop(); up.close()


async def test_check_explains_each_step(tmp_path):
    a = tls.Authority(str(tmp_path / "mine"))
    g, up = await gate_for(a, tmp_path)
    ipify = httpx.MockTransport(lambda req: httpx.Response(200, text="127.0.0.1"))
    try:
        r = await remote.check("localhost", g.bound_port, a.ca_pem(), transport=ipify)
        assert r["ok"], r
        wrong = httpx.MockTransport(lambda req: httpx.Response(200, text="203.0.113.9"))
        r = await remote.check("localhost", g.bound_port, a.ca_pem(), transport=wrong)
        assert not r["ok"] and "points somewhere else" in r["steps"][1]["fix"]
        r = await remote.check("no-such-name.invalid", 8788, a.ca_pem(), transport=ipify)
        assert not r["ok"] and "doesn't exist" in r["steps"][0]["fix"]
    finally:
        await g.stop(); up.close()


async def test_health_tells_apps_the_public_name(monkeypatch):
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "remote_host", "myhome.duckdns.org")
    monkeypatch.setattr(main.settings, "remote_port", "443")
    assert main._remote_info() == {"remote": {"host": "myhome.duckdns.org", "port": 443}}
    monkeypatch.setattr(main.settings, "remote_host", "")
    assert main._remote_info() == {}


async def test_own_ddns_update_link():
    seen = []

    def handler(req):
        if req.url.host == "api.ipify.org":
            return httpx.Response(200, text="203.0.113.7")
        seen.append(req)
        ok = req.headers.get("authorization") == "Basic dXNlcjpwYXNz"   # user:pass
        return httpx.Response(200, text="good 203.0.113.7" if ok else "badauth")
    d = remote.CustomDdns()
    t = httpx.MockTransport(handler)
    r = await d.update("https://user:pass@dynupdate.no-ip.com/nic/update?hostname=home.example.com&myip={ip}", transport=t)
    assert r["ok"] and r["name"] == "dynupdate.no-ip.com" and "good" in r["message"]
    sent = seen[-1]
    assert sent.url.params["myip"] == "203.0.113.7" and sent.url.params["hostname"] == "home.example.com"
    assert "pass" not in str(sent.url)            # the password goes in the login header, not the address
    r = await d.update("https://user:wrong@dynupdate.no-ip.com/nic/update?hostname=home.example.com", transport=t)
    assert not r["ok"] and "badauth" in r["message"]
    assert await d.update("") == {}


def test_update_link_is_a_secret_setting():
    s = cfg.Settings()
    cfg.apply(s, {"ddns_update_url": " https://u:p@x/nic/update?hostname=h&myip={ip} "})
    assert s.ddns_update_url == "https://u:p@x/nic/update?hostname=h&myip={ip}"
    assert cfg.EDITABLE["ddns_update_url"][1] == "secret"
