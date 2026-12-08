"""Collections (Mission: Impossible, The Lord of the Rings…): which films of a TMDB collection are on your server,
"Complete the collection" on Home, and getting the missing ones in one go.

Which collections you have comes from Radarr (each movie knows its collection); the films of a collection, their
posters and dates come from TMDB (cached for a week). Pure helpers here; the bridge does the calls.
"""
from __future__ import annotations

import datetime as dt
from typing import Callable

COLLECTION_TTL = 7 * 86400
HOME_MAX = 20           # collections shown on Home
LOOKUP_MAX = 60         # collections looked up on TMDB for Home (the ones with most films on the server first)


def library_collections(movies: list[dict]) -> dict[int, int]:
    """Radarr's movies → {collection tmdbId: how many of its films are on the server}."""
    out: dict[int, int] = {}
    for m in movies:
        cid = (m.get("collection") or {}).get("tmdbId")
        if cid and m.get("hasFile"):
            out[cid] = out.get(cid, 0) + 1
    return out


def released(part: dict, today: dt.date) -> bool:
    d = part.get("release_date") or ""
    return bool(d) and d <= today.isoformat()


def page(coll: dict, card: Callable[[dict], dict | None], today: dt.date) -> dict:
    """A collection's page: its films in release order (not yet released ones last), and what's missing."""
    parts = sorted(coll.get("parts") or [], key=lambda p: (not released(p, today), p.get("release_date") or "9999"))
    items, missing = [], []
    for p in parts:
        c = card(p)
        if not c:
            continue
        if not released(p, today):
            c["caption"] = "Coming " + p["release_date"] if p.get("release_date") else "Not out yet"
        elif not c.get("hasFile"):
            missing.append(c)
        items.append(c)
    have = sum(1 for c in items if c.get("hasFile"))
    out_now = sum(1 for p in parts if released(p, today))
    img = "https://image.tmdb.org/t/p/"
    return {
        "type": "collection", "id": coll.get("id"), "tmdbId": coll.get("id"),
        "title": coll.get("name") or "", "overview": coll.get("overview") or "",
        "poster": f"{img}w342{coll['poster_path']}" if coll.get("poster_path") else (items[0].get("poster") if items else None),
        "fanart": f"{img}w1280{coll['backdrop_path']}" if coll.get("backdrop_path") else None,
        "have": have, "total": out_now, "caption": f"{have} of {out_now} on your server",
        "items": items, "missing": [{"tmdbId": c["tmdbId"], "title": c.get("title")} for c in missing],
    }


def card_of(p: dict) -> dict:
    """The collection as a Home card (from its page)."""
    return {k: p[k] for k in ("type", "id", "tmdbId", "title", "overview", "poster", "fanart", "caption")} | {
        "inLibrary": p["have"] > 0, "hasFile": False}


def home_row(pages: list[dict]) -> list[dict]:
    """Complete the collection: started (at least one film here) but not complete; closest to complete first."""
    todo = [p for p in pages if p["have"] > 0 and p["missing"]]
    todo.sort(key=lambda p: (-p["have"] / max(1, p["total"]), len(p["missing"]), p["title"]))
    return [card_of(p) for p in todo[:HOME_MAX]]
