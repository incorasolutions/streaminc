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


async def test_rates_moments_layout_and_household(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "owner")
    monkeypatch.setattr(main, "users_store", users_mod.Users(str(tmp_path / "users.json")))
    o = {"X-Api-Key": "owner"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        sam = (await c.post("/api/profiles", headers=o, json={"name": "Sam", "color": 1})).json()
        kid = (await c.post("/api/profiles", headers=o, json={"name": "Kids", "kids": True})).json()
        sid = next(p["id"] for p in (sam.get("profiles") or [sam]) if p.get("name") == "Sam")
        kidid = next(p["id"] for p in (kid.get("profiles") or [kid]) if p.get("name") == "Kids")
        s = {**o, "X-Streaminc-Profile": sid}
        d = (await c.put("/api/watch", headers=s, json={
            "rates": {"movie:603": {"r": 2, "at": 10}, "movie:1": {"r": 7, "at": 10}},
            "moments": {"movie:603": {"t": [65, 900.4, -3], "at": 10}},
            "layout": {"hidden": ["trending"], "order": ["continue", "new_eps"], "at": 10},
            "marks": {"movie:603": {"w": True, "at": 10}}})).json()
        assert d["rates"]["movie:603"]["r"] == 2 and d["rates"]["movie:1"]["r"] is None
        assert d["moments"]["movie:603"]["t"] == [65, 900]
        assert d["layout"]["hidden"] == ["trending"]
        # an older layout can't undo a newer one
        d = (await c.put("/api/watch", headers=s, json={"layout": {"hidden": [], "at": 5}})).json()
        assert d["layout"]["hidden"] == ["trending"]
        # the main profile sees that Sam loved it; Sam doesn't see themself
        h = (await c.get("/api/watch/household", headers=o, params={"key": "movie:603"})).json()["people"]
        assert [(x["name"], x["watched"], x["rate"]) for x in h] == [("Sam", True, 2)]
        assert (await c.get("/api/watch/household", headers=s, params={"key": "movie:603"})).json()["people"] == []
        # Kids see nobody's viewing
        k = {**o, "X-Streaminc-Profile": kidid}
        assert (await c.get("/api/watch/household", headers=k, params={"key": "movie:603"})).json()["people"] == []
