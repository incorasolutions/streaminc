import json
import time

import httpx

from app import main
from app import tvheadend as T

NOW = int(time.time())
CHANNELS = [
    {"uuid": "c2", "name": "Pro TV", "number": 2, "enabled": True, "icon_public_url": "imagecache/12"},
    {"uuid": "c1", "name": "TVR 1", "number": 1, "enabled": True, "icon_public_url": "https://logos.example/tvr1.png"},
    {"uuid": "c9", "name": "Off", "number": 9, "enabled": False},
]
EVENTS = [
    {"channelUuid": "c1", "title": "Știri", "start": NOW - 600, "stop": NOW + 1200, "description": "News"},
    {"channelUuid": "c1", "title": "Film", "start": NOW + 1200, "stop": NOW + 7200},
    {"channelUuid": "c1", "title": "Later", "start": NOW + 7200, "stop": NOW + 9000},
    {"channelUuid": "c2", "title": "Las Fierbinți", "start": NOW - 100, "stop": NOW + 1700},
]


def fake_tvh(scheme="Digest", log=None):
    def handler(req: httpx.Request):
        if log is not None:
            log.append(req.url.path)
        auth = req.headers.get("authorization", "")
        if scheme == "Digest" and not auth.startswith('Digest username="tv"'):
            return httpx.Response(401, headers={"WWW-Authenticate": 'Digest realm="tvheadend", qop=auth, nonce="n1"'})
        if scheme == "Basic" and auth != "Basic " + __import__("base64").b64encode(b"tv:secret").decode():
            return httpx.Response(401, headers={"WWW-Authenticate": 'Basic realm="tvheadend"'})
        p, q = req.url.path, req.url.params
        if p == "/api/profile/list":
            return httpx.Response(200, json={"entries": [{"key": "1", "val": "pass"}, {"key": "2", "val": "matroska"},
                                                         {"key": "3", "val": "webtv-vp8"}, {"key": "4", "val": "h264-sd"}]})
        if p == "/api/serverinfo":
            return httpx.Response(200, json={"sw_version": "4.3-test"})
        if p == "/api/channel/grid":
            return httpx.Response(200, json={"entries": CHANNELS})
        if p == "/api/epg/events/grid":
            if q.get("mode") == "now":
                ev = [e for e in EVENTS if e["start"] <= NOW < e["stop"]]
            elif q.get("channel"):
                ev = [e for e in EVENTS if e["channelUuid"] == q["channel"]]
            elif q.get("filter"):
                after = json.loads(q["filter"])[0]["value"]
                ev = [e for e in EVENTS if e["start"] > after]
            else:
                ev = EVENTS
            return httpx.Response(200, json={"entries": ev})
        if p.startswith("/stream/channel/"):
            return httpx.Response(200, content=b"\x47" * 1880, headers={"content-type": "video/mp2t"})
        if p == "/imagecache/12":
            return httpx.Response(200, content=b"PNG", headers={"content-type": "image/png"})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def setup(monkeypatch, scheme="Digest", log=None):
    monkeypatch.setattr(main, "tvh", T.Tvheadend("http://tvh:9981", "tv", "secret", transport=fake_tvh(scheme, log)))
    monkeypatch.setattr(main.settings, "api_key", "")


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_channels_now_next_with_digest_login(monkeypatch):
    setup(monkeypatch)
    async with client() as c:
        r = (await c.get("/api/live/channels")).json()
    assert r["enabled"] is True
    assert [ch["name"] for ch in r["channels"]] == ["TVR 1", "Pro TV"]  # by number, disabled hidden
    tvr = r["channels"][0]
    assert tvr["now"]["title"] == "Știri" and tvr["next"]["title"] == "Film"
    assert tvr["logo"] == "https://logos.example/tvr1.png"
    assert r["channels"][1]["logo"] == "/live/logo/imagecache/12"


async def test_basic_login_also_works_and_schedule(monkeypatch):
    setup(monkeypatch, scheme="Basic")
    async with client() as c:
        ev = (await c.get("/api/live/schedule/c1")).json()["events"]
    assert [e["title"] for e in ev] == ["Știri", "Film", "Later"]


async def test_stream_and_logo_are_relayed(monkeypatch):
    setup(monkeypatch)
    async with client() as c:
        s = await c.get("/live/stream/c1")
        assert s.status_code == 200 and s.headers["content-type"] == "video/mp2t" and len(s.content) == 1880
        logo = await c.get("/live/logo/imagecache/12")
        assert logo.content == b"PNG"


async def test_wrong_password_and_not_configured(monkeypatch):
    monkeypatch.setattr(main, "tvh", T.Tvheadend("http://tvh:9981", "tv", "wrong", transport=fake_tvh("Basic")))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        r = await c.get("/api/live/channels")
        assert r.status_code == 502 and "refused" in r.json()["detail"]
        monkeypatch.setattr(main, "tvh", T.Tvheadend(""))
        assert (await c.get("/api/live/channels")).json() == {"enabled": False, "channels": []}


async def test_setup_page_test_button(monkeypatch):
    monkeypatch.setattr(main, "make_tvh", lambda s: T.Tvheadend(s.tvh_url, s.tvh_user, s.tvh_pass,
                                                               transport=fake_tvh()))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        r = (await c.post("/api/config/test/tvheadend",
                          json={"tvh_url": "http://tvh:9981", "tvh_user": "tv", "tvh_pass": "secret"})).json()
    assert r["ok"] and "2 channels" in r["message"]


async def test_health_reports_optional_features(monkeypatch):
    class Off:
        enabled = False

        async def system_status(self):
            raise main.ArrError("off")

        async def version(self):
            raise main.QbitError("off")
    monkeypatch.setattr(main, "radarr", Off())
    monkeypatch.setattr(main, "sonarr", Off())
    monkeypatch.setattr(main, "qbit", Off())
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main, "tvh", T.Tvheadend(""))
    async with client() as c:
        assert (await c.get("/api/health")).json()["features"]["liveTv"] is False
        monkeypatch.setattr(main, "tvh", T.Tvheadend("http://tvh:9981"))
        assert (await c.get("/api/health")).json()["features"]["liveTv"] is True


async def test_fallback_profile_for_channels_the_tv_cannot_decode(monkeypatch):
    setup(monkeypatch)
    async with client() as c:
        assert (await c.get("/api/live/channels")).json()["fallbackProfile"] == "h264-sd"  # H.264 preferred
    t = T.Tvheadend("http://tvh:9981", "tv", "secret", transport=fake_tvh(), fallback="off")
    assert await t.fallback_profile() is None
    t = T.Tvheadend("http://tvh:9981", "tv", "secret", transport=fake_tvh(), fallback="webtv-vp8")
    assert await t.fallback_profile() == "webtv-vp8"
    t = T.Tvheadend("http://tvh:9981", "tv", "secret", transport=fake_tvh(), fallback="missing")
    assert await t.fallback_profile() is None


async def test_stream_with_fallback_profile(monkeypatch):
    log = []
    setup(monkeypatch, log=log)
    async with client() as c:
        assert (await c.get("/live/stream/c1", params={"profile": "h264-sd"})).status_code == 200


async def test_kinds_groups_and_record(monkeypatch):
    calls = []

    def handler(req: httpx.Request):
        calls.append((req.url.path, dict(req.url.params)))
        if req.url.path == "/api/channeltag/list":
            return httpx.Response(200, json={"entries": [{"key": "t1", "val": "Sport"}]})
        return httpx.Response(200, json={"uuid": "d1"})
    t = T.Tvheadend("http://tvh", transport=httpx.MockTransport(handler))
    e = T.Tvheadend._event({"title": "Cup final", "start": 1, "stop": 2, "eventId": 77, "genre": [0x40],
                            "dvrUuid": "d0", "dvrState": "recording"})
    assert e["kind"] == "sport" and e["id"] == 77 and e["dvr"] == {"id": "d0", "state": "recording"}
    assert "kind" not in T.Tvheadend._event({"title": "x", "genre": []})
    assert await t.tags() == {"t1": "Sport"}
    assert (await t.record(77))["uuid"] == "d1" and calls[-1][0] == "/api/dvr/entry/create_by_event"
    await t.record(77, every=True)
    assert calls[-1][0] == "/api/dvr/autorec/create_by_series" and calls[-1][1]["event_id"] == "77"
    await t.cancel("d0")
    assert calls[-1] == ("/api/dvr/entry/cancel", {"uuid": "d0"})
