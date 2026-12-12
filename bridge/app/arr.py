"""Thin async clients for Radarr and Sonarr (API v3)."""
from __future__ import annotations

from typing import Any

import httpx


class ArrError(Exception):
    pass


class ArrClient:
    def __init__(self, name: str, base_url: str, api_key: str):
        self.name = name
        self.base_url = base_url
        self.enabled = bool(base_url and api_key)
        self._client = httpx.AsyncClient(
            base_url=f"{base_url}/api/v3",
            headers={"X-Api-Key": api_key},
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    async def _req(self, method: str, path: str, **kw) -> Any:
        if not self.enabled:
            raise ArrError(f"{self.name} is not configured")
        try:
            r = await self._client.request(method, path, **kw)
        except httpx.TimeoutException as e:
            raise ArrError(f"{self.name} took too long to answer (the indexers may be slow); try again") from e
        except httpx.HTTPError as e:
            raise ArrError(f"{self.name} unreachable: {str(e) or type(e).__name__}") from e
        if r.status_code >= 400:
            raise ArrError(f"{self.name} {method} {path} -> {r.status_code}: {r.text[:300]}")
        if not r.content:
            return None
        return r.json()

    async def get(self, path: str, **params) -> Any:
        return await self._req("GET", path, params={k: v for k, v in params.items() if v is not None})

    async def post(self, path: str, body: Any) -> Any:
        return await self._req("POST", path, json=body)

    async def put(self, path: str, body: Any) -> Any:
        return await self._req("PUT", path, json=body)

    async def delete(self, path: str, **params) -> Any:
        """Only used by the owner's "Delete from your server" (v2.0), and only while the recycle bin is on."""
        return await self._req("DELETE", path, params={k: v for k, v in params.items() if v is not None})

    async def system_status(self) -> dict:
        return await self.get("/system/status")

    async def default_root_and_profile(self, root_pref: str, profile_pref: str) -> tuple[str, int]:
        roots = await self.get("/rootfolder")
        profiles = await self.get("/qualityprofile")
        if not roots or not profiles:
            raise ArrError(f"{self.name} has no root folder or quality profile configured")
        root = next((r["path"] for r in roots if r["path"].rstrip("/") == root_pref.rstrip("/")), None) \
            if root_pref else None
        profile = None
        if profile_pref:
            profile = next(
                (p["id"] for p in profiles
                 if str(p["id"]) == profile_pref or p["name"].lower() == profile_pref.lower()),
                None,
            )
        return root or roots[0]["path"], profile or profiles[0]["id"]

    async def queue_details(self, **params) -> list[dict]:
        """Queue entries. Works on Radarr v4/v5 and Sonarr v3/v4."""
        data = await self.get("/queue/details", **params)
        return data or []

    async def releases(self, **params) -> list[dict]:
        # A search asks every indexer: a whole season can take minutes (the apps wait 180 s for the bridge).
        return await self._req("GET", "/release", params={k: v for k, v in params.items() if v is not None},
                               timeout=httpx.Timeout(170.0, connect=10.0)) or []

    async def grab(self, guid: str, indexer_id: int) -> Any:
        return await self.post("/release", {"guid": guid, "indexerId": indexer_id})

    async def command(self, name: str, **body) -> Any:
        return await self.post("/command", {"name": name, **body})


def pick_image(images: list[dict] | None, cover_type: str) -> str | None:
    """Prefer the remote (internet) URL so the TV can load it without the *arr's auth."""
    for img in images or []:
        if img.get("coverType") == cover_type:
            return img.get("remoteUrl") or img.get("url")
    return None
