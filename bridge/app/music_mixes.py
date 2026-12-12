"""Made for you, built on the bridge from your own music library (any Subsonic server, no add-on needed).

Daily Mix 1-4 (an artist you play and artists like them, new picks every day), Discover Weekly (songs in your library
you haven't played yet, new every Monday), Release Radar (new in your library, artists you play first, new every
Friday) and On Repeat (what you play most lately). Only songs you already have, so everything plays in full.
Play history is the music server's, so the mixes are the household's. Nothing is written to the music server.
"""
from __future__ import annotations

import random
import time
from datetime import date, timedelta

from .music import Subsonic, SubsonicError, _cover, song_card

PREFIX = "streaminc-mix-"
_cards: dict = {}    # "at", "cards", "seeds"
_lists: dict = {}    # (mix id, period) -> playlist


def is_mix(pl_id: str) -> bool:
    return pl_id.startswith(PREFIX)


def _period(kind: str, today: date | None = None) -> str:
    d = today or date.today()
    if kind == "discover":
        return (d - timedelta(days=d.weekday())).isoformat()            # Monday
    if kind == "radar":
        return (d - timedelta(days=(d.weekday() - 4) % 7)).isoformat()  # Friday
    return d.isoformat()


async def _safe(sub: Subsonic, method: str, **params) -> dict:
    try:
        return await sub.call(method, **params)
    except SubsonicError:
        return {}


async def _albums(sub: Subsonic, kind: str, size: int = 40) -> list[dict]:
    return ((await _safe(sub, "getAlbumList2", type=kind, size=size)).get("albumList2") or {}).get("album", [])


async def _album_songs(sub: Subsonic, album_id: str) -> list[dict]:
    return ((await _safe(sub, "getAlbum", id=album_id)).get("album") or {}).get("song", [])


def _top_artists(*lists: list[dict]) -> list[dict]:
    """Artists ranked by where their albums sit in Most played / Recently played (higher up = more)."""
    score: dict[str, float] = {}
    info: dict[str, dict] = {}
    for albums in lists:
        for i, a in enumerate(albums):
            aid = str(a.get("artistId") or "")
            if not aid or not a.get("artist"):
                continue
            score[aid] = score.get(aid, 0) + 1 / (1 + i) + 0.05 * (a.get("playCount") or 0)
            info.setdefault(aid, {"id": aid, "name": a["artist"], "cover": _cover(a.get("coverArt")), "genre": a.get("genre")})
    return [info[k] for k in sorted(score, key=lambda k: -score[k])]


async def cards(sub: Subsonic, ttl: float = 600) -> list[dict]:
    """The Made for you row (cheap: three album lists, cached for 10 minutes)."""
    if _cards.get("at", 0) > time.time() - ttl:
        return _cards["cards"]
    frequent, recent, newest = await _albums(sub, "frequent"), await _albums(sub, "recent"), await _albums(sub, "newest")
    seeds = _top_artists(frequent, recent) or _top_artists(newest)
    out = [{"id": f"{PREFIX}daily-{i + 1}", "name": f"Daily Mix {i + 1}", "subtitle": f"{a['name']} and more",
            "cover": a["cover"]} for i, a in enumerate(seeds[:4])]
    if seeds or newest:
        out.append({"id": f"{PREFIX}discover", "name": "Discover Weekly", "subtitle": "Yours, not played yet · Mondays",
                    "cover": (seeds[4] if len(seeds) > 4 else (seeds or [{}])[0]).get("cover") or _cover((newest or [{}])[0].get("coverArt"))})
    if newest:
        out.append({"id": f"{PREFIX}radar", "name": "Release Radar", "subtitle": "New in your library · Fridays",
                    "cover": _cover(newest[0].get("coverArt"))})
    if frequent:
        out.append({"id": f"{PREFIX}repeat", "name": "On Repeat", "subtitle": "What you play most lately",
                    "cover": _cover(frequent[0].get("coverArt"))})
    _cards.update(at=time.time(), cards=out, seeds=seeds, frequent=frequent, recent=recent, newest=newest)
    return out


async def _similar(sub: Subsonic, artist_id: str, count: int = 50) -> list[dict]:
    """Songs from artists like this one that are in the library (Navidrome and others: getSimilarSongs2)."""
    return ((await _safe(sub, "getSimilarSongs2", id=artist_id, count=count)).get("similarSongs2") or {}).get("song", [])


async def _artist_songs(sub: Subsonic, artist_id: str, rng: random.Random, albums: int = 4) -> list[dict]:
    al = ((await _safe(sub, "getArtist", id=artist_id)).get("artist") or {}).get("album", [])
    rng.shuffle(al)
    out: list[dict] = []
    for a in al[:albums]:
        out += await _album_songs(sub, str(a.get("id")))
    return out


async def _genre_songs(sub: Subsonic, genre: str | None, count: int = 60) -> list[dict]:
    if not genre:
        return []
    return ((await _safe(sub, "getSongsByGenre", genre=genre, count=count)).get("songsByGenre") or {}).get("song", [])


async def _random(sub: Subsonic, size: int = 200) -> list[dict]:
    return ((await _safe(sub, "getRandomSongs", size=size)).get("randomSongs") or {}).get("song", [])


def _pick(songs: list[dict], n: int, rng: random.Random, per_artist: int = 3, skip: set | None = None) -> list[dict]:
    """n songs in a shuffled order, no repeats, at most per_artist from one artist."""
    seen, count, out = set(skip or ()), {}, []
    pool = list(songs)
    rng.shuffle(pool)
    for s in pool:
        sid, art = str(s.get("id")), s.get("artistId") or s.get("artist")
        if sid in seen or count.get(art, 0) >= per_artist:
            continue
        seen.add(sid)
        count[art] = count.get(art, 0) + 1
        out.append(s)
        if len(out) >= n:
            break
    return out


def _mix(own: list[dict], other: list[dict]) -> list[dict]:
    """Alternate the seed artist's songs with the others, like a radio."""
    out = []
    for i in range(max(len(own), len(other))):
        out += ([own[i]] if i < len(own) else []) + ([other[i]] if i < len(other) else [])
    return out


async def playlist(sub: Subsonic, pl_id: str) -> dict:
    kind = pl_id.removeprefix(PREFIX)
    base = kind.split("-")[0]
    key = (kind, _period(base))
    if key in _lists:
        return _lists[key]
    await cards(sub)
    seeds, rng = _cards.get("seeds") or [], random.Random(f"{key[1]}-{kind}")
    if base == "daily":
        n = int(kind.split("-")[1]) - 1 if kind.split("-")[-1].isdigit() else 99
        if n >= len(seeds):
            raise SubsonicError("This mix isn't there any more")
        a = seeds[n]
        own = _pick(await _artist_songs(sub, a["id"], rng), 12, rng, per_artist=12)
        others = [s for s in await _similar(sub, a["id"]) if str(s.get("artistId")) != a["id"]]
        if len(others) < 10:
            others += [s for s in await _genre_songs(sub, a.get("genre")) if str(s.get("artistId")) != a["id"]]
        if len(others) < 10:
            others += [s for s in await _random(sub, 100) if str(s.get("artistId")) != a["id"]]
        songs = _mix(own, _pick(others, 18, rng, skip={str(s.get("id")) for s in own}))
        name, desc, cover = f"Daily Mix {n + 1}", f"{a['name']} and artists like them. New picks every day.", a["cover"]
    elif base == "discover":
        mine = {s["id"] for s in seeds[:8]}
        pool = []
        for a in seeds[:5]:
            pool += await _similar(sub, a["id"], 30)
        pool += await _random(sub)
        fresh = [s for s in pool if not s.get("playCount") and str(s.get("artistId")) not in mine]
        songs = _pick(fresh or [s for s in pool if not s.get("playCount")], 30, rng, per_artist=2)
        name, desc = "Discover Weekly", "Songs in your library you haven't played yet, picked around what you listen to. New every Monday."
        cover = (seeds[4] if len(seeds) > 4 else (seeds or [{}])[0]).get("cover")
    elif base == "radar":
        newest = _cards.get("newest") or []
        played = {s["id"] for s in seeds}
        newest = sorted(newest, key=lambda a: str(a.get("artistId")) not in played)   # artists you play first (stable)
        songs = []
        for a in newest[:20]:
            songs += _pick(await _album_songs(sub, str(a.get("id"))), 2, rng, per_artist=2)
            if len(songs) >= 30:
                break
        name, desc = "Release Radar", "New in your library, artists you play first. New every Friday."
        cover = _cover((newest or [{}])[0].get("coverArt"))
    elif base == "repeat":
        albums = (_cards.get("frequent") or [])[:8] + (_cards.get("recent") or [])[:6]
        pool, seen = [], set()
        for a in albums:
            if a.get("id") in seen:
                continue
            seen.add(a.get("id"))
            pool += await _album_songs(sub, str(a.get("id")))
        pool = [s for s in pool if (s.get("playCount") or 0) > 0]
        pool.sort(key=lambda s: (-(s.get("playCount") or 0), str(s.get("played") or "")), reverse=False)
        songs, ids = [], set()
        for s in pool:
            if s.get("id") not in ids:
                ids.add(s.get("id"))
                songs.append(s)
        songs = songs[:30]
        name, desc = "On Repeat", "The songs you play the most lately."
        cover = _cover(((_cards.get("frequent") or [{}])[0]).get("coverArt"))
    else:
        raise SubsonicError("Unknown mix")
    out = {"id": pl_id, "name": name, "description": desc, "cover": cover, "songs": [song_card(s) for s in songs]}
    if len(_lists) > 40:
        _lists.clear()
    _lists[key] = out
    return out


def forget() -> None:
    """After the music server changes on the setup page."""
    _cards.clear()
    _lists.clear()
