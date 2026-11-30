"""Music requests (optional part of the Music add-on): sent to aurral with its API key; aurral downloads them with
the sources set up in aurral. Ideas taken from SoulSync (MIT): catalog search, one-click album requests, following an
artist for new releases, a requests list with an honest status, synced lyrics from LRCLIB. Nothing is ever deleted.
"""
from __future__ import annotations

import asyncio
from urllib.parse import quote

import httpx

from .arr import ArrError


# --------------------------------------------------------------------------- LRCLIB (free synced lyrics)

def parse_lrc(text: str) -> list[dict]:
    """'[01:02.50] words' lines → [{"start": ms, "text": "words"}] (sorted)."""
    import re
    out = []
    for line in (text or "").splitlines():
        stamps = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", line)
        words = re.sub(r"\[[^\]]*\]", "", line).strip()
        for m, s in stamps:
            out.append({"start": int((int(m) * 60 + float(s)) * 1000), "text": words})
    return sorted(out, key=lambda x: x["start"])


async def lrclib(artist: str, title: str, album: str = "", duration: int | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> dict:
    """Synced (or plain) lyrics from lrclib.net, a free public lyrics database. {} when not found."""
    if not artist or not title:
        return {}
    params = {"artist_name": artist, "track_name": title}
    if album:
        params["album_name"] = album
    if duration:
        params["duration"] = str(int(duration))
    try:
        async with httpx.AsyncClient(timeout=8.0, transport=transport,
                                     headers={"User-Agent": "Streaminc (self-hosted media app)"}) as c:
            r = await c.get("https://lrclib.net/api/get", params=params)
            if r.status_code == 404 and "album_name" in params:  # the album name often differs: try without it
                params.pop("album_name")
                r = await c.get("https://lrclib.net/api/get", params=params)
    except httpx.HTTPError:
        return {}
    if r.status_code != 200:
        return {}
    d = r.json()
    if d.get("syncedLyrics"):
        return {"synced": True, "lines": parse_lrc(d["syncedLyrics"]), "source": "LRCLIB"}
    if d.get("plainLyrics"):
        return {"synced": False, "lines": [{"start": None, "text": t} for t in d["plainLyrics"].splitlines()],
                "source": "LRCLIB"}
    return {}


# --------------------------------------------------------------------------- aurral (its own JSON API + API key)

class AurralRequests:
    """Music requests sent to aurral itself (it downloads with the sources set up in aurral). Uses aurral's JSON API with a personal API key (Settings → Profile → API access) in X-Api-Key;
    the admin key is refused by aurral for requests made on a user's behalf."""

    def __init__(self, url: str, key: str, transport: httpx.AsyncBaseTransport | None = None):
        self.url = (url or "").rstrip("/")
        self.key = (key or "").strip()
        self.enabled = bool(self.url and self.key)
        self.backend = "aurral"
        self._transport = transport
        self._client = httpx.AsyncClient(base_url=self.url or "http://invalid", transport=transport,
                                         timeout=httpx.Timeout(30.0, connect=5.0), headers={"X-Api-Key": self.key})
        self._names: dict[str, str] = {}  # artist mbid -> name, from recent searches

    async def _req(self, method: str, path: str, **kw):
        try:
            r = await self._client.request(method, path, **kw)
        except httpx.HTTPError as e:
            raise ArrError(f"aurral unreachable: {e}") from e
        if r.status_code in (401, 403):
            raise ArrError("aurral refused the API key (use your personal key: Settings → Profile → API access)")
        if r.status_code >= 400:
            try:
                msg = r.json().get("error") or r.text[:200]
            except ValueError:
                msg = r.text[:200]
            raise ArrError(f"aurral: {msg}")
        return r.json() if r.content else {}

    def image(self, url: str | None) -> str | None:
        """aurral serves some pictures itself (behind its login): relay those through the bridge."""
        if not url:
            return None
        if url.startswith("/"):
            return "/music/aurral" + url
        return url

    async def status(self) -> dict:
        h = await self._req("GET", "/api/health")
        return {"version": h.get("appVersion") or h.get("version") or ""}

    def _album(self, a: dict, status: dict | None = None) -> dict:
        st = status or {}
        counts = st.get("counts") or {}
        total, have = counts.get("total") or 0, counts.get("available") or 0
        return {
            "foreignAlbumId": a.get("id") or a.get("mbid"),
            "title": a.get("title") or a.get("albumName") or "",
            "artist": a.get("artistName") or "",
            "foreignArtistId": a.get("artistMbid") or a.get("artistId"),
            "year": (a.get("releaseDate") or "")[:4] or None,
            "type": a.get("primaryType") or a.get("type") or "",
            "cover": self.image(a.get("coverUrl")),
            "inLibrary": bool(a.get("inLibrary")) or st.get("status") == "complete",
            "monitored": False,
            "tracks": total,
            "tracksOnDisk": have,
            "complete": st.get("status") == "complete",
        }

    async def search(self, term: str) -> dict:
        arts = await self._req("GET", "/api/search", params={"q": term, "scope": "artist", "limit": 12})
        albs = await self._req("GET", "/api/search", params={"q": term, "scope": "album", "limit": 30})
        artists = []
        for a in arts.get("items", []):
            self._names[a.get("id")] = a.get("name") or ""
            artists.append({"foreignArtistId": a.get("id"), "name": a.get("name") or "",
                            "overview": a.get("disambiguation") or ", ".join(a.get("genres") or [])[:200],
                            "image": self.image(a.get("image") or a.get("imageUrl")), "following": bool(a.get("inLibrary"))})
        return {"artists": artists, "albums": [self._album(a) for a in albs.get("items", [])]}

    async def artist_albums(self, mbid: str) -> dict:
        name = self._names.get(mbid, "")
        following = False
        try:
            info = await self._req("GET", f"/api/library/artists/{mbid}")
            name = info.get("artistName") or info.get("name") or name
            mon = await self._req("GET", f"/api/library/artists/{mbid}/monitoring")
            following = bool((mon.get("monitoring") or mon).get("monitored"))
        except ArrError:
            pass  # not in aurral's library yet
        albs = await self._req("GET", "/api/search", params={"q": name, "scope": "album", "limit": 60}) if name else {}
        albums = [self._album(a) for a in albs.get("items", []) if a.get("artistMbid") == mbid]
        albums.sort(key=lambda c: (c["type"] != "Album", -(int(c["year"]) if c["year"] else 0)))
        return {"artist": {"foreignArtistId": mbid, "name": name, "overview": "", "image": None, "following": following},
                "albums": albums}

    async def request_album(self, album_mbid: str, title: str = "", artist: str = "", artist_mbid: str = "") -> dict:
        if not (title and artist and artist_mbid):
            raise ArrError("aurral needs the album title, artist and artist id (request it from search)")
        r = await self._req("POST", "/api/library/albums/request",
                            json={"albumMbid": album_mbid, "albumName": title, "artistMbid": artist_mbid, "artistName": artist})
        st = r.get("albumStatus") or {}
        state = {"complete": "already", "downloading": "downloading", "queued": "searching"}.get(st.get("status"), "searching")
        if st.get("recovery", {}) and st.get("status") in ("blocked", "failed"):
            raise ArrError(st["recovery"].get("message") or "aurral couldn't queue it")
        return {"state": state, "libraryId": (r.get("album") or {}).get("id")}

    async def follow_artist(self, mbid: str) -> dict:
        # New releases only: catalog "none" + newReleases on (aurral rejects rules that take nothing).
        await self._req("PUT", f"/api/library/artists/{mbid}", json={"monitoring": {
            "monitored": True, "useDefault": False, "rules": {"catalog": "none", "newReleases": True}}})
        return {"state": "following"}

    async def album_status(self, album_mbid: str, library_id=None) -> dict:
        if library_id is None:
            return {"state": "wanted", "status": "Requested in aurral", "progress": 0.0}
        st = await self._req("GET", f"/api/library/albums/{library_id}/status")
        c = st.get("counts") or {}
        total, have = c.get("total") or 0, c.get("available") or 0
        s = st.get("status")
        if s == "complete":
            return {"state": "ready", "status": f"All {total} tracks ready", "progress": 1.0}
        if s in ("downloading", "partial"):
            return {"state": "downloading", "status": f"{have} of {total} tracks", "progress": have / total if total else 0.0}
        if s == "queued":
            return {"state": "wanted", "status": "Queued in aurral", "progress": 0.0}
        msg = (st.get("recovery") or {}).get("message")
        return {"state": "wanted", "status": msg or {"missing": "Waiting for a release", "failed": "Download failed",
                                                     "blocked": "Needs attention in aurral",
                                                     "cancelled": "Cancelled"}.get(s, s or "Requested"), "progress": 0.0}

    async def relay(self, path: str, params: dict | None = None) -> httpx.Response:
        return await self._client.get(path, params=params)

    # ----------------------------------------------------------------- Discover (aurral's "For you" page)

    def audio(self, url: str | None) -> str | None:
        """Song audio aurral serves (library stream, Deezer preview): relayed by the bridge; outside links stay as is."""
        if not url:
            return None
        if url.startswith("/api/"):
            return "/music/aurral-audio" + url
        if url.startswith("/library/"):  # aurral's queue tracks give stream paths without the /api prefix
            return "/music/aurral-audio/api" + url
        return url if url.startswith("http") else None

    async def open(self, path: str, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        """Streaming GET of aurral audio (caller closes it and the client in extensions). Redirects are not followed:
        a preview that points to Deezer is handed to the TV as a redirect, so the key never leaves the bridge."""
        client = httpx.AsyncClient(base_url=self.url, transport=self._transport, follow_redirects=False,
                                   timeout=httpx.Timeout(None, connect=8.0), headers={"X-Api-Key": self.key})
        r = await client.send(client.build_request("GET", path, params=params, headers=headers or {}), stream=True)
        r.extensions["streaminc_client"] = client
        return r

    @staticmethod
    def _pl_id(provider: str, pid: str) -> str:
        return f"{provider}:{pid}"

    def _playlist_card(self, p: dict) -> dict:
        return {"id": self._pl_id(p.get("provider") or "deezer", str(p.get("id"))), "name": p.get("name") or "",
                "subtitle": f"{p['trackCount']} tracks" if p.get("trackCount") else (p.get("curator") or ""),
                "cover": self.image(p.get("artworkUrl"))}

    def _artist_card(self, a: dict, subtitle: str = "") -> dict | None:
        mbid = a.get("id") or a.get("mbid")
        name = a.get("name") or a.get("artistName") or ""
        if not name:
            return None
        if mbid:
            self._names[mbid] = name
        tags = a.get("tags") or []
        return {"id": mbid, "name": name, "subtitle": subtitle or (tags[0] if tags else ""),
                "image": self.image(a.get("image") or a.get("imageUrl"))}

    def _release(self, r: dict) -> dict:
        album = self._album({**r, "id": r.get("mbid") or r.get("id"), "title": r.get("title") or r.get("albumName"),
                             "artistMbid": r.get("artistMbid") or r.get("foreignArtistId") or r.get("artistId")})
        album["releaseDate"] = r.get("releaseDate") or ""
        album["inLibrary"] = bool(r.get("available"))
        return album

    @staticmethod
    def _genre_rows(recs: list[dict], genres: list, skip: int, limit: int = 12) -> list[dict]:
        """aurral's "Because you like <genre>" rows, built the way its Discover page builds them."""
        used = {a.get("id") for a in recs[:skip] if a.get("id")}
        pool = recs[skip:]
        rows = []
        for g in genres:
            genre = str(g.get("name") if isinstance(g, dict) else g or "")
            if not genre or len(rows) >= 8:
                continue
            match = [a for a in pool if a.get("id") not in used
                     and any(genre.lower() in str(t).lower() for t in (a.get("matchedTags") or a.get("tags") or []))]
            if len(match) < 4:
                continue
            match.sort(key=lambda a: (-(a.get("scoreTotal") or a.get("score") or 0), str(a.get("name") or "")))
            pick = match[:limit]
            used.update(a.get("id") for a in pick)
            rows.append({"genre": genre, "artists": pick})
        return rows

    async def discover(self) -> dict:
        """Everything on aurral's Discover page, each part optional (a part aurral can't give is just left out)."""
        async def get(path: str, **params):
            try:
                return await self._req("GET", path, params=params or None)
            except (ArrError, ValueError):
                return None
        made, shelf, releases, news, disc, trending = await asyncio.gather(
            get("/api/discover/playlists/made-for-you"), get("/api/discover/playlists", scope="featured"),
            get("/api/library/recent-releases"), get("/api/news", limit=12, mode="top"),
            get("/api/discover"), get("/api/discover/trending"))
        out: dict = {"enabled": True}
        if made:
            disc_pl, mixes = made.get("discovery") or [], made.get("mixes") or []
            out["madeForYou"] = [self._playlist_card(p) for p in disc_pl + mixes]
        if shelf:
            pls = shelf.get("forYou") or next((c.get("playlists") for c in shelf.get("categories") or [] if c.get("playlists")), [])
            out["playlists"] = [self._playlist_card(p) for p in pls]
        if isinstance(releases, list):
            out["releases"] = [self._release(r) for r in releases]
        if news:
            out["news"] = [{"title": a.get("title") or "", "description": a.get("description") or "",
                            "source": a.get("source") or "", "publishedAt": a.get("publishedAt") or "",
                            "image": self.image(a.get("imageUrl"))} for a in news.get("articles") or []]
        if disc:
            recs = disc.get("recommendations") or []
            out["recommended"] = [c for c in (self._artist_card(a) for a in recs[:12]) if c]
            out["genres"] = [{"title": f"Because you like {r['genre']}",
                              "artists": [c for c in (self._artist_card(a) for a in r["artists"]) if c]}
                             for r in self._genre_rows(recs, disc.get("topGenres") or [], 12)]
        if trending and trending.get("artists"):
            out["trending"] = [c for c in (self._artist_card(a) for a in trending["artists"][:20]) if c]
        return out

    def _track(self, t: dict, n: int) -> dict:
        owned = t.get("owned") or None
        full = self.audio(owned.get("streamPath")) if owned else None
        preview = None if full else self.audio(t.get("preview_url"))
        dur = (owned or {}).get("durationMs") or t.get("durationMs")
        return {"id": f"aurral:{(owned or {}).get('id') or n}", "title": t.get("trackName") or (owned or {}).get("title") or "",
                "artist": t.get("artistName") or (owned or {}).get("artist") or "",
                "album": t.get("albumName") or (owned or {}).get("album") or "",
                "duration": int(dur / 1000) if dur else (30 if preview else None),
                "cover": self.image((owned or {}).get("artworkUrl") or t.get("artworkUrl")),
                "stream": full or preview, "preview": bool(preview), "owned": bool(full)}

    @staticmethod
    def _split(pl_id: str) -> tuple[str, str]:
        provider, _, pid = pl_id.partition(":")
        if provider not in ("deezer", "mix", "discovery", "community") or not pid or "/" in pid or ".." in pid:
            raise ArrError("Unknown playlist")
        return provider, quote(pid, safe="")

    async def playlist(self, pl_id: str) -> dict:
        provider, pid = self._split(pl_id)
        p = await self._req("GET", f"/api/discover/playlists/{provider}/{pid}")
        tracks = [self._track(t, i) for i, t in enumerate(p.get("tracks") or [])]
        return {"id": pl_id, "name": p.get("name") or "", "description": p.get("description") or "",
                "curator": p.get("curator") or "", "cover": self.image(p.get("artworkUrl")),
                "songs": [t for t in tracks if t["stream"]], "total": len(tracks),
                "owned": sum(1 for t in tracks if t["owned"]), "saved": bool(p.get("libraryPlaylistId"))}

    async def save_playlist(self, pl_id: str) -> dict:
        """"Get playlist": aurral adds it to its library and downloads the songs it doesn't have yet."""
        provider, pid = self._split(pl_id)
        await self._req("POST", f"/api/discover/playlists/{provider}/{pid}/library")
        return {"state": "saved"}
