"""App updates from the bridge: the TV, phone and tablet APKs, the Windows, Linux and Raspberry Pi apps.

Two places: the apps that came in the bridge's update zip (/apps, read only, with versions.json), and newer ones
the bridge fetches by itself from the project's GitHub Releases (/config/apps-github), so devices get app updates
even when the bridge itself wasn't updated. The newest of the two is offered. Apps ask /api/apps, download
through the bridge (secure connection, your key) and check the SHA-256 before installing.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time

# windows = portable zip (older Windows apps), windowsSetup = the installer (Streaminc-Setup.exe, v0.29+).
PLATFORMS = ("tv", "phone", "tablet", "windows", "windowsSetup", "linux", "pi")
_sha_cache: dict[str, tuple[float, int, str]] = {}


def folder() -> str:
    return os.environ.get("APPS_DIR", "/apps")


def _sha256(path: str) -> str:
    st = os.stat(path)
    hit = _sha_cache.get(path)
    if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
        return hit[2]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    _sha_cache[path] = (st.st_mtime, st.st_size, h.hexdigest())
    return h.hexdigest()


def _version(v: dict) -> tuple:
    parts = []
    for p in re.split(r"[.-]", str(v.get("versionName") or "0")):   # 1.0-v0000.s0000…b0001.os0000 from 1.0 on
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits or 0))
    return (int(v.get("versionCode") or 0), tuple(parts))


def _entries(base: str) -> dict:
    """{platform: (version entry, path)} for the files that are really in this folder."""
    try:
        with open(os.path.join(base, "versions.json"), encoding="utf-8") as f:
            versions = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for name in PLATFORMS:
        v = versions.get(name) or {}
        file = os.path.basename(str(v.get("file") or ""))
        path = os.path.join(base, file)
        if file and os.path.isfile(path):
            out[name] = (v, path)
    return out


SOURCES = ("both", "bridge", "github", "off")


def _chosen(base: str | None, extra: str | None, source: str = "both", hold=()) -> dict:
    """source (the bridge's Control): both = the newest of the update zip and GitHub, bridge = only the update zip,
    github = only GitHub Releases, off = none. hold: platforms whose updates are held back (not offered)."""
    if source == "off":
        return {}
    mine = _entries(base or folder()) if source in ("both", "bridge") else {}
    if extra and source in ("both", "github"):
        for name, (v, path) in _entries(extra).items():
            if name not in mine or _version(v) > _version(mine[name][0]):
                mine[name] = (v, path)
    return {k: v for k, v in mine.items() if k not in hold}


def available(base: str | None = None, extra: str | None = None, source: str = "both", hold=()) -> dict:
    """{"tv": {...}, "phone": {...}, …}: per app, the newest file the bridge has (update zip or GitHub)."""
    out = {}
    for name, (v, path) in _chosen(base, extra, source, hold).items():
        file = os.path.basename(path)
        out[name] = {"versionName": str(v.get("versionName") or ""), "versionCode": int(v.get("versionCode") or 0),
                     "size": os.path.getsize(path), "sha256": _sha256(path), "url": f"/apps/{file}"}
    return out


def file_path(name: str, base: str | None = None, extra: str | None = None, source: str = "both", hold=()) -> str | None:
    """Only the files offered in /api/apps can be downloaded."""
    for _platform, (_v, path) in _chosen(base, extra, source, hold).items():
        if os.path.basename(path) == name:
            return path
    return None


# --------------------------------------------------------------------------- newer apps from GitHub Releases

status: dict = {"checked": 0, "ok": None, "message": "not checked yet", "release": ""}


async def check_github(repo: str, cache: str, base: str | None = None, client=None) -> dict:
    """Look at the latest GitHub release of `repo`; download the apps that are newer than what the bridge has.
    The release must carry versions.json (the same file as in the update zip) next to the app files."""
    import httpx
    repo = (repo or "").strip().strip("/")
    if not repo or repo.count("/") != 1:
        status.update(checked=int(time.time()), ok=None, message="off (no GitHub repository set)", release="")
        return status
    own = client is None
    client = client or httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(600, connect=15),
                                         headers={"User-Agent": "streaminc-bridge", "Accept": "application/vnd.github+json"})
    try:
        r = await client.get(f"https://api.github.com/repos/{repo}/releases/latest")
        if r.status_code == 404:
            status.update(checked=int(time.time()), ok=True, message="no release published yet", release="")
            return status
        r.raise_for_status()
        rel = r.json()
        assets = {a["name"]: a for a in rel.get("assets") or []}
        if "versions.json" not in assets:
            status.update(checked=int(time.time()), ok=False, release=rel.get("tag_name", ""),
                          message="the release has no versions.json, so its apps can't be offered")
            return status
        v = await client.get(assets["versions.json"]["browser_download_url"])
        v.raise_for_status()
        versions = v.json()
        os.makedirs(cache, exist_ok=True)
        have = _chosen(base, cache)
        got = []
        for name in PLATFORMS:
            entry = versions.get(name) or {}
            file = os.path.basename(str(entry.get("file") or ""))
            if not file or file not in assets:
                continue
            if name in have and _version(entry) <= _version(have[name][0]):
                continue
            part = os.path.join(cache, file + ".part")
            async with client.stream("GET", assets[file]["browser_download_url"]) as d:
                d.raise_for_status()
                with open(part, "wb") as f:
                    async for chunk in d.aiter_bytes(1 << 20):
                        f.write(chunk)
            size = int(assets[file].get("size") or 0)
            if size and os.path.getsize(part) != size:
                os.remove(part)
                raise RuntimeError(f"{file}: download incomplete")
            os.replace(part, os.path.join(cache, file))
            cached = _read(cache)
            cached[name] = entry
            _write(cache, cached)
            got.append(f"{name} {entry.get('versionName')}")
        status.update(checked=int(time.time()), ok=True, release=rel.get("tag_name", ""),
                      message=("downloaded: " + ", ".join(got)) if got else "the apps are up to date")
    except Exception as e:  # noqa: BLE001 - a failed check never stops the bridge
        status.update(checked=int(time.time()), ok=False, message=f"couldn't check GitHub: {e}")
    finally:
        if own:
            await client.aclose()
    return status


def _read(folder_: str) -> dict:
    try:
        with open(os.path.join(folder_, "versions.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write(folder_: str, data: dict) -> None:
    tmp = os.path.join(folder_, "versions.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, os.path.join(folder_, "versions.json"))
