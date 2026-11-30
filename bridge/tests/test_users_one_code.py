"""One person = one user with one invite code for all their devices; merging the same person made twice."""
import httpx
import pytest

from app import main
from app import users as users_mod

from .test_users import setup

O = {"X-Api-Key": "owner-key"}


@pytest.fixture()
def client(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    import app.tls as tls
    monkeypatch.setattr(main, "_authority", tls.Authority(str(tmp_path / "tls")), raising=False)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_one_code_many_devices_same_user(client):
    async with client as c:
        r = await c.post("/api/users", json={"name": "Ana", "kind": "standard"}, headers=O)
        assert r.status_code == 200, r.text
        code, uid = r.json()["code"], r.json()["user"]["id"]
        assert (await c.post("/api/users", json={"name": "ana"}, headers=O)).status_code == 400   # same person twice
        assert (await c.get(f"/api/join/{code}")).json()["name"] == "Ana"
        keys = []
        for dev in ("Ana's phone", "Ana's TV", "Ana's PC"):
            j = await c.post("/api/join", json={"code": code, "device": dev})
            assert j.status_code == 200, j.text
            keys.append(j.json()["key"])
        assert len(set(keys)) == 3                                           # each device its own key…
        hs = [{"X-Api-Key": k} for k in keys]
        await c.put("/api/watch", json={"marks": {"movie:603": {"w": True, "at": 5}}}, headers=hs[0])
        for h in hs[1:]:                                                     # …but one user: shared history
            assert (await c.get("/api/watch", headers=h)).json()["marks"]["movie:603"]["w"]
        p = await c.post("/api/profiles", json={"name": "Kid", "kids": True}, headers=hs[1])
        assert p.status_code == 200, p.text
        names = [x["name"] for x in (await c.get("/api/profiles", headers=hs[2])).json()["profiles"]]
        assert "Kid" in names                                                # and shared profiles
        users = (await c.get("/api/users", headers=O)).json()["users"]
        ana = next(u for u in users if u["id"] == uid)
        assert len(users) == 1 and len(ana["devices"]) == 3 and ana["code"] == code
        assert "keys" not in ana and "keyHash" not in ana
        # A new code: the old one stops, the devices already in keep working
        new = (await c.post(f"/api/users/{uid}/code", headers=O)).json()["code"]
        assert new != code
        assert (await c.post("/api/join", json={"code": code, "device": "x"})).status_code == 404
        assert (await c.get("/api/watch", headers=hs[0])).status_code == 200
        assert (await c.post("/api/join", json={"code": new, "device": "Ana's tablet"})).status_code == 200
        # Revoked: every device stops, and the code too
        await c.put(f"/api/users/{uid}", json={"revoked": True}, headers=O)
        for h in hs:
            assert (await c.get("/api/watch", headers=h)).status_code == 401
        assert (await c.post("/api/join", json={"code": new, "device": "y"})).status_code == 404


async def test_merge_the_same_person_made_twice(client):
    async with client as c:
        # the old way: two one-off invites for the same person → two users
        keys = []
        for i in range(2):
            inv = (await c.post("/api/invites", json={"name": "AlexLaptop"}, headers=O)).json()
            keys.append((await c.post("/api/join", json={"code": inv["code"], "device": f"PC {i}"})).json()["key"])
        h1, h2 = {"X-Api-Key": keys[0]}, {"X-Api-Key": keys[1]}
        await c.put("/api/watch", json={"marks": {"movie:1": {"w": True, "at": 10}}}, headers=h1)
        await c.put("/api/watch", json={"marks": {"movie:2": {"w": True, "at": 20}},
                                         "progress": {"movie:3": {"at": 30, "p": {"target": {"kind": "movie", "id": 3, "title": "X"},
                                                                                     "positionMs": 5000, "durationMs": 90000, "updatedAt": 30}}}}, headers=h2)
        kid = (await c.post("/api/profiles", json={"name": "Mia", "kids": True}, headers=h2)).json()
        await c.put("/api/watch", json={"marks": {"movie:9": {"w": True, "at": 40}}}, headers={**h2, "X-Streaminc-Profile": kid["id"]})
        users = (await c.get("/api/users", headers=O)).json()["users"]
        a, b = users[0]["id"], users[1]["id"]
        r = await c.post(f"/api/users/{b}/merge", json={"into": a}, headers=O)
        assert r.status_code == 200, r.text
        lst = (await c.get("/api/users", headers=O)).json()
        assert [u["id"] for u in lst["users"]] == [a] and lst["merged"][0]["mergedInto"] == a
        assert len(lst["users"][0]["devices"]) == 2
        # both devices are now the same user, with everything
        for h in (h1, h2):
            w = (await c.get("/api/watch", headers=h)).json()
            assert w["marks"]["movie:1"]["w"] and w["marks"]["movie:2"]["w"] and w["progress"]["movie:3"]["p"]["positionMs"] == 5000
        profs = (await c.get("/api/profiles", headers=h1)).json()["profiles"]
        mia = next(p for p in profs if p["name"] == "Mia")
        assert mia["kids"]
        w = (await c.get("/api/watch", headers={**h1, "X-Streaminc-Profile": mia["id"]})).json()
        assert w["marks"]["movie:9"]["w"]
        # nothing deleted: the merged user's own files are still there
        import os
        folder = os.path.dirname(main.cfg.CONFIG_FILE)
        assert os.path.exists(os.path.join(folder, "watch", f"{b}.json"))
        assert (await c.post(f"/api/users/{b}/merge", json={"into": a}, headers=O)).status_code == 404   # once
        assert (await c.post(f"/api/users/{a}/merge", json={"into": a}, headers=O)).status_code in (400, 404)


def test_old_users_get_a_code_and_more_devices(tmp_path):
    u = users_mod.Users(str(tmp_path / "users.json"))
    inv = u.create_invite("Bob")
    user, key1 = u.redeem(inv["code"], device="Bob's TV")
    assert u.redeem(inv["code"]) is None                       # one-off invite used up
    code = u.new_code(user["id"])                              # Bob gets his own code now
    user2, key2 = u.redeem(code, device="Bob's phone")
    assert user2["id"] == user["id"] and key1 != key2
    assert u.by_key(key1)["id"] == u.by_key(key2)["id"] == user["id"]
    assert [d["device"] for d in u.list()[0]["devices"]] == ["Bob's TV", "Bob's phone"]
    u2 = users_mod.Users(str(tmp_path / "users.json"))          # saved
    assert u2.by_key(key2)["id"] == user["id"]
