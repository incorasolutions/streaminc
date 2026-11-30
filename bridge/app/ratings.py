"""More ratings for movie/series pages: Rotten Tomatoes (critics + audience), Metacritic, Letterboxd, IMDb…

Source: MDBList (https://mdblist.com), which collects them per TMDB id. Needs a free API key from your mdblist.com
account (Preferences → API). Free accounts have a daily request limit, so results are cached for a day.
"""
from __future__ import annotations

import time

import httpx

BASE = "https://api.mdblist.com"
CACHE_SECONDS = 24 * 3600
LIMITED_SECONDS = 3600

# source -> (label, scale): the order is how they're shown on the TV.
SOURCES = {
    "tomatoes": ("Rotten Tomatoes", 100),
    "popcorn": ("Audience", 100),
    "metacritic": ("Metacritic", 100),
    "letterboxd": ("Letterboxd", 5),
    "imdb": ("IMDb", 10),
    "trakt": ("Trakt", 100),
}


class MdbListError(Exception):
    pass


def normalize(data: dict) -> list[dict]:
    """MDBList's reply → [{source, label, value, display, votes, url}], best-known sources only, in display order."""
    found: dict[str, dict] = {}
    for r in data.get("ratings") or []:
        src = (r.get("source") or "").lower()
        if src not in SOURCES or src in found:
            continue
        value = r.get("value")
        if value in (None, "", 0) and src != "letterboxd":
            score = r.get("score")
            value = score if src in ("tomatoes", "popcorn", "metacritic", "trakt") else None
        try:
            value = float(value)
        except (TypeError, ValueError):
            continue
        if value <= 0:
            continue
        label, scale = SOURCES[src]
        if scale == 100:
            display = f"{value:.0f}%" if src in ("tomatoes", "popcorn", "trakt") else f"{value:.0f}"
        else:
            display = f"{value:.1f}"
        found[src] = {"source": src, "label": label, "value": value, "display": display,
                      "votes": r.get("votes"), "url": r.get("url")}
    return [found[s] for s in SOURCES if s in found]


class MdbList:
    def __init__(self, api_key: str, transport: httpx.AsyncBaseTransport | None = None):
        self.api_key = api_key.strip()
        self.enabled = bool(self.api_key)
        self._client = httpx.AsyncClient(base_url=BASE, timeout=httpx.Timeout(8.0, connect=5.0), transport=transport)
        self._cache: dict[tuple[str, int], tuple[float, list[dict]]] = {}
        self._limited_until = 0.0

    async def fetch(self, kind: str, tmdb_id: int) -> list[dict]:
        """kind: movie | tv. Cached for a day; [] when unknown, not configured or the daily limit is reached."""
        if not self.enabled:
            return []
        key = ("show" if kind == "tv" else "movie", int(tmdb_id))
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
        if time.time() < self._limited_until:
            return hit[1] if hit else []
        try:
            # The key travels only in the query of this one request; it is never logged or returned.
            r = await self._client.get(f"/tmdb/{key[0]}/{key[1]}", params={"apikey": self.api_key})
        except httpx.HTTPError:
            return hit[1] if hit else []
        if r.status_code == 429:
            self._limited_until = time.time() + LIMITED_SECONDS
            return hit[1] if hit else []
        if r.status_code in (401, 403):
            raise MdbListError("MDBList refused the API key")
        if r.status_code == 404 or r.status_code >= 400:
            self._cache[key] = (time.time(), [])
            return []
        out = normalize(r.json())
        if len(self._cache) > 5000:
            self._cache.clear()
        self._cache[key] = (time.time(), out)
        return out
