"""Transmission (its RPC API) as the download client for Watch & burn: the bridge adds the release, plays it in order
while it downloads, turns seeding off and removes it afterwards.

It answers like the bridge's qBittorrent client (add, torrent, files, properties, piece_states, ensure_streaming_mode,
all, no_seeding, stop, delete), so the streaming code works with any of them."""
from __future__ import annotations

import asyncio
import base64
import os
from typing import Any

import httpx

FIELDS = ["hashString", "name", "percentDone", "status", "downloadDir", "labels", "totalSize", "addedDate", "error",
          "errorString", "rateDownload", "peersSendingToUs", "peersConnected"]
# Transmission status: 0 stopped, 1 check queued, 2 checking, 3 download queued, 4 downloading, 5 seed queued, 6 seeding
STATES = {1: "checkingDL", 2: "checkingDL", 3: "queuedDL", 4: "downloading", 5: "queuedUP", 6: "uploading"}


class TransmissionError(Exception):
    pass


class Transmission:
    def __init__(self, base_url: str, user: str = "", password: str = "",
                 transport: httpx.AsyncBaseTransport | None = None):
        url = (base_url or "").rstrip("/")
        if url and not url.endswith("/rpc"):
            url += "/transmission/rpc"
        self.base_url = url
        self.enabled = bool(url)
        auth = httpx.BasicAuth(user, password) if user or password else None
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0), transport=transport, auth=auth)
        self._session = ""
        self._lock = asyncio.Lock()

    async def call(self, method: str, **args) -> dict:
        if not self.enabled:
            raise TransmissionError("Transmission is not configured")
        for _ in range(2):
            try:
                r = await self._client.post(self.base_url, json={"method": method, "arguments": args},
                                            headers={"X-Transmission-Session-Id": self._session})
            except httpx.HTTPError as e:
                raise TransmissionError(f"Transmission unreachable: {str(e) or type(e).__name__}") from e
            if r.status_code == 409:                   # a new session id: send it back
                self._session = r.headers.get("X-Transmission-Session-Id", "")
                continue
            if r.status_code == 401:
                raise TransmissionError("Transmission rejected the user name / password")
            if r.status_code >= 400:
                raise TransmissionError(f"Transmission {method} -> {r.status_code}")
            d = r.json()
            if d.get("result") != "success":
                raise TransmissionError(f"Transmission {method}: {d.get('result')}")
            return d.get("arguments") or {}
        raise TransmissionError("Transmission kept asking for a new session id")

    async def _get(self, h: str, fields: list[str]) -> dict:
        got = (await self.call("torrent-get", ids=[h.lower()], fields=fields)).get("torrents") or []
        return got[0] if got else {}

    # ---------------------------------------------------------------- answering like the qBittorrent client
    @staticmethod
    def _torrent(s: dict) -> dict:
        progress = float(s.get("percentDone") or 0)
        st = int(s.get("status") or 0)
        state = "error" if s.get("error") else STATES.get(st, "pausedUP" if progress >= 1 else "pausedDL")
        save, name = s.get("downloadDir") or "", s.get("name") or ""
        labels = s.get("labels") or []
        return {"hash": (s.get("hashString") or "").lower(), "name": name, "progress": progress, "state": state,
                "save_path": save, "content_path": os.path.join(save, name) if save else "",
                "category": labels[0] if labels else "", "added_on": float(s.get("addedDate") or 0),
                "size": s.get("totalSize") or 0, "dlspeed": int(s.get("rateDownload") or 0),
                "num_seeds": int(s.get("peersSendingToUs") or 0), "num_leechs": int(s.get("peersConnected") or 0)}

    async def add(self, kind: str, payload: Any, label: str | None = None) -> str | None:
        """Add a release ("magnet", uri) or ("file", bytes) to Transmission's default download folder; its hash."""
        args = {"filename": payload} if kind == "magnet" else {"metainfo": base64.b64encode(payload).decode()}
        got = await self.call("torrent-add", **args)
        t = got.get("torrent-added") or got.get("torrent-duplicate") or {}
        h = (t.get("hashString") or "").lower() or None
        if h and label:
            try:
                await self.call("torrent-set", ids=[h], labels=[label])     # Transmission 3+
            except TransmissionError:
                pass
        return h

    async def all(self, category: str | None = None) -> list[dict]:
        got = (await self.call("torrent-get", fields=FIELDS)).get("torrents") or []
        out = [self._torrent(s) for s in got]
        # a torrent without a label counts (labels are optional in Transmission)
        return [t for t in out if not category or not t["category"] or t["category"] == category]

    async def torrent(self, h: str) -> dict | None:
        s = await self._get(h, FIELDS)
        return self._torrent(s) if s else None

    async def files(self, h: str) -> list[dict]:
        s = await self._get(h, ["files", "fileStats"])
        stats = s.get("fileStats") or []
        out = []
        for i, f in enumerate(s.get("files") or []):
            st = stats[i] if i < len(stats) else {}
            out.append({"index": i, "name": f.get("name") or "", "size": int(f.get("length") or 0),
                        "priority": (1 if st.get("wanted", True) else 0)})
        return out

    async def properties(self, h: str) -> dict:
        s = await self._get(h, ["pieceSize"])
        return {"piece_size": int(s.get("pieceSize") or 0)}

    async def piece_states(self, h: str, max_age: float = 0.75) -> list[int]:
        """Like qBittorrent's: 2 = downloaded, 0 = not yet (Transmission's bitfield of pieces it has)."""
        s = await self._get(h, ["pieces", "pieceCount"])
        bits = base64.b64decode(s.get("pieces") or "")
        n = int(s.get("pieceCount") or 0)
        return [2 if bits[i >> 3] & (0x80 >> (i & 7)) else 0 for i in range(min(n, len(bits) * 8))]

    async def ensure_streaming_mode(self, h: str, file_index: int | None = None) -> None:
        """In playback order (Transmission 4.1+; older ones download as they like) and started."""
        for key in ("sequential_download", "sequentialDownload"):
            try:
                await self.call("torrent-set", ids=[h.lower()], **{key: True})
            except TransmissionError:
                pass
        t = await self.torrent(h)
        if t and t["state"] in ("pausedDL", "pausedUP") and t["progress"] < 1:
            await self.call("torrent-start", ids=[h.lower()])

    async def no_seeding(self, h: str) -> None:
        """Never shared: stops at ratio 0 when complete."""
        await self.call("torrent-set", ids=[h.lower()], seedRatioLimit=0.0, seedRatioMode=1,
                        seedIdleLimit=1, seedIdleMode=1)

    async def stop(self, h: str) -> None:
        await self.call("torrent-stop", ids=[h.lower()])

    async def delete(self, h: str, files: bool = True) -> None:
        await self.call("torrent-remove", ids=[h.lower()], **{"delete-local-data": bool(files)})

    async def version(self) -> str:
        return str((await self.call("session-get", fields=["version"])).get("version") or "")
