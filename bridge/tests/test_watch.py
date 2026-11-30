"""Watched ✓ / Continue watching sync between devices (newest change wins, per account)."""
import httpx

from app import main
from app import users as users_mod


async def test_newest_change_wins_per_account(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "owner")
    monkeypatch.setattr(main, "users_store", users_mod.Users(str(tmp_path / "users.json")))
    monkeypatch.setattr(main, "_join_fails", {})
    o = {"X-Api-Key": "owner"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        # the TV marks a movie watched and saves an episode's position
        tv = {"marks": {"movie:603": {"w": True, "at": 100}},
              "progress": {"episode:7": {"p": {"target": {"kind": "episode", "id": 7, "title": "S01E01"},
                                               "positionMs": 600000, "durationMs": 2400000, "updatedAt": 100}, "at": 100}}}
        await c.put("/api/watch", headers=o, json=tv)
        # the phone (older info) can't undo it; a newer change can
        await c.put("/api/watch", headers=o, json={"marks": {"movie:603": {"w": False, "at": 50}}})
        d = (await c.get("/api/watch", headers=o)).json()
        assert d["marks"]["movie:603"]["w"] is True and d["progress"]["episode:7"]["p"]["positionMs"] == 600000
        d = (await c.put("/api/watch", headers=o, json={"marks": {"movie:603": {"w": False, "at": 200}},
                                                         "progress": {"episode:7": {"p": None, "at": 300}}})).json()
        assert d["marks"]["movie:603"]["w"] is False and d["progress"]["episode:7"]["p"] is None
        # an invited user has their own list
        inv = (await c.post("/api/invites", headers=o, json={})).json()
        k = {"X-Api-Key": (await c.post("/api/join", json={"code": inv["code"]})).json()["key"]}
        assert (await c.get("/api/watch", headers=k)).json() == {"marks": {}, "progress": {}}
