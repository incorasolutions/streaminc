"""Music add-on: any Subsonic-compatible server (aurral, Navidrome, Gonic, Airsonic…).

Optional: off until a server is entered on the setup page. Login uses the Subsonic salted token (the password itself
is never sent); streams and cover art go through the bridge, so the TV never needs the music server's password.
"""
from __future__ import annotations

import hashlib
import secrets

import httpx

API_VERSION = "1.16.1"   # aurral accepts up to 1.16; every Subsonic server accepts 1.16.1
CLIENT = "streaminc"


class SubsonicError(Exception):
    pass


def _cover(cover_id: str | None, size: int = 300) -> str | None:
    return f"/music/cover/{cover_id}?size={size}" if cover_id else None


def album_card(a: dict) -> dict:
    return {
        "id": str(a.get("id")),
        "name": a.get("name") or a.get("album") or a.get("title") or "",
        "artist": a.get("artist") or "",
        "artistId": str(a["artistId"]) if a.get("artistId") is not None else None,
        "year": a.get("year"),
        "songCount": a.get("songCount"),
        "duration": a.get("duration"),
        "cover": _cover(a.get("coverArt")),
    }


def song_card(s: dict) -> dict:
    return {
        "id": str(s.get("id")),
        "title": s.get("title") or "",
        "artist": s.get("artist") or "",
        "album": s.get("album") or "",
        "albumId": str(s["albumId"]) if s.get("albumId") is not None else None,
        "track": s.get("track"),
        "duration": s.get("duration"),
        "cover": _cover(s.get("coverArt")),
    }


def artist_card(a: dict) -> dict:
    return {
        "id": str(a.get("id")),
        "name": a.get("name") or "",
        "albumCount": a.get("albumCount"),
        "cover": _cover(a.get("coverArt")),
    }


class Subsonic:
    def __init__(self, url: str, user: str = "", password: str = "", transport: httpx.AsyncBaseTransport | None = None):
        self.url = (url or "").rstrip("/")
        self.enabled = bool(self.url and user)
        self._user, self._pass = user or "", password or ""
        self._transport = transport
        self._client = httpx.AsyncClient(base_url=self.url or "http://invalid", transport=transport,
                                         timeout=httpx.Timeout(20.0, connect=5.0), follow_redirects=True)

    def auth_params(self) -> dict:
        salt = secrets.token_hex(6)
        token = hashlib.md5((self._pass + salt).encode()).hexdigest()  # noqa: S324 - the Subsonic protocol's scheme
        return {"u": self._user, "t": token, "s": salt, "v": API_VERSION, "c": CLIENT, "f": "json"}

    async def call(self, method: str, **params) -> dict:
        if not self.enabled:
            raise SubsonicError("Music server is not configured")
        query = {**self.auth_params(), **{k: v for k, v in params.items() if v is not None}}
        try:
            r = await self._client.get(f"/rest/{method}.view", params=query)
        except httpx.HTTPError as e:
            raise SubsonicError(f"Music server unreachable: {e}") from e
        if r.status_code >= 400:
            raise SubsonicError(f"Music server {method} -> HTTP {r.status_code}")
        try:
            body = r.json()["subsonic-response"]
        except (ValueError, KeyError) as e:
            raise SubsonicError("Not a Subsonic server (check the address)") from e
        if body.get("status") != "ok":
            err = body.get("error") or {}
            msg = err.get("message") or "error"
            if err.get("code") in (40, 41):
                msg = "Wrong username or password for the music server"
            raise SubsonicError(msg)
        return body

    async def ping(self) -> dict:
        b = await self.call("ping")
        return {"server": b.get("type") or "Subsonic", "version": b.get("serverVersion") or b.get("version")}

    async def album_list(self, kind: str, size: int = 24) -> list[dict]:
        b = await self.call("getAlbumList2", type=kind, size=size)
        return [album_card(a) for a in (b.get("albumList2") or {}).get("album", [])]

    async def playlists(self) -> list[dict]:
        b = await self.call("getPlaylists")
        out = []
        for p in (b.get("playlists") or {}).get("playlist", []):
            out.append({"id": str(p.get("id")), "name": p.get("name") or "", "songCount": p.get("songCount"),
                        "duration": p.get("duration"), "cover": _cover(p.get("coverArt"))})
        return out

    async def artists(self) -> list[dict]:
        b = await self.call("getArtists")
        out = []
        for idx in (b.get("artists") or {}).get("index", []):
            out += [artist_card(a) for a in idx.get("artist", [])]
        return out

    async def artist(self, artist_id: str) -> dict:
        a = (await self.call("getArtist", id=artist_id)).get("artist") or {}
        albums = sorted((album_card(x) for x in a.get("album", [])), key=lambda x: -(x.get("year") or 0))
        return {**artist_card(a), "albums": albums}

    async def album(self, album_id: str) -> dict:
        a = (await self.call("getAlbum", id=album_id)).get("album") or {}
        return {**album_card(a), "songs": [song_card(s) for s in a.get("song", [])]}

    async def playlist(self, playlist_id: str) -> dict:
        p = (await self.call("getPlaylist", id=playlist_id)).get("playlist") or {}
        return {"id": str(p.get("id")), "name": p.get("name") or "", "cover": _cover(p.get("coverArt")),
                "songs": [song_card(s) for s in p.get("entry", [])]}

    async def search(self, q: str) -> dict:
        r = (await self.call("search3", query=q, artistCount=20, albumCount=30, songCount=50)).get("searchResult3") or {}
        return {"artists": [artist_card(a) for a in r.get("artist", [])],
                "albums": [album_card(a) for a in r.get("album", [])],
                "songs": [song_card(s) for s in r.get("song", [])]}

    async def song(self, song_id: str) -> dict:
        return song_card((await self.call("getSong", id=song_id)).get("song") or {})

    async def random_songs(self, size: int = 50) -> list[dict]:
        b = await self.call("getRandomSongs", size=size)
        return [song_card(s) for s in (b.get("randomSongs") or {}).get("song", [])]

    async def lyrics(self, song_id: str) -> dict:
        """Synced lyrics when the server has them (OpenSubsonic), else plain lines; {} when none."""
        try:
            b = await self.call("getLyricsBySongId", id=song_id)
        except SubsonicError:
            return {}
        sets = (b.get("lyricsList") or {}).get("structuredLyrics") or []
        if not sets:
            return {}
        best = next((x for x in sets if x.get("synced")), sets[0])
        lines = [{"start": ln.get("start"), "text": ln.get("value") or ""} for ln in best.get("line", [])]
        return {"synced": bool(best.get("synced")), "lines": lines}

    async def scrobble(self, song_id: str) -> None:
        await self.call("scrobble", id=song_id, submission="true")

    def stream_request(self, song_id: str) -> tuple[str, dict]:
        return "/rest/stream.view", {**self.auth_params(), "id": song_id}

    def cover_request(self, cover_id: str, size: int) -> tuple[str, dict]:
        return "/rest/getCoverArt.view", {**self.auth_params(), "id": cover_id, "size": size}

    async def open(self, path: str, params: dict, headers: dict | None = None) -> httpx.Response:
        """Streaming GET (stream / cover art). Caller closes it (and the client in extensions)."""
        client = httpx.AsyncClient(base_url=self.url, transport=self._transport,
                                   timeout=httpx.Timeout(None, connect=8.0), follow_redirects=True)
        r = await client.send(client.build_request("GET", path, params=params, headers=headers or {}), stream=True)
        r.extensions["streaminc_client"] = client
        return r
