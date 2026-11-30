"""Multiple libraries (Radarr/Sonarr root folders), e.g. "Movies" + "Kids movies".

New titles go to the folder that fits: family/animation titles to a kids folder when one exists,
everything else to the default folder. Radarr/Sonarr then import downloads into that same folder.
"""
from __future__ import annotations

import os
import re
import time

from .arr import ArrClient

KIDS_WORDS = re.compile(r"kid|child|copii|copil|famil|desen|cartoon|anim|junior|enfant|kinder|niñ", re.I)
KIDS_GENRES = {"animation", "family", "children", "kids"}
KIDS_CERTS = {"G", "PG", "TV-Y", "TV-Y7", "TV-Y7-FV", "TV-G", "U", "AL", "0", "6", "7", "AG", "AP-12"}

_cache: dict[str, tuple[float, list[dict]]] = {}


# Short forms like "kmovies", "k-series", "ktv", "kids_movies"
K_SHORT = re.compile(r"^k[\s._-]?(movies?|films?|series|shows?|tv|seriale|filme)$", re.I)


def label(path: str) -> str:
    """'/data/kids-movies' -> 'Kids movies', '/mnt/kmovies' -> 'Kids movies'"""
    base = os.path.basename(path.rstrip("/\\")) or path
    m = K_SHORT.match(base)
    if m:
        return "Kids " + m.group(1).lower()
    name = re.sub(r"[._-]+", " ", base).strip()
    return name[:1].upper() + name[1:] if name else path


def is_kids_folder(path: str) -> bool:
    base = os.path.basename(path.rstrip("/\\"))
    return bool(KIDS_WORDS.search(base) or K_SHORT.match(base))


async def roots(client: ArrClient) -> list[dict]:
    """Root folders of a Radarr/Sonarr, cached for a minute."""
    if not client.enabled:
        return []
    key = getattr(client, "base_url", str(id(client)))
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        data = await client.get("/rootfolder") or []
    except Exception:  # noqa: BLE001 - libraries are optional extras, never break a page
        data = []
    out = [{
        "path": r["path"].rstrip("/\\") or r["path"],
        "label": label(r["path"]),
        "kids": is_kids_folder(r["path"]),
        "freeSpace": r.get("freeSpace"),
    } for r in data]
    _cache[key] = (time.time() + 60, out)
    return out


def clear_cache() -> None:
    _cache.clear()


def item_root(item: dict, root_list: list[dict]) -> str | None:
    """Which root folder an existing Radarr movie / Sonarr series lives in."""
    rp = (item.get("rootFolderPath") or "").rstrip("/\\")
    if rp:
        return rp
    path = item.get("path") or ""
    best = None
    for r in root_list:
        if path == r["path"] or path.startswith(r["path"] + "/") or path.startswith(r["path"] + "\\"):
            if best is None or len(r["path"]) > len(best):
                best = r["path"]
    return best


def looks_like_kids(item: dict) -> bool:
    genres = {g.lower() for g in item.get("genres") or []}
    if genres & KIDS_GENRES:
        return True
    cert = (item.get("certification") or "").upper().strip()
    return cert in KIDS_CERTS


def suggest(item: dict, root_list: list[dict], preferred: str = "") -> str | None:
    """Folder a new title should go to."""
    if not root_list:
        return None
    kids = [r for r in root_list if r["kids"]]
    normal = [r for r in root_list if not r["kids"]] or root_list
    if kids and looks_like_kids(item):
        return kids[0]["path"]
    pref = preferred.rstrip("/\\")
    if pref and any(r["path"] == pref for r in normal):
        return pref
    return normal[0]["path"]


def public(root_list: list[dict]) -> list[dict]:
    return [{"path": r["path"], "label": r["label"], "kids": r["kids"]} for r in root_list]
