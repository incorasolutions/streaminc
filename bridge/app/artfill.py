"""Fill in missing pictures and plot for cards from TMDB, so no tile is ever empty.

Radarr/Sonarr sometimes have no poster or backdrop for a title (new, obscure or not yet released ones).
Every card with a gap gets them from TMDB, by tmdbId, or by tvdbId/imdbId through /find.
Responses are cached by the Tmdb client (memory + the bridge's metadata folder), so it is cheap after the first time.
"""
from __future__ import annotations

import asyncio

from .discover import IMG, Tmdb

TTL = 30 * 86400
LIMIT = 300  # at most this many lookups per request; the rest fill on later visits as the cache warms


def _gaps(c: dict) -> bool:
    return isinstance(c, dict) and c.get("type") in ("movie", "series") and (
        not c.get("poster") or not c.get("fanart") or not c.get("overview"))


async def _lookup(tmdb: Tmdb, c: dict) -> dict | None:
    kind = "movie" if c["type"] == "movie" else "tv"
    tmdb_id = c.get("tmdbId")
    if not tmdb_id:
        for source, key in (("tvdb_id", "tvdbId"), ("imdb_id", "imdbId")):
            ext = c.get(key) or (c.get("id") if key == "tvdbId" and kind == "tv" else None)
            if ext:
                d = await tmdb.get(f"/find/{ext}", ttl=TTL, external_source=source)
                res = d.get(f"{kind}_results") or []
                if res:
                    tmdb_id = res[0]["id"]
                    break
    if not tmdb_id:
        return None
    return await tmdb.get(f"/{kind}/{tmdb_id}", ttl=TTL)


_background: set[asyncio.Task] = set()


async def fill(tmdb: Tmdb, cards: list[dict], wait: float = 4.0) -> list[dict]:
    """Fill poster/fanart/overview in place (and return the list). Never raises.
    Waits at most `wait` seconds; lookups still running then finish in the background and warm the cache."""
    from .config import settings
    if not tmdb.enabled or not cards or settings.artfill == "off":
        return cards
    todo = [c for c in cards if _gaps(c)][:LIMIT]
    sem = asyncio.Semaphore(8)

    async def one(c: dict):
        try:
            async with sem:
                d = await _lookup(tmdb, c)
        except Exception:  # noqa: BLE001 — a missing picture is never worth an error
            return
        if not d:
            return
        if not c.get("poster") and d.get("poster_path"):
            c["poster"] = f"{IMG}w342{d['poster_path']}"
        if not c.get("fanart") and d.get("backdrop_path"):
            c["fanart"] = f"{IMG}w1280{d['backdrop_path']}"
        if not c.get("overview") and d.get("overview"):
            c["overview"] = d["overview"]
        if not c.get("tmdbId") and d.get("id"):
            c["tmdbId"] = d["id"]

    if not todo:
        return cards
    task = asyncio.ensure_future(asyncio.gather(*(one(c) for c in todo)))
    _background.add(task)
    task.add_done_callback(_background.discard)
    await asyncio.wait({task}, timeout=wait)
    return cards
