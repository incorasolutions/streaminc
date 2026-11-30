"""Users & invites: invite codes, each user's own key and access, Kids accounts, revoke/restore (never delete)."""
import json

import httpx

from app import libraries as libs
from app import main
from app import users as users_mod


class Radarr:
    enabled = True
    base_url = "http://radarr-users-test"

    async def get(self, path, **kw):
        if path == "/movie":
            return [{"id": 1, "tmdbId": 10, "title": "Grown-up Film", "path": "/movies/Grown-up Film", "genres": ["Drama"]},
                    {"id": 2, "tmdbId": 20, "title": "Cartoon", "path": "/kmovies/Cartoon", "genres": ["Animation"]}]
        if path == "/rootfolder":
            return [{"path": "/movies"}, {"path": "/kmovies"}]
        raise KeyError(path)

    async def system_status(self):
        return {"version": "5"}


class Off:
    enabled = False

    async def system_status(self):
        raise RuntimeError("not set up")


def setup(monkeypatch, tmp_path, key="owner-key"):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", key)
    monkeypatch.setattr(main, "users_store", users_mod.Users(str(tmp_path / "users.json")))
    monkeypatch.setattr(main, "radarr", Radarr())
    monkeypatch.setattr(main, "sonarr", Off())
    monkeypatch.setattr(main, "_join_fails", {})
    libs._cache.clear()


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://bridge:8787")


OWNER = {"X-Api-Key": "owner-key"}


async def test_without_users_nothing_changes(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    async with client() as c:
        assert (await c.get("/api/library")).status_code == 401
        lib = (await c.get("/api/library", headers=OWNER)).json()
        assert len(lib["movies"]) == 2
        assert (await c.get("/api/config", headers=OWNER)).status_code == 200


async def test_invite_join_and_access(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    async with client() as c:
        inv = (await c.post("/api/invites", headers=OWNER, json={"name": "Ana", "kind": "kids", "liveTv": False})).json()
        assert inv["link"] == f"http://bridge:8787/join/{inv['code']}" and inv["canRequest"] is False
        assert (await c.get(f"/api/join/{inv['code'].lower().replace('-', '')}")).json()["kind"] == "kids"  # typed loosely
        assert "Join on this phone" in (await c.get(f"/join/{inv['code']}")).text
        j = (await c.post("/api/join", json={"code": inv["code"], "device": "Living room TV"})).json()
        kid = {"X-Api-Key": j["key"]}
        assert j["user"]["name"] == "Ana" and j["user"]["kind"] == "kids"
        # the code was for one device
        assert (await c.post("/api/join", json={"code": inv["code"]})).status_code == 404
        # the key is never stored in plain text
        assert j["key"] not in (tmp_path / "users.json").read_text()

        h = (await c.get("/api/health", headers=kid)).json()
        assert h["user"]["owner"] is False and h["features"]["requests"] is False and h["features"]["liveTv"] is False
        lib = (await c.get("/api/library", headers=kid)).json()
        assert [m["title"] for m in lib["movies"]] == ["Cartoon"]  # kids libraries only
        assert [r["path"] for r in lib["movieRoots"]] == ["/kmovies"]
        assert (await c.post("/api/movie/10/auto", headers=kid)).status_code == 403  # can't download
        r = await c.post("/api/requests", headers=kid, json={"kind": "movie", "id": 10})
        assert r.status_code == 403 and "can watch but not download" in r.json()["detail"]
        assert (await c.get("/api/live/channels", headers=kid)).status_code == 403
        for path in ("/api/config", "/api/users", "/api/config/safety"):
            assert (await c.get(path, headers=kid)).status_code == 403  # owner only
        assert (await c.post("/api/invites", headers=kid, json={})).status_code == 403

        # owner sees the user, changes access, revokes and restores (never deletes)
        users = (await c.get("/api/users", headers=OWNER)).json()
        uid = users["users"][0]["id"]
        assert users["users"][0]["device"] == "Living room TV" and "keyHash" not in users["users"][0]
        await c.put(f"/api/users/{uid}", headers=OWNER, json={"kind": "standard", "canRequest": True})
        assert len((await c.get("/api/library", headers=kid)).json()["movies"]) == 2
        await c.put(f"/api/users/{uid}", headers=OWNER, json={"revoked": True})
        assert (await c.get("/api/library", headers=kid)).status_code == 401
        await c.put(f"/api/users/{uid}", headers=OWNER, json={"revoked": False})
        assert (await c.get("/api/library", headers=kid)).status_code == 200
        assert len(json.loads((tmp_path / "users.json").read_text())["users"]) == 1


async def test_expiry_cancel_and_guessing(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    async with client() as c:
        inv = (await c.post("/api/invites", headers=OWNER, json={"uses": 3, "accessDays": 1})).json()
        j = (await c.post("/api/join", json={"code": inv["code"]})).json()
        uid = (await c.get("/api/users", headers=OWNER)).json()["users"][0]["id"]
        await c.put(f"/api/users/{uid}", headers=OWNER, json={"expires": 1})  # access ended
        assert (await c.get("/api/library", headers={"X-Api-Key": j["key"]})).status_code == 401
        await c.post(f"/api/invites/{inv['code']}/cancel", headers=OWNER)
        assert (await c.post("/api/join", json={"code": inv["code"]})).status_code == 404
        for _ in range(9):  # 10 wrong codes (with the cancelled one), then locked
            await c.post("/api/join", json={"code": "AAAA-AAAA"})
        assert (await c.post("/api/join", json={"code": "AAAA-AAAA"})).status_code == 429


def test_kids_filter_keeps_family_titles():
    data = {"hero": [{"type": "movie", "title": "A", "genres": ["Animation"]}, {"type": "movie", "title": "B", "genres": ["Horror"]}],
            "rows": [{"title": "Row", "items": [{"type": "series", "title": "C", "genres": ["Kids"]}]}], "date": "x"}
    out = main._kids_only(data)
    assert [x["title"] for x in out["hero"]] == ["A"] and out["rows"][0]["items"][0]["title"] == "C" and out["date"] == "x"
