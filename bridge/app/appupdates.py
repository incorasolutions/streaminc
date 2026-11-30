"""App updates from the bridge: the TV and phone APKs and the Windows app, as they came in the update zip.

The update script unpacks the release next to the bridge; docker-compose shows that folder to the bridge as /apps
(read only). versions.json there says which version each file is. Apps ask /api/apps, download through the bridge
(secure connection, your key) and check the SHA-256 before installing.
"""
from __future__ import annotations

import hashlib
import json
import os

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


def available(base: str | None = None) -> dict:
    """{"tv": {...}, "phone": {...}, "windows": {...}} for the files that are actually there."""
    base = base or folder()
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
        if not file or not os.path.isfile(path):
            continue
        out[name] = {"versionName": str(v.get("versionName") or ""), "versionCode": int(v.get("versionCode") or 0),
                     "size": os.path.getsize(path), "sha256": _sha256(path), "url": f"/apps/{file}"}
    return out


def file_path(name: str, base: str | None = None) -> str | None:
    """Only the files listed in versions.json can be downloaded."""
    base = base or folder()
    allowed = {os.path.basename(d["url"]) for d in available(base).values()}
    return os.path.join(base, name) if name in allowed else None
