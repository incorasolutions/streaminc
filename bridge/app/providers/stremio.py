"""Any Stremio subtitle add-on (OpenSubtitles v3, Subs.ro add-on, …), configured on the setup page."""
from __future__ import annotations

import re
from urllib.parse import quote

from .base import Found, Provider, Query


class StremioAddon(Provider):
    def __init__(self, http, base: str):
        super().__init__(http)
        self.base = base
        self.name = re.sub(r"^https?://", "", base).split("/")[0]
        self._named = False

    async def _load_name(self) -> None:
        if self._named:
            return
        self._named = True
        try:
            r = await self.http.get(self.base + "/manifest.json")
            self.name = r.json().get("name") or self.name
        except Exception:  # noqa: BLE001
            pass

    async def search(self, q: Query) -> list[Found]:
        await self._load_name()
        vid = q.imdb_id if q.kind == "movie" else f"{q.imdb_id}:{q.season}:{q.episode}"
        extra = [f"filename={quote(q.filename)}"] if q.filename else []
        if q.size:
            extra.append(f"videoSize={q.size}")
        if q.hash:
            extra.append(f"videoHash={q.hash}")
        urls = [f"{self.base}/subtitles/{q.kind}/{quote(vid)}" + (f"/{'&'.join(extra)}" if extra else "") + ".json"]
        if extra:
            urls.append(f"{self.base}/subtitles/{q.kind}/{quote(vid)}.json")
        for u in urls:
            try:
                r = await self.http.get(u)
                subs = r.json().get("subtitles") or [] if r.status_code == 200 else []
            except Exception:  # noqa: BLE001
                continue
            if subs:
                return [Found(
                    url=s["url"], lang=s.get("lang", ""),
                    label=s.get("subtitleFileName") or s.get("movieReleaseName") or s.get("releaseGroup") or "",
                    # OpenSubtitles marks a fingerprint match ("m": "h" / moviehash_match): made for this exact file
                    extra={"hash": True} if s.get("m") == "h" or s.get("moviehash_match") else {},
                ) for s in subs if s.get("url")]
        return []
