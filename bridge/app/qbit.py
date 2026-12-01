"""qBittorrent WebUI API client (v2). Read-mostly: it never removes torrents or files."""
from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx


class QbitError(Exception):
    pass


class QbitClient:
    def __init__(self, base_url: str, username: str, password: str, api_key: str = ""):
        self.enabled = bool(base_url)
        self.base_url = base_url
        self.username = username
        self.password = password
        self.api_key = api_key
        headers = {"Referer": base_url, "Origin": base_url}
        if api_key:
            # qBittorrent >= 5.2 API key auth: no login/cookie needed.
            headers["Authorization"] = f"Bearer {api_key}"
        self._client = httpx.AsyncClient(
            base_url=f"{base_url}/api/v2",
            timeout=httpx.Timeout(30.0, connect=10.0),
            headers=headers,
        )
        self._login_lock = asyncio.Lock()
        self._logged_in = False
        # hash -> (timestamp, piece states)
        self._piece_cache: dict[str, tuple[float, list[int]]] = {}
        self._mode_locks: dict[str, asyncio.Lock] = {}
        self._toggled: dict[tuple[str, str], float] = {}
        self._file_prio: dict[str, int] = {}

    async def _login(self) -> None:
        if self.api_key or not self.username:
            # Assume "bypass authentication for clients on localhost/whitelisted subnets".
            self._logged_in = True
            return
        r = await self._client.post(
            "/auth/login", data={"username": self.username, "password": self.password}
        )
        if r.status_code != 200 or r.text.strip() != "Ok.":
            raise QbitError(f"qBittorrent login failed ({r.status_code}): {r.text[:200]}")
        self._logged_in = True

    async def _req(self, method: str, path: str, **kw) -> httpx.Response:
        if not self.enabled:
            raise QbitError("qBittorrent is not configured")
        for attempt in range(2):
            if not self._logged_in:
                async with self._login_lock:
                    if not self._logged_in:
                        await self._login()
            try:
                r = await self._client.request(method, path, **kw)
            except httpx.HTTPError as e:
                raise QbitError(f"qBittorrent unreachable: {e}") from e
            if r.status_code in (401, 403) and self.api_key:
                raise QbitError(
                    "qBittorrent rejected the API key (needs qBittorrent 5.2+; check QBIT_API_KEY)"
                )
            if r.status_code == 403 and attempt == 0:
                self._logged_in = False
                continue
            if r.status_code >= 400:
                raise QbitError(f"qBittorrent {path} -> {r.status_code}: {r.text[:200]}")
            return r
        raise QbitError("qBittorrent authentication failed")

    async def _json(self, path: str, **params) -> Any:
        r = await self._req("GET", path, params=params)
        return r.json()

    async def version(self) -> str:
        r = await self._req("GET", "/app/version")
        return r.text

    async def torrent(self, hash_: str) -> dict | None:
        data = await self._json("/torrents/info", hashes=hash_.lower())
        return data[0] if data else None

    async def torrents(self, hashes: list[str]) -> dict[str, dict]:
        if not hashes:
            return {}
        data = await self._json("/torrents/info", hashes="|".join(h.lower() for h in hashes))
        return {t["hash"].lower(): t for t in data}

    async def all(self, category: str | None = None) -> list[dict]:
        return await self._json("/torrents/info", **({"category": category} if category else {}))

    async def add(self, kind: str, payload, category: str | None = None) -> str | None:
        """Add a release ("magnet", uri) or ("file", bytes) to qBittorrent's default folder; returns its hash."""
        from app.burn import magnet_hash, torrent_hash
        data = {"category": category} if category else {}
        if kind == "magnet":
            await self._req("POST", "/torrents/add", data={**data, "urls": payload})
            return magnet_hash(payload)
        await self._req("POST", "/torrents/add", data=data,
                        files={"torrents": ("streaminc-burn.torrent", payload, "application/x-bittorrent")})
        return torrent_hash(payload)

    async def no_seeding(self, hash_: str) -> None:
        """Watch & burn: never share it — ratio and seeding time limits 0 (it stops when complete)."""
        await self._req("POST", "/torrents/setShareLimits", data={"hashes": hash_.lower(), "ratioLimit": "0",
                        "seedingTimeLimit": "0", "inactiveSeedingTimeLimit": "0"})

    async def stop(self, hash_: str) -> None:
        for endpoint in ("/torrents/stop", "/torrents/pause"):      # qBittorrent 5: stop, 4: pause
            try:
                await self._req("POST", endpoint, data={"hashes": hash_.lower()})
                return
            except QbitError:
                continue

    async def delete(self, hash_: str, files: bool = True) -> None:
        await self._req("POST", "/torrents/delete", data={"hashes": hash_.lower(), "deleteFiles": "true" if files else "false"})

    async def files(self, hash_: str) -> list[dict]:
        return await self._json("/torrents/files", hash=hash_.lower())

    async def properties(self, hash_: str) -> dict:
        return await self._json("/torrents/properties", hash=hash_.lower())

    async def piece_states(self, hash_: str, max_age: float = 0.75) -> list[int]:
        """0 = not downloaded, 1 = downloading, 2 = downloaded."""
        h = hash_.lower()
        cached = self._piece_cache.get(h)
        now = time.monotonic()
        if cached and now - cached[0] < max_age:
            return cached[1]
        states = await self._json("/torrents/pieceStates", hash=h)
        self._piece_cache[h] = (now, states)
        return states

    async def ensure_streaming_mode(self, hash_: str, file_index: int | None = None) -> None:
        """Download in order with first/last pieces early, so playback can start fast.

        qBittorrent's API only has *toggle* endpoints, and its torrent info can lag a moment behind.
        Toggling on every poll could therefore switch sequential mode OFF again (two toggles = off).
        So: one caller at a time per torrent, at most one toggle per setting per 2 minutes, and
        the result is re-read after toggling.

        This only changes download *order*. The torrent keeps every file and keeps seeding.
        """
        h = hash_.lower()
        lock = self._mode_locks.setdefault(h, asyncio.Lock())
        async with lock:
            t = await self.torrent(h)
            if not t:
                return
            now = time.monotonic()
            if t.get("progress", 0) < 1:
                for field, endpoint in (("seq_dl", "/torrents/toggleSequentialDownload"),
                                        ("f_l_piece_prio", "/torrents/toggleFirstLastPiecePrio")):
                    if t.get(field):
                        continue
                    key = (h, field)
                    if now - self._toggled.get(key, -1e9) < 120:
                        continue  # toggled recently; the info we see is probably stale
                    await self._req("POST", endpoint, data={"hashes": h})
                    self._toggled[key] = now
                if file_index is not None and self._file_prio.get(h) != file_index:
                    await self._req("POST", "/torrents/filePrio",
                                    data={"hash": h, "id": str(file_index), "priority": "7"})
                    self._file_prio[h] = file_index
            state = t.get("state", "")
            if state in ("pausedDL", "stoppedDL"):
                # Resume a paused download the user asked to watch (v4: resume, v5: start).
                for endpoint in ("/torrents/start", "/torrents/resume"):
                    try:
                        await self._req("POST", endpoint, data={"hashes": h})
                        break
                    except QbitError:
                        continue
