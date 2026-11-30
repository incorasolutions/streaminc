"""Profiles: Who's watching, Kids profiles (family titles only, no downloads), PIN, own history, nothing deleted."""
import httpx

from app import main


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_profiles_kids_pin_and_history(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        p = (await c.get("/api/profiles")).json()
        assert [x["id"] for x in p["profiles"]] == ["main"] and not p["pinSet"] and p["current"]["id"] == "main"
        kid = (await c.post("/api/profiles", json={"name": "Ana", "kids": True, "color": 3})).json()
        assert kid["kids"] and kid["name"] == "Ana"
        # set a PIN; from now on changes need it
        assert (await c.post("/api/profiles/pin", json={"newPin": "1234"})).json() == {"pinSet": True}
        assert (await c.post("/api/profiles", json={"name": "Dad"})).status_code == 403
        assert (await c.post("/api/profiles", json={"name": "Dad", "pin": "1234"})).status_code == 200
        assert (await c.post("/api/profiles/pin", json={"newPin": "12"})).status_code == 403   # needs the old PIN
        assert (await c.post("/api/profiles/pin", json={"pin": "1234", "newPin": "12"})).status_code == 400  # too short

        K = {"X-Streaminc-Profile": kid["id"]}
        h = (await c.get("/api/health", headers=K)).json()
        assert h["profile"]["kids"] and h["features"]["requests"] is False
        # a Kids profile: no downloads, no owner pages, can't change profiles even with the PIN
        assert (await c.post("/api/movie/1/auto", headers=K)).status_code == 403
        assert (await c.get("/api/users", headers=K)).status_code == 403
        assert (await c.post("/api/profiles", headers=K, json={"name": "X", "pin": "1234"})).status_code == 403
        # leaving the Kids profile: the PIN
        assert (await c.post("/api/profiles/unlock", headers=K, json={"pin": "0000"})).status_code == 403
        assert (await c.post("/api/profiles/unlock", headers=K, json={"pin": "1234"})).json() == {"ok": True}

        # each profile has its own Watched / Continue watching; the main one keeps the old history
        await c.put("/api/watch", json={"marks": {"movie:1": {"w": True, "at": 5}}})
        await c.put("/api/watch", headers=K, json={"marks": {"movie:2": {"w": True, "at": 6}}})
        assert set((await c.get("/api/watch")).json()["marks"]) == {"movie:1"}
        assert set((await c.get("/api/watch", headers=K)).json()["marks"]) == {"movie:2"}

        # removing = hidden, its history stays; the main profile can't be removed
        assert (await c.put(f"/api/profiles/{kid['id']}", json={"hidden": True, "pin": "1234"})).status_code == 200
        assert kid["id"] not in [x["id"] for x in (await c.get("/api/profiles")).json()["profiles"]]
        assert (await c.put("/api/profiles/main", json={"hidden": True, "pin": "1234"})).status_code == 400
        assert (tmp_path / "watch").exists() and any((tmp_path / "watch").iterdir())
        # a hidden profile's header falls back to the main profile (not Kids any more)
        assert (await c.get("/api/health", headers=K)).json()["profile"]["id"] == "main"


async def test_kids_profile_sees_family_titles_only(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    kid = main._profiles_store().add("owner", "Ana", True)
    data = [{"type": "movie", "title": "Frozen", "genres": ["Animation", "Family"]},
            {"type": "movie", "title": "Saw", "genres": ["Horror"]}]

    class Req:
        headers = {"x-streaminc-profile": kid["id"]}
        class state:  # noqa: N801
            pass
    r = Req()
    assert main._is_kids(r)
    assert [x["title"] for x in main._kids_only(data)] == ["Frozen"]
