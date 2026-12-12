"""A small stand-in for the bridge (plain HTTP, sample library) to drive the box's screens in tests."""
from __future__ import annotations

import asyncio
import os
import struct
import sys
import zlib

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response

app = FastAPI()
CLIP = os.environ.get("STREAMINC_TEST_CLIP", "")
STATE = {"watch": {"marks": {}, "progress": {"episode:1002": {"p": {"positionMs": 600000, "durationMs": 2700000, "updatedAt": 1,
         "target": {"kind": "episode", "id": 1002, "title": "Breaking Bad · S1E2", "poster": "/img/1.png", "parentTvdbId": 81189}}}}}, "auto": [], "status": {}, "profile": "main", "saved_sub": None, "grabs": [], "burn": [], "music_requests": [], "music_got": [], "music_played": []}
COLORS = [(90, 134, 230), (230, 115, 90), (90, 192, 140), (230, 184, 90), (180, 90, 230), (90, 200, 230)]


def png(w: int, h: int, rgb) -> bytes:
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def movie(i, title, year, has=True, added=0):
    return {"type": "movie", "tmdbId": 600 + i, "title": title, "year": year, "overview": f"{title}: a test overview that is long enough to wrap onto a second line on the TV.",
            "poster": f"/img/{i}.png", "fanart": f"/img/{i}.png", "genres": ["Action", "Sci-Fi"], "rating": 7.5 + i / 10,
            "inLibrary": has, "hasFile": has, "addedAt": added, "runtime": 100 + i}


MOVIES = [movie(3, "The Matrix", 1999, True, 1700000003), movie(4, "Wanted", 2008, True, 1700000009), movie(5, "Heat", 1995, True, 1700000001)]
SERIES = [{"type": "series", "tvdbId": 81189, "tmdbId": 1396, "title": "Breaking Bad", "year": 2008, "overview": "A teacher.", "poster": "/img/1.png",
           "fanart": "/img/1.png", "inLibrary": True, "hasFile": True, "addedAt": 1700000005, "badge": "NEW"}]


@app.get("/img/{n}.png")
def img(n: int):
    return Response(png(40, 60, COLORS[n % len(COLORS)]), media_type="image/png")


@app.get("/api/health")
def health(request: Request):
    pid = request.headers.get("X-Streaminc-Profile", "")
    kids = pid == "kid"
    return {"bridge": "test", "features": {"liveTv": True, "music": True, "musicRequests": not kids, "requests": not kids, "burn": not kids, "audioLanguage": "ru"},
            "profile": {"id": pid or "main", "name": "Ana" if kids else "Main", "kids": kids}, "secure": {"running": False},
            "user": {"owner": True, "name": "", "kind": "standard", "canRequest": True}}


@app.get("/api/watch/household")
def household(key: str):
    return {"people": [{"name": "Sam", "color": 1, "kids": False, "watched": True, "progress": 1.0, "rate": 2}]}


@app.get("/api/movie/{tmdb}/versions")
def versions(tmdb: int):
    return {"versions": [{"quality": "Bluray-2160p", "size": 52_000_000_000, "resolution": "3840x2160", "video": "x265", "hdr": "HDR10",
                          "audio": "TrueHD Atmos 7.1", "edition": "", "languages": ["English"]}],
            "extras": [{"n": 0, "title": "Making of", "kind": "Behind the scenes", "size": 300_000_000}]}


@app.post("/api/{kind}/{item}/delete")
async def delete_title(kind: str, item: int, request: Request):
    body = await request.json()
    STATE["deleted"] = [kind, item, body.get("confirm")]
    return {"ok": True}


@app.get("/api/profiles")
def profiles():
    return {"profiles": [{"id": "main", "name": "Main", "color": 0}, {"id": "kid", "name": "Ana", "color": 3, "kids": True}], "pinSet": True}


@app.post("/api/profiles/unlock")
async def unlock(request: Request):
    body = await request.json()
    if body.get("pin") != "1234":
        return Response('{"detail":"Wrong PIN"}', status_code=403, media_type="application/json")
    return {"ok": True}


@app.get("/api/library")
def library():
    return {"movies": MOVIES, "series": SERIES}


@app.get("/api/discover")
def discover():
    return {"hero": [MOVIES[0]], "rows": [{"title": "Popular", "items": [movie(6, "Dune", 2021, False), movie(7, "Alien", 1979, False)]}]}


@app.get("/api/search")
def search(q: str):
    ql = q.lower()
    return {"movies": [m for m in MOVIES if ql in m["title"].lower()], "series": [s for s in SERIES if ql in s["title"].lower()], "people": []}


@app.get("/api/movie/{tmdb}")
def movie_detail(tmdb: int):
    m = next((x for x in MOVIES if x["tmdbId"] == tmdb), None) or movie(tmdb - 600, "Dune", 2021, False)
    st = STATE["status"].get(f"movie:{tmdb}") or ({"state": "ready", "playable": True, "progress": 1} if m["hasFile"] else {"state": "none"})
    return {**m, "runtime": 136, "certification": "R", "status": st}


@app.get("/api/meta/{kind}/{tmdb}")
def meta(kind: str, tmdb: int):
    return {"tagline": "Free your mind.", "cast": [{"id": 6384, "name": "Keanu Reeves", "role": "Neo", "photo": "/img/2.png"},
                                                    {"id": 2975, "name": "Laurence Fishburne", "role": "Morpheus", "photo": "/img/3.png"}],
            "crew": [{"id": 9339, "name": "Lana Wachowski", "role": "Director"}],
            "trailers": [{"key": "vKQi3bBA1y8", "name": "Official Trailer", "type": "Trailer"}],
            "companies": [{"id": 79, "name": "Village Roadshow", "network": False}],
            "releaseDate": "1999-03-31", "studios": ["Warner Bros."], "imdbId": "tt0133093",
            "tmdbRating": 8.2, "voteCount": 25000, "collection": "The Matrix Collection", "collectionId": 2344,
            "ratings": [{"source": "imdb", "label": "IMDb", "value": 8.7, "display": "8.7"},
                        {"source": "tomatoes", "label": "Rotten Tomatoes", "value": 88, "display": "88%"}]}


@app.get("/api/similar/{kind}/{tmdb}")
def similar(kind: str, tmdb: int):
    return {"items": MOVIES[:3]}


@app.get("/api/more/company/{kind}/{cid}")
def more_company(kind: str, cid: int, network: bool = False):
    return {"items": MOVIES[1:4]}


@app.get("/api/reviews/{kind}/{tmdb}")
def reviews(kind: str, tmdb: int):
    return {"reviews": [{"id": "r1", "author": "Critic", "rating": 9, "content": "A landmark. " * 30, "date": "2020-01-01"}]}


@app.get("/api/explore/options")
def explore_options():
    return {"sorts": [{"id": "popular", "name": "Popular"}, {"id": "new", "name": "New"}],
            "genres": {"movie": [{"id": 28, "name": "Action"}], "tv": [{"id": 18, "name": "Drama"}]},
            "services": [{"id": 8, "name": "Netflix"}], "decades": [2020, 2010], "ratings": [7, 8], "region": "RO"}


@app.get("/api/explore")
def explore(kind: str = "movie", sort: str = "popular", page: int = 1, genre: str = "", decade: str = "", rating: str = "", service: str = ""):
    STATE.setdefault("explore", []).append({"kind": kind, "sort": sort, "genre": genre, "page": page})
    if kind != "movie":
        return {"items": SERIES, "page": page, "totalPages": 1}
    # many pages of movies (each page new titles), like TMDB
    items = [movie(5000 + page * 20 + i - 600, f"Film {page}-{i}", 2000 + i, False) for i in range(20)]
    return {"items": (MOVIES + items) if page == 1 else items, "page": page, "totalPages": 5}


@app.get("/api/series/{tvdb}")
def series_detail(tvdb: int):
    eps = [{"id": 1000 + n, "seasonNumber": 1, "episodeNumber": n, "title": f"Episode {n}", "hasFile": n < 3, "still": "/img/4.png", "airDate": "2008-01-20"} for n in range(1, 6)]
    return {**SERIES[0], "network": "AMC", "seasons": [{"seasonNumber": 1, "episodes": eps}, {"seasonNumber": 2, "episodes": []}]}


@app.get("/api/{kind}/{item}/status")
def status(kind: str, item: int):
    return STATE["status"].get(f"{kind}:{item}") or ({"state": "ready", "playable": True} if kind == "episode" and item < 1003 else {"state": "none"})


@app.get("/api/{kind}/{item}/releases")
def releases(kind: str, item: int, scope: str = "episode"):
    rel = lambda g, q, size, pack=False: {"guid": g, "indexerId": 1, "indexer": "Tracker", "title": f"Breaking.Bad.{g}.{q}",
                                          "size": size, "seeders": 40, "quality": q, "ageHours": 30, "approved": True,
                                          "fullSeason": pack, "audio": ["English"]}
    if scope == "season":
        return {"releases": [rel("S01.pack", "WEBDL-1080p", 12_000_000_000, True)], "hidden": 2, "limit": "720p–1080p"}
    return {"releases": [rel("ep.1080", "WEBDL-1080p", 2_100_000_000), rel("ep.720", "HDTV-720p", 900_000_000)], "hidden": 0, "limit": ""}


@app.post("/api/{kind}/{item}/grab")
async def grab(kind: str, item: int, request: Request, scope: str = "episode"):
    STATE["grabs"].append(f"{kind}:{item}:{scope}:{(await request.json())['guid']}")
    return {"ok": True}


@app.get("/api/burn/{kind}/{item}/releases")
def burn_releases(kind: str, item: int):
    return {"releases": [{"guid": "b1", "indexerId": 9, "indexer": "Burner", "title": "Breaking.Bad.S01E03.1080p.WEB", "size": 1_500_000_000,
                          "seeders": 80, "quality": "WEB 1080p", "ageHours": 5, "infoHash": "ab" * 20, "approved": True}], "hidden": 0, "limit": ""}


@app.post("/api/burn/{kind}/{item}/start")
async def burn_start(kind: str, item: int, request: Request):
    STATE["burn"].append({"start": f"{kind}:{item}", **(await request.json())})
    return {"ok": True}


@app.get("/api/burn/{kind}/{item}/status")
def burn_status(kind: str, item: int):
    return {"state": "downloading", "playable": True, "progress": 0.3, "buffered": 1.0, "streamPath": f"/stream/burn/{kind}/{item}"}


@app.post("/api/burn/{kind}/{item}/finished")
async def burn_finished(kind: str, item: int, request: Request):
    STATE["burn"].append({"finished": f"{kind}:{item}", **(await request.json())})
    return {"burned": False, "keptHours": 48}


@app.get("/stream/burn/{kind}/{item}")
def burn_stream(kind: str, item: int):
    STATE["burn"].append({"streamed": f"{kind}:{item}"})
    return FileResponse(CLIP, media_type="video/x-matroska")


@app.post("/api/{kind}/{item}/auto")
def auto(kind: str, item: int):
    STATE["auto"].append(f"{kind}:{item}")
    STATE["status"][f"{kind}:{item}"] = {"state": "downloading", "progress": 0.1, "playable": False, "timeLeft": "5 min"}
    return {"ok": True}


@app.get("/api/movie/{item}/segments")
def movie_segments(item: int):
    STATE["segments_asked"] = STATE.get("segments_asked", 0) + 1
    return {"intro": {"startMs": 1000, "endMs": 20000, "source": "auto"}, "recap": None, "creditsMs": None,
            "creditsBeforeEndMs": None, "creditsSource": None, "chapters": [], "markers": {}, "autoDetected": True}


@app.get("/api/episode/{item}/segments")
def episode_segments(item: int):
    return {"intro": None, "recap": None, "creditsMs": 280000, "creditsBeforeEndMs": None, "creditsSource": "auto",
            "chapters": [], "markers": {}, "autoDetected": True}


@app.get("/api/detect/status")
def detect_status():
    return {"enabled": True, "available": True, "method": "built-in", "current": ["season", 3, 1], "queued": 12,
            "queuedWatching": 0, "done": 40, "seasonsDone": 40, "known": 412, "problem": None, "sweepAt": 1}


@app.post("/api/detect/library")
def detect_library():
    return {"queued": 57}


@app.get("/api/episode/{item}/next")
def next_ep(item: int):
    n = item + 1
    return {"next": {"id": n, "seasonNumber": 1, "episodeNumber": n - 1000, "title": f"Episode {n - 1000}", "hasFile": n < 1003, "seriesTitle": "Breaking Bad"}}


@app.get("/api/watch")
def watch_get():
    return STATE["watch"]


@app.put("/api/watch")
async def watch_put(request: Request):
    doc = await request.json()
    for part in ("marks", "progress", "rates", "moments"):
        if doc.get(part):
            STATE["watch"].setdefault(part, {}).update(doc[part])
    if isinstance(doc.get("layout"), dict):
        STATE["watch"]["layout"] = doc["layout"]
    return STATE["watch"]


@app.get("/api/requests")
def requests_list():
    return {"requests": [{**movie(9, "Arrival", 2016, False), "state": "downloading", "status": "Downloading 40%", "progress": 0.4}]}


@app.get("/api/activity")
def activity():
    return {"downloading": [{"kind": "movie", "title": "Arrival", "progress": 0.4, "status": "downloading", "timeLeft": "00:12:00", "tmdbId": 329865}],
            "seeding": [{"name": "Dune.2021.2160p", "size": 52_000_000_000, "ratio": 1.4, "uploadSpeed": 120000, "state": "uploading"}]}


@app.get("/api/subtitles/file/{sid}")
def sub_file(sid: str):
    return Response("1\n00:00:00,000 --> 00:00:09,000\nHello from the subtitle\n", media_type="application/x-subrip")


@app.get("/api/subtitles/saved/{kind}/{item}")
def sub_saved(kind: str, item: int):
    return {"saved": STATE["saved_sub"]}


@app.delete("/api/subtitles/saved/{kind}/{item}")
def sub_forget(kind: str, item: int):
    STATE["saved_sub"] = None
    return {"saved": None}


@app.put("/api/subtitles/saved/{kind}/{item}")
async def sub_save(kind: str, item: int, request: Request):
    STATE["saved_sub"] = await request.json()
    return {"saved": STATE["saved_sub"]}


@app.get("/api/subtitles/{kind}/{item}")
def sub_search(kind: str, item: int, langs: str = ""):
    return {"subtitles": [{"id": "os:1", "provider": "opensubtitles", "lang": "en", "langName": "English", "label": "Test.1080p"},
                          {"id": "rl:2", "provider": "regielive", "lang": "ro", "langName": "Română", "label": "Test.RO"}]}


@app.get("/api/live/channels")
def live():
    return {"enabled": True, "channels": [{"id": "c1", "number": 1, "name": "TVR 1", "groups": ["News"], "now": {"id": 11, "title": "News", "kind": "news", "start": 1700000000, "stop": 1700003600}},
                                          {"id": "c2", "number": 2, "name": "Pro TV", "groups": ["Films"], "now": {"id": 21, "title": "Film", "kind": "film", "start": 1700000000, "stop": 1700007200, "series": True},
                                           "next": {"id": 22, "title": "Late film", "kind": "film", "start": 1700007200, "stop": 1700014400}}]}


@app.post("/api/live/record")
async def live_record(request: Request):
    body = await request.json()
    STATE.setdefault("recordings", []).append(body)
    return {"ok": True}


@app.get("/api/person/{pid}")
async def person(pid: int):
    await asyncio.sleep(1.5)          # like TMDB: the cast & crew rows arrive after the others
    return {"id": pid, "name": "Keanu Reeves", "department": "Acting", "biography": "An actor.", "knownFor": MOVIES[:2]}


# transcoding for slow connections: the bridge's real transcoder on the test clip
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "bridge"))
from app import transcode  # noqa: E402
HLS = transcode.Transcoder()


@app.get("/stream/{kind}/{item}/hls/{prof}/index.m3u8")
async def hls_playlist(kind: str, item: int, prof: str):
    STATE.setdefault("hls", []).append(f"{kind}:{item}:{prof}:playlist")
    info = await HLS.info("clip", CLIP)
    return Response(transcode.playlist(info["duration"]), media_type="application/vnd.apple.mpegurl")


@app.get("/stream/{kind}/{item}/hls/{prof}/{n}.ts")
async def hls_segment(kind: str, item: int, prof: str, n: int):
    STATE.setdefault("hls", []).append(f"{kind}:{item}:{prof}:{n}")
    rate, _, lang = prof.partition(".")
    path = await (await HLS.job("clip", CLIP, int(rate), lang)).segment(n)
    return FileResponse(path, media_type="video/mp2t")


@app.get("/stream/{kind}/{item}")
@app.get("/live/stream/{item}")
def stream(item: str, kind: str = "live"):
    return FileResponse(CLIP, media_type="video/x-matroska")


# ---------------------------------------------------------------- music (aurral)
SONGS = [{"id": "s1", "title": "First Song", "artist": "Band", "album": "Album One", "albumId": "a1", "track": 1, "duration": 200, "cover": "/music/cover/a1?size=300"},
         {"id": "s2", "title": "Second Song", "artist": "Band", "album": "Album One", "albumId": "a1", "track": 2, "duration": 180, "cover": "/music/cover/a1?size=300"}]
ALBUM = {"id": "a1", "name": "Album One", "artist": "Band", "artistId": "ar1", "year": 2024, "songCount": 2, "duration": 380, "cover": "/music/cover/a1?size=300"}


@app.get("/api/music/home")
def music_home():
    return {"enabled": True, "newest": [ALBUM], "frequent": [], "recent": [], "random": [ALBUM],
            "playlists": [{"id": "p1", "name": "Road trip", "songCount": 2, "cover": None}],
            "mixes": [{"id": "streaminc-mix-daily-1", "name": "Daily Mix 1", "subtitle": "The Beatles and more", "cover": None},
                      {"id": "streaminc-mix-discover", "name": "Discover Weekly", "subtitle": "Yours, not played yet · Mondays", "cover": None}]}


@app.get("/api/music/album/{aid}")
def music_album(aid: str):
    return {**ALBUM, "songs": SONGS}


@app.get("/api/music/playlist/{pid}")
def music_playlist(pid: str):
    return {"id": pid, "name": "Road trip", "cover": None, "songs": SONGS}


@app.get("/api/music/artists")
def music_artists():
    return {"artists": [{"id": "ar1", "name": "Band", "albumCount": 1, "cover": None}]}


@app.get("/api/music/artist/{aid}")
def music_artist(aid: str):
    return {"id": aid, "name": "Band", "albumCount": 1, "cover": None, "albums": [ALBUM]}


@app.get("/api/music/search")
def music_search(q: str):
    return {"artists": [{"id": "ar1", "name": "Band", "cover": None}], "albums": [ALBUM], "songs": SONGS}


@app.get("/api/music/random")
def music_random(size: int = 50):
    return {"songs": SONGS}


@app.get("/api/music/lyrics/{sid}")
def music_lyrics(sid: str):
    return {"synced": True, "lines": [{"start": 0, "text": "La la la"}, {"start": 1500, "text": "Second line"}]}


@app.post("/api/music/played/{sid}")
def music_played(sid: str):
    STATE["music_played"].append(sid)
    return {"ok": True}


@app.get("/api/music/discover")
def music_discover():
    return {"enabled": True, "madeForYou": [{"id": "mfy:1", "name": "Daily Mix", "subtitle": "For you", "cover": None}],
            "playlists": [], "news": [], "trending": [], "genres": [],
            "releases": [{"foreignAlbumId": "r1", "title": "New One", "artist": "Band", "foreignArtistId": "art1", "releaseDate": "2020-01-01"}],
            "recommended": [{"id": "art1", "name": "Band", "subtitle": "Like what you play"}]}


@app.get("/api/music/discover/playlist/{pid}")
def music_discover_playlist(pid: str):
    return {"id": pid, "name": "Daily Mix", "curator": "aurral", "cover": None, "total": 2, "owned": 1, "saved": False,
            "songs": [SONGS[0], {"id": "x9", "title": "Preview Song", "artist": "Other", "album": "", "stream": "/music/stream/x9", "preview": True}]}


@app.post("/api/music/discover/playlist/{pid}/get")
def music_discover_get(pid: str):
    STATE["music_got"].append(pid)
    return {"ok": True}


@app.get("/api/music/requests")
def music_requests():
    return {"requests": []}


@app.post("/api/music/request")
async def music_request(request: Request):
    STATE["music_requests"].append(await request.json())
    return {"state": "requested"}


@app.get("/api/music/catalog")
def music_catalog(q: str):
    return {"artists": [{"foreignArtistId": "art1", "name": "Band"}], "albums": []}


@app.get("/api/music/catalog/artist/{aid}")
def music_catalog_artist(aid: str):
    return {"artist": {"foreignArtistId": aid, "name": "Band", "overview": "A band.", "following": False},
            "albums": [{"foreignAlbumId": "r1", "title": "New One", "artist": "Band", "foreignArtistId": aid, "year": "2020", "type": "Album"}]}


@app.get("/music/stream/{sid}")
def music_stream(sid: str):
    return FileResponse(CLIP, media_type="video/x-matroska")


@app.get("/music/cover/{cid}")
def music_cover(cid: str, size: int = 300):
    return Response(png(8, 8, COLORS[2]), media_type="image/png")


@app.get("/api/collection/{cid}")
def collection(cid: int):
    films = [{**MOVIES[0], "tmdbId": 603, "id": 603}, {**MOVIES[1], "title": "The Matrix Reloaded", "tmdbId": 604, "id": 604, "hasFile": False},
             {**MOVIES[2], "title": "The Matrix Resurrections", "tmdbId": 624860, "id": 624860, "hasFile": False, "caption": "Coming 2027-01-01"}]
    missing = [] if STATE.get("collection_got") else [{"tmdbId": 604, "title": "The Matrix Reloaded"}]
    return {"type": "collection", "id": cid, "tmdbId": cid, "title": "The Matrix Collection", "overview": "Neo.",
            "poster": "/img/1.png", "fanart": "/img/2.png", "have": 1, "total": 2, "caption": "1 of 2 on your server",
            "items": films, "missing": missing}


@app.post("/api/collection/{cid}/get")
def collection_get(cid: int):
    STATE["collection_got"] = True
    return {"requested": ["The Matrix Reloaded"], "title": "The Matrix Collection"}


@app.get("/_state")
def state():
    return STATE


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
