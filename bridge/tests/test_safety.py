import httpx

from app import main


class Arr:
    enabled = True

    def __init__(self, hard, remove):
        self.r = {"/config/mediamanagement": {"copyUsingHardlinks": hard},
                  "/downloadclient": [{"name": "qBittorrent", "enable": True, "protocol": "torrent",
                                       "removeCompletedDownloads": remove},
                                      {"name": "SAB", "enable": True, "protocol": "usenet",
                                       "removeCompletedDownloads": True}]}

    async def get(self, path, **kw):
        return self.r[path]


class Q:
    enabled = True

    def __init__(self, prefs):
        self.prefs = prefs

    async def _json(self, path, **kw):
        return self.prefs


async def run(monkeypatch, radarr, sonarr, q):
    monkeypatch.setattr(main, "radarr", radarr)
    monkeypatch.setattr(main, "sonarr", sonarr)
    monkeypatch.setattr(main, "qbit", q)
    monkeypatch.setattr(main.settings, "api_key", "")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        return (await c.get("/api/config/safety")).json()


async def test_flags_dangerous_settings(monkeypatch):
    r = await run(monkeypatch, Arr(False, True), Arr(True, False),
                  Q({"max_ratio_enabled": True, "max_ratio_act": 1}))
    bad = {(c["app"], c["setting"].split(" → ")[0]) for c in r["checks"] if not c["ok"]}
    assert ("Radarr", "Media Management") in bad and ("Radarr", "Download Clients") in bad
    assert ("qBittorrent", "Options") in bad
    assert not any(c["app"] == "Sonarr" and not c["ok"] for c in r["checks"])
    assert sum(1 for c in r["checks"] if "SAB" in c["setting"]) == 0  # usenet ignored


async def test_all_safe(monkeypatch):
    r = await run(monkeypatch, Arr(True, False), Arr(True, False),
                  Q({"max_ratio_enabled": True, "max_ratio_act": 0}))
    assert all(c["ok"] for c in r["checks"] if not c.get("warnOnly")) and not r["errors"]
