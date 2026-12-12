"""Live TV from a Tvheadend server: channels, what's on now/next, schedules, and the streams.

Tvheadend's HTTP API (port 9981 by default) is used with the username/password from the setup page.
Tvheadend asks for Digest login by default (or Basic, depending on its "Authentication type" setting);
both are handled. The TV never sees the password: streams and logos go through the bridge.
"""
from __future__ import annotations

import time

import httpx


class TvhError(Exception):
    pass


class Tvheadend:
    def __init__(self, url: str, user: str = "", password: str = "", profile: str = "pass",
                 transport: httpx.AsyncBaseTransport | None = None, fallback: str = ""):
        self.url = (url or "").rstrip("/")
        self.enabled = bool(self.url)
        self.profile = (profile or "pass").strip() or "pass"
        # Profile used when the TV can't decode a channel (e.g. SD MPEG-2 on a Raspberry Pi): "" = pick automatically
        # from Tvheadend's profiles, "off" = never, or a profile name.
        self.fallback_pref = (fallback or "").strip()
        self._user, self._pass = user or "", password or ""
        self._auth: httpx.Auth | None = None
        self._transport = transport
        self._client = httpx.AsyncClient(base_url=self.url or "http://invalid", transport=transport,
                                         timeout=httpx.Timeout(15.0, connect=5.0), follow_redirects=True)
        self._channels: tuple[float, list[dict]] | None = None

    # ----------------------------------------------------------------- login

    async def _pick_auth(self, r: httpx.Response) -> httpx.Auth | None:
        """Choose Digest or Basic from the server's challenge (Tvheadend supports both)."""
        if not self._user:
            return None
        challenge = r.headers.get("www-authenticate", "").lower()
        if challenge.startswith("basic"):
            return httpx.BasicAuth(self._user, self._pass)
        return httpx.DigestAuth(self._user, self._pass)

    async def _get(self, path: str, **params) -> httpx.Response:
        if not self.enabled:
            raise TvhError("Tvheadend is not configured")
        try:
            r = await self._client.get(path, params=params, auth=self._auth)
            if r.status_code == 401 and self._user:
                self._auth = await self._pick_auth(r)
                r = await self._client.get(path, params=params, auth=self._auth)
        except httpx.HTTPError as e:
            raise TvhError(f"Tvheadend unreachable: {e}") from e
        if r.status_code == 401:
            raise TvhError("Tvheadend refused the username/password (or the user has no access)")
        if r.status_code >= 400:
            raise TvhError(f"Tvheadend {path} -> HTTP {r.status_code}")
        return r

    async def _json(self, path: str, **params) -> dict:
        return (await self._get(path, **params)).json()

    async def server_info(self) -> dict:
        return await self._json("/api/serverinfo")

    # ----------------------------------------------------------------- channels & guide

    async def channels(self, ttl: float = 300) -> list[dict]:
        """Enabled channels sorted by number: [{id, number, name, icon}] (icon = Tvheadend path, e.g. imagecache/12)."""
        if self._channels and time.time() - self._channels[0] < ttl:
            return self._channels[1]
        data = await self._json("/api/channel/grid", start=0, limit=100000)
        out = []
        for c in data.get("entries", []):
            if c.get("enabled") is False:
                continue
            num = c.get("number")
            out.append({
                "id": c.get("uuid"),
                "number": num if isinstance(num, (int, float)) and num > 0 else None,
                "name": c.get("name") or "",
                "icon": c.get("icon_public_url") or None,
                "tags": [t for t in (c.get("tags") or []) if isinstance(t, str)],
            })
        out.sort(key=lambda c: (c["number"] is None, c["number"] or 0, c["name"].lower()))
        self._channels = (time.time(), out)
        return out

    async def tags(self) -> dict[str, str]:
        """Channel groups set in Tvheadend (channel tags): {uuid: name}. Used for the box's channel groups."""
        try:
            data = await self._json("/api/channeltag/list")
        except TvhError:
            return {}
        return {e["key"]: e["val"] for e in data.get("entries", []) if e.get("key") and e.get("val")}

    # ETSI EN 300 468 content nibbles (what Tvheadend puts in "genre") -> the box's kinds and colours.
    KINDS = {0x1: "film", 0x2: "news", 0x3: "show", 0x4: "sport", 0x5: "kids", 0x6: "music", 0x7: "arts", 0x8: "news",
             0x9: "docs", 0xA: "show"}

    @classmethod
    def _kind(cls, genre) -> str | None:
        for g in genre or []:
            if isinstance(g, int) and g > 0:
                return cls.KINDS.get(g >> 4)
        return None

    @classmethod
    def _event(cls, e: dict) -> dict:
        out = {
            "title": e.get("title") or "",
            "subtitle": e.get("subtitle") or "",
            "description": e.get("description") or e.get("summary") or "",
            "start": int(e.get("start") or 0),
            "stop": int(e.get("stop") or 0),
        }
        if e.get("eventId"):
            out["id"] = e["eventId"]
        kind = cls._kind(e.get("genre"))
        if kind:
            out["kind"] = kind
        if e.get("dvrUuid"):
            out["dvr"] = {"id": e["dvrUuid"], "state": e.get("dvrState") or "scheduled"}
        if e.get("serieslinkUri") or e.get("serieslinkId"):
            out["series"] = True
        return out

    # ----------------------------------------------------------------- recordings (Tvheadend's DVR)
    async def record(self, event_id: int, every: bool = False) -> dict:
        """Record one programme, or every time it's on (Tvheadend autorec from the programme's series link / title).
        Recordings are made and kept by Tvheadend in its own recording folder; nothing is ever deleted from here."""
        path = "/api/dvr/autorec/create_by_series" if every else "/api/dvr/entry/create_by_event"
        r = await self._json(path, event_id=int(event_id), config_uuid="")
        return {"ok": True, "uuid": (r or {}).get("uuid")}

    async def cancel(self, dvr_uuid: str) -> dict:
        """Stop a scheduled recording (Tvheadend "cancel": a finished recording and its file are kept)."""
        await self._json("/api/dvr/entry/cancel", uuid=dvr_uuid)
        return {"ok": True}

    async def now_next(self) -> dict[str, dict]:
        """{channel id: {"now": event|None, "next": event|None}} for all channels (two API calls)."""
        now_data = await self._json("/api/epg/events/grid", mode="now", start=0, limit=100000)
        out: dict[str, dict] = {}
        for e in now_data.get("entries", []):
            out.setdefault(e.get("channelUuid"), {})["now"] = self._event(e)
        # "Next": the earliest event starting after now, per channel.
        t = int(time.time())
        upcoming = await self._json("/api/epg/events/grid", start=0, limit=100000, sort="start", dir="ASC",
                                    filter='[{"field":"start","type":"numeric","value":%d,"comparison":"gt"}]' % t)
        for e in upcoming.get("entries", []):
            rec = out.setdefault(e.get("channelUuid"), {})
            ev = self._event(e)
            if ev["start"] > t and ("next" not in rec or ev["start"] < rec["next"]["start"]):
                rec["next"] = ev
        return out

    async def schedule(self, channel_id: str, hours: int = 24) -> list[dict]:
        """This channel's programmes from now on (up to `hours`), in order."""
        data = await self._json("/api/epg/events/grid", channel=channel_id, start=0, limit=200, sort="start", dir="ASC")
        t = time.time()
        until = t + hours * 3600
        out = [self._event(e) for e in data.get("entries", [])]
        return sorted([e for e in out if e["stop"] > t and e["start"] < until], key=lambda e: e["start"])

    async def profiles(self) -> list[str]:
        """Names of Tvheadend's stream profiles (api/profile/list)."""
        data = await self._json("/api/profile/list")
        return [e.get("val") for e in data.get("entries", []) if e.get("val")]

    async def fallback_profile(self) -> str | None:
        """A transcoding profile for channels the TV can't decode (None when there is none / it's switched off)."""
        if self.fallback_pref.lower() == "off":
            return None
        names = await self.profiles()
        if self.fallback_pref:
            return self.fallback_pref if self.fallback_pref in names else None
        plain = {"pass", "htsp", "matroska", "audio", "default", self.profile}
        transcoding = [n for n in names if n.lower() not in plain]
        # Prefer an H.264 one (every TV decodes it), then any other transcoding profile.
        return next((n for n in transcoding if "264" in n.lower()), transcoding[0] if transcoding else None)

    # ----------------------------------------------------------------- streams & logos

    def stream_request(self, channel_id: str, profile: str | None = None) -> tuple[str, dict]:
        return f"/stream/channel/{channel_id}", {"profile": profile or self.profile}

    async def open_stream(self, path: str, params: dict) -> httpx.Response:
        """Start a streaming GET (caller must close it). Authenticates like the API calls."""
        if not self.enabled:
            raise TvhError("Tvheadend is not configured")
        client = httpx.AsyncClient(base_url=self.url, transport=self._transport,
                                   timeout=httpx.Timeout(None, connect=8.0), follow_redirects=True)
        req = client.build_request("GET", path, params=params)
        r = await client.send(req, auth=self._auth, stream=True)
        if r.status_code == 401 and self._user:
            await r.aclose()
            self._auth = await self._pick_auth(r)
            r = await client.send(client.build_request("GET", path, params=params), auth=self._auth, stream=True)
        if r.status_code >= 400:
            await r.aclose()
            await client.aclose()
            raise TvhError(f"Tvheadend refused the stream (HTTP {r.status_code})")
        r.extensions["streaminc_client"] = client  # closed together with the response
        return r

    async def logo(self, path: str) -> tuple[bytes, str]:
        r = await self._get("/" + path.lstrip("/"))
        return r.content, r.headers.get("content-type", "image/png")
