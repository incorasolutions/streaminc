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
