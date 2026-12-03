"""Deluge (its Web UI's JSON-RPC API) as the download client for Watch & burn: Prowlarr2 + Deluge grab the release;
the bridge finds it, plays it in order while it downloads, turns seeding off and removes it afterwards.

It answers like the bridge's qBittorrent client (torrent, files, properties, piece_states, ensure_streaming_mode,
all, no_seeding, stop, delete), so the streaming code works with either."""
from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx

KEYS = ["name", "progress", "state", "save_path", "label", "total_size", "files", "file_priorities", "piece_length",
        "time_added", "hash", "download_payload_rate", "num_seeds", "num_peers"]


class DelugeError(Exception):
    pass


class Deluge:
    def __init__(self, base_url: str, password: str, transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = (base_url or "").rstrip("/")
        self.password = password or ""
        self.enabled = bool(self.base_url)
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=httpx.Timeout(30.0, connect=10.0), transport=transport)
        self._id = 0
        self._ready = False
        self._lock = asyncio.Lock()

    async def _rpc(self, method: str, *params) -> Any:
        self._id += 1
        try:
            r = await self._client.post("/json", json={"method": method, "params": list(params), "id": self._id})
        except httpx.HTTPError as e:
            raise DelugeError(f"Deluge unreachable: {str(e) or type(e).__name__}") from e
        if r.status_code >= 400:
            raise DelugeError(f"Deluge {method} -> {r.status_code}")
        d = r.json()
        if d.get("error"):
            err = d["error"]
            raise DelugeError(f"Deluge {method}: {err.get('message') if isinstance(err, dict) else err}")
        return d.get("result")

    async def _login(self) -> None:
        """Log in to the Web UI and make sure it's connected to its Deluge daemon."""
        async with self._lock:
            if self._ready:
                return
            if not await self._rpc("auth.login", self.password):
                raise DelugeError("Deluge rejected the password (Web UI password)")
            if not await self._rpc("web.connected"):
                hosts = await self._rpc("web.get_hosts") or []
                if not hosts:
                    raise DelugeError("Deluge's Web UI has no daemon to connect to")
                await self._rpc("web.connect", hosts[0][0])
            self._ready = True

    async def call(self, method: str, *params) -> Any:
        if not self.enabled:
            raise DelugeError("Deluge is not configured")
        await self._login()
        try:
            return await self._rpc(method, *params)
        except DelugeError as e:
            if "Not authenticated" in str(e) or "not connected" in str(e).lower():
                self._ready = False
                await self._login()
                return await self._rpc(method, *params)
            raise

    async def add(self, kind: str, payload: Any, label: str | None = None) -> str | None:
        """Add a release ("magnet", uri) or ("file", bytes) to Deluge's default download folder; returns its hash.
        The label is set only when Deluge's Label plugin is on (nothing depends on it)."""
        import base64
        if kind == "magnet":
            h = await self.call("core.add_torrent_magnet", payload, {})
        else:
            h = await self.call("core.add_torrent_file", "streaminc-burn.torrent", base64.b64encode(payload).decode(), {})
        h = (h or "").lower() or None
        if h and label:
            try:
                if label not in (await self.call("label.get_labels") or []):
                    await self.call("label.add", label)
                await self.call("label.set_torrent", h, label)
            except DelugeError:
                pass
        return h

    # ---------------------------------------------------------------- answering like the qBittorrent client
    @staticmethod
    def _torrent(h: str, s: dict) -> dict:
        state = (s.get("state") or "").lower()
        progress = float(s.get("progress") or 0) / 100.0
        qstate = {"seeding": "uploading", "downloading": "downloading", "queued": "queuedDL", "checking": "checkingDL",
                  "error": "error"}.get(state, "pausedUP" if state == "paused" and progress >= 1 else "pausedDL" if state == "paused" else state)
        save = s.get("save_path") or ""
        return {"hash": h.lower(), "name": s.get("name") or "", "progress": progress, "state": qstate,
                "save_path": save, "content_path": os.path.join(save, s.get("name") or "") if save else "",
                "category": s.get("label") or "", "added_on": float(s.get("time_added") or 0), "size": s.get("total_size") or 0,
                "dlspeed": int(s.get("download_payload_rate") or 0), "num_seeds": int(s.get("num_seeds") or 0),
                "num_leechs": int(s.get("num_peers") or 0)}

    async def all(self, category: str | None = None) -> list[dict]:
        got = await self.call("core.get_torrents_status", {}, KEYS) or {}
        out = [self._torrent(h, s) for h, s in got.items()]
        # Deluge without the Label plugin has no labels: then every torrent counts (it's the burn-only client)
        return [t for t in out if not category or not t["category"] or t["category"] == category]

    async def _status(self, h: str, keys: list[str]) -> dict:
        return await self.call("core.get_torrent_status", h.lower(), keys) or {}

    async def torrent(self, h: str) -> dict | None:
        s = await self._status(h, KEYS)
        return self._torrent(h, s) if s else None

    async def files(self, h: str) -> list[dict]:
        s = await self._status(h, ["files", "file_priorities"])
        prios = s.get("file_priorities") or []
        return [{"index": f.get("index", i), "name": f.get("path") or "", "size": int(f.get("size") or 0),
                 "priority": prios[i] if i < len(prios) else 1} for i, f in enumerate(s.get("files") or [])]

    async def properties(self, h: str) -> dict:
        s = await self._status(h, ["piece_length"])
        return {"piece_size": int(s.get("piece_length") or 0)}

    async def piece_states(self, h: str, max_age: float = 0.75) -> list[int]:
        """Like qBittorrent's: 2 = downloaded, 1 = downloading, 0 = not yet (Deluge: 3 / 2 / 1 or 0)."""
        s = await self._status(h, ["pieces"])
        return [2 if p == 3 else 1 if p == 2 else 0 for p in (s.get("pieces") or [])]

    async def ensure_streaming_mode(self, h: str, file_index: int | None = None) -> None:
        """In playback order, first and last pieces early; resumed if paused."""
        await self.call("core.set_torrent_options", [h.lower()],
                        {"sequential_download": True, "prioritize_first_last_pieces": True})
        t = await self.torrent(h)
        if t and t["state"] == "pausedDL":
            for m, p in (("core.resume_torrent", [h.lower()]), ("core.resume_torrents", [h.lower()])):
                try:
                    await self.call(m, p)
                    break
                except DelugeError:
                    continue

    async def no_seeding(self, h: str) -> None:
        """Never shared: stops at ratio 0 when complete."""
        await self.call("core.set_torrent_options", [h.lower()],
                        {"stop_at_ratio": True, "stop_ratio": 0.0, "remove_at_ratio": False})

    async def stop(self, h: str) -> None:
        for m, p in (("core.pause_torrent", [h.lower()]), ("core.pause_torrents", [h.lower()])):
            try:
                await self.call(m, p)
                return
            except DelugeError:
                continue

    async def delete(self, h: str, files: bool = True) -> None:
        await self.call("core.remove_torrent", h.lower(), bool(files))

    async def version(self) -> str:
        return str(await self.call("daemon.info") or "")
