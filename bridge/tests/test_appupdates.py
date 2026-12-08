"""App updates offered by the bridge: only listed files, with their version and SHA-256."""
import hashlib
import json

import httpx

from app import appupdates, main


async def test_apps_listed_and_downloadable(monkeypatch, tmp_path):
    (tmp_path / "Streaminc.apk").write_bytes(b"tv-apk")
    (tmp_path / "Streaminc-phone.apk").write_bytes(b"phone-apk")
    (tmp_path / "secret.txt").write_text("no")
    (tmp_path / "versions.json").write_text(json.dumps({
        "tv": {"versionCode": 64, "versionName": "0.27.0", "file": "Streaminc.apk"},
        "phone": {"versionCode": 4, "versionName": "0.27.0", "file": "Streaminc-phone.apk"},
        "windows": {"versionName": "0.27.0", "file": "Streaminc-windows.zip"}}))   # zip not there: not offered
    monkeypatch.setenv("APPS_DIR", str(tmp_path))
    monkeypatch.setattr(main.settings, "api_key", "k")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        assert (await c.get("/api/apps")).status_code == 401
        apps = (await c.get("/api/apps", headers={"X-Api-Key": "k"})).json()
        assert set(apps) == {"tv", "phone"}
        assert apps["tv"]["versionCode"] == 64 and apps["tv"]["sha256"] == hashlib.sha256(b"tv-apk").hexdigest()
        r = await c.get(apps["phone"]["url"], headers={"X-Api-Key": "k"})
        assert r.content == b"phone-apk"
        assert (await c.get("/apps/secret.txt", headers={"X-Api-Key": "k"})).status_code == 404
        assert (await c.get("/apps/..%2Fversions.json", headers={"X-Api-Key": "k"})).status_code == 404


async def test_windows_installer_offered(monkeypatch, tmp_path):
    (tmp_path / "Streaminc-Setup.exe").write_bytes(b"MZ-setup")
    (tmp_path / "Streaminc-windows.zip").write_bytes(b"PK-zip")
    (tmp_path / "versions.json").write_text(json.dumps({
        "windows": {"versionName": "0.29.0", "file": "Streaminc-windows.zip"},
        "windowsSetup": {"versionName": "0.29.0", "file": "Streaminc-Setup.exe"}}))
    monkeypatch.setenv("APPS_DIR", str(tmp_path))
    monkeypatch.setattr(main.settings, "api_key", "")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        apps = (await c.get("/api/apps")).json()
        assert apps["windowsSetup"]["url"] == "/apps/Streaminc-Setup.exe" and apps["windows"]["url"] == "/apps/Streaminc-windows.zip"
        assert (await c.get("/apps/Streaminc-Setup.exe")).content == b"MZ-setup"


async def test_tv_box_package_offered(monkeypatch, tmp_path):
    """streamincOS / Raspberry Pi: the streaminc-tv .deb, for the box's own updater."""
    (tmp_path / "Streaminc-pi.deb").write_bytes(b"!<arch>\ndeb")
    (tmp_path / "versions.json").write_text(json.dumps({"pi": {"versionName": "0.38.0", "file": "Streaminc-pi.deb"}}))
    monkeypatch.setenv("APPS_DIR", str(tmp_path))
    monkeypatch.setattr(main.settings, "api_key", "k")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        apps = (await c.get("/api/apps", headers={"X-Api-Key": "k"})).json()
        assert apps["pi"]["versionName"] == "0.38.0" and apps["pi"]["url"] == "/apps/Streaminc-pi.deb"
        assert apps["pi"]["sha256"] == hashlib.sha256(b"!<arch>\ndeb").hexdigest()
        assert (await c.get(apps["pi"]["url"], headers={"X-Api-Key": "k"})).content == b"!<arch>\ndeb"


async def test_newer_apps_from_github_releases(monkeypatch, tmp_path):
    """Devices get app updates even when the bridge itself wasn't updated: the latest GitHub release is checked."""
    base, cache = tmp_path / "apps", tmp_path / "config" / "apps-github"
    base.mkdir()
    (base / "Streaminc.apk").write_bytes(b"old-tv")
    (base / "Streaminc-phone.apk").write_bytes(b"phone-same")
    (base / "versions.json").write_text(json.dumps({
        "tv": {"versionCode": 70, "versionName": "0.37.0", "file": "Streaminc.apk"},
        "phone": {"versionCode": 20, "versionName": "0.40.0", "file": "Streaminc-phone.apk"}}))
    release_versions = {"tv": {"versionCode": 77, "versionName": "0.40.0", "file": "Streaminc.apk"},
                        "phone": {"versionCode": 20, "versionName": "0.40.0", "file": "Streaminc-phone.apk"},
                        "pi": {"versionName": "0.40.0", "file": "Streaminc-pi.deb"}}
    files = {"Streaminc.apk": b"new-tv", "Streaminc-phone.apk": b"phone-same", "Streaminc-pi.deb": b"new-pi",
             "versions.json": json.dumps(release_versions).encode()}
    asked = []

    def handler(req: httpx.Request):
        asked.append(req.url.path)
        if req.url.path == "/repos/me/streaminc/releases/latest":
            return httpx.Response(200, json={"tag_name": "v0.40.0", "assets": [
                {"name": n, "size": len(b), "browser_download_url": f"https://dl.example/{n}"} for n, b in files.items()]})
        if req.url.host == "dl.example":
            return httpx.Response(200, content=files[req.url.path.lstrip("/")])
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as gh:
        st = await appupdates.check_github("me/streaminc", str(cache), str(base), client=gh)
    assert st["ok"] and st["release"] == "v0.40.0" and "tv 0.40.0" in st["message"] and "pi 0.40.0" in st["message"]
    assert "/Streaminc-phone.apk" not in asked                                  # same version: not downloaded again
    apps = appupdates.available(str(base), str(cache))
    assert apps["tv"]["versionCode"] == 77 and apps["tv"]["sha256"] == hashlib.sha256(b"new-tv").hexdigest()
    assert apps["phone"]["sha256"] == hashlib.sha256(b"phone-same").hexdigest()  # the bridge's own copy
    assert apps["pi"]["versionName"] == "0.40.0"
    assert open(appupdates.file_path("Streaminc.apk", str(base), str(cache)), "rb").read() == b"new-tv"
    assert appupdates.file_path("versions.json", str(base), str(cache)) is None   # only app files
    # Through the bridge: /api/apps offers the newer one and serves it
    monkeypatch.setenv("APPS_DIR", str(base))
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "config" / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "k")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        a = (await c.get("/api/apps", headers={"X-Api-Key": "k"})).json()
        assert a["tv"]["versionName"] == "0.40.0"
        assert (await c.get("/apps/Streaminc-pi.deb", headers={"X-Api-Key": "k"})).content == b"new-pi"


async def test_github_release_without_versions_or_repo(tmp_path):
    def handler(req):
        return httpx.Response(200, json={"tag_name": "v1", "assets": [{"name": "Streaminc.apk", "size": 1, "browser_download_url": "https://x/y"}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as gh:
        st = await appupdates.check_github("me/x", str(tmp_path / "c"), str(tmp_path), client=gh)
    assert st["ok"] is False and "versions.json" in st["message"]
    st = await appupdates.check_github("", str(tmp_path / "c"), str(tmp_path))
    assert st["ok"] is None and "off" in st["message"]


async def test_control_chooses_the_source_and_holds_back_apps(monkeypatch, tmp_path):
    """Control: from both (the newest), only the update zip, only GitHub, or nowhere; and apps held back."""
    zipdir, gh = tmp_path / "apps", tmp_path / "config" / "apps-github"
    zipdir.mkdir()
    gh.mkdir(parents=True)
    (zipdir / "Streaminc.apk").write_bytes(b"tv-old")
    (zipdir / "Streaminc-pi.deb").write_bytes(b"pi")
    (zipdir / "versions.json").write_text(json.dumps({
        "tv": {"versionCode": 1, "versionName": "1.0-b0001", "file": "Streaminc.apk"},
        "pi": {"versionName": "1.0-b0001", "file": "Streaminc-pi.deb"}}))
    (gh / "Streaminc-gh.apk").write_bytes(b"tv-new")
    (gh / "versions.json").write_text(json.dumps({"tv": {"versionCode": 2, "versionName": "1.0-b0002", "file": "Streaminc-gh.apk"}}))
    monkeypatch.setenv("APPS_DIR", str(zipdir))
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "config" / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "app_updates_hold", "")

    async def offered(source, hold=""):
        monkeypatch.setattr(main.settings, "app_updates_source", source)
        monkeypatch.setattr(main.settings, "app_updates_hold", hold)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
            apps = (await c.get("/api/apps")).json()
            return {k: v["url"] for k, v in apps.items()}, c
    assert (await offered("both"))[0] == {"tv": "/apps/Streaminc-gh.apk", "pi": "/apps/Streaminc-pi.deb"}
    assert (await offered("bridge"))[0] == {"tv": "/apps/Streaminc.apk", "pi": "/apps/Streaminc-pi.deb"}
    assert (await offered("github"))[0] == {"tv": "/apps/Streaminc-gh.apk"}
    assert (await offered("off"))[0] == {}
    assert (await offered("both", "pi"))[0] == {"tv": "/apps/Streaminc-gh.apk"}
    # a held-back or switched-off app can't be downloaded either
    monkeypatch.setattr(main.settings, "app_updates_source", "both")
    monkeypatch.setattr(main.settings, "app_updates_hold", "pi")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        assert (await c.get("/apps/Streaminc-pi.deb")).status_code == 404
        assert (await c.get("/apps/Streaminc-gh.apk")).status_code == 200


def test_hold_back_values_checked():
    import pytest
    s = main.cfg.Settings()
    main.cfg.apply(s, {"app_updates_hold": "pi, tv", "app_updates_source": "GITHUB"})
    assert (s.app_updates_hold, s.app_updates_source) == ("tv,pi", "github")
    with pytest.raises(ValueError):
        main.cfg.apply(s, {"app_updates_hold": "toaster"})
