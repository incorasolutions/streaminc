"""Delete from your server (v2.0): owner only, confirmed, and only while Radarr/Sonarr's recycle bin is on."""
import httpx

from app import main
from app import users as users_mod


class Arr:
    enabled = True

    def __init__(self, recycle):
        self.recycle, self.deleted = recycle, []

    async def get(self, path, **kw):
        if path == "/config/mediamanagement":
            return {"recycleBin": self.recycle}
        if path == "/movie":
            return [{"id": 5, "tmdbId": 603, "title": "The Matrix"}] if kw.get("tmdbId") == 603 else []
        return []

    async def delete(self, path, **kw):
        self.deleted.append((path, kw))


async def test_delete_rules(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "owner")
    monkeypatch.setattr(main, "users_store", users_mod.Users(str(tmp_path / "users.json")))
    monkeypatch.setattr(main.actlog, "log", lambda *a, **k: None)
    o = {"X-Api-Key": "owner"}
    off = Arr("")
    monkeypatch.setattr(main, "radarr", off)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        assert (await c.post("/api/movie/603/delete", headers=o, json={})).status_code == 400          # no confirm
        r = await c.post("/api/movie/603/delete", headers=o, json={"confirm": True})
        assert r.status_code == 409 and "Recycle bin" in r.json()["detail"] and off.deleted == []     # bin off
        on = Arr("/data/recycle")
        monkeypatch.setattr(main, "radarr", on)
        assert (await c.post("/api/movie/1/delete", headers=o, json={"confirm": True})).status_code == 404
        r = (await c.post("/api/movie/603/delete", headers=o, json={"confirm": True})).json()
        assert r["title"] == "The Matrix" and on.deleted == [("/movie/5", {"deleteFiles": "true", "addImportExclusion": "false"})]
        # an invited user can't
        inv = (await c.post("/api/invites", headers=o, json={})).json()
        k = {"X-Api-Key": (await c.post("/api/join", json={"code": inv["code"]})).json()["key"]}
        assert (await c.post("/api/movie/603/delete", headers=k, json={"confirm": True})).status_code in (401, 403)
