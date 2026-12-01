"""Prowlarr2 (your burning indexers, for Watch & burn): search it, and ask it to grab a release — Prowlarr2 sends it
to its own download client (the same qBittorrent as the bridge's)."""
from __future__ import annotations

from typing import Any

import httpx


class ProwlarrError(Exception):
    pass


class Prowlarr:
    def __init__(self, base_url: str, api_key: str, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = (base_url or "").rstrip("/")
        self.enabled = bool(self.base_url and api_key)
        self._client = httpx.AsyncClient(base_url=f"{self.base_url}/api/v1", headers={"X-Api-Key": api_key},
                                         timeout=httpx.Timeout(120.0, connect=10.0), transport=transport)

    async def _req(self, method: str, path: str, **kw) -> Any:
        if not self.enabled:
            raise ProwlarrError("Watch & burn isn't set up (Prowlarr2 on the setup page)")
        try:
            r = await self._client.request(method, path, **kw)
        except httpx.TimeoutException as e:
            raise ProwlarrError("Prowlarr2 took too long to answer (the indexers may be slow); try again") from e
        except httpx.HTTPError as e:
            raise ProwlarrError(f"Prowlarr2 unreachable: {str(e) or type(e).__name__}") from e
        if r.status_code >= 400:
            raise ProwlarrError(f"Prowlarr2 {path} -> {r.status_code}: {r.text[:200]}")
        return r.json() if r.content else None

    async def search(self, query: str, categories: list[int]) -> list[dict]:
        params = [("query", query), ("type", "search"), ("limit", "100")] + [("categories", str(c)) for c in categories]
        return await self._req("GET", "/search", params=params) or []

    async def grab(self, guid: str, indexer_id: int) -> Any:
        """Prowlarr2 sends the release to its download client."""
        return await self._req("POST", "/search", json={"guid": guid, "indexerId": indexer_id})

    async def fetch(self, url: str) -> tuple[str, Any]:
        """A release's download link (from a search): ("magnet", uri) or ("file", .torrent bytes)."""
        if (url or "").startswith("magnet:"):
            return "magnet", url
        if not self.enabled or not url:
            raise ProwlarrError("this release has no download link")
        for _ in range(5):
            try:
                r = await self._client.get(url, follow_redirects=False)
            except httpx.HTTPError as e:
                raise ProwlarrError(f"couldn't download the release: {str(e) or type(e).__name__}") from e
            if r.is_redirect:
                url = r.headers.get("location", "")
                if url.startswith("magnet:"):
                    return "magnet", url
                continue
            if r.status_code >= 400:
                raise ProwlarrError(f"couldn't download the release ({r.status_code}): {r.text[:150]}")
            if r.content[:1] != b"d":
                raise ProwlarrError("the indexer didn't send a .torrent file")
            return "file", r.content
        raise ProwlarrError("couldn't download the release (too many redirects)")

    async def ping(self) -> Any:
        return await self._req("GET", "/system/status")
