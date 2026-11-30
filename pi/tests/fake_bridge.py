"""A small stand-in for the bridge (plain HTTP, sample library) to drive the box's screens in tests."""
from __future__ import annotations

import os
import struct
import sys
import zlib

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response

app = FastAPI()
CLIP = os.environ.get("STREAMINC_TEST_CLIP", "")
STATE = {"watch": {"marks": {}, "progress": {}}, "auto": [], "status": {}, "profile": "main", "saved_sub": None, "grabs": []}
COLORS = [(90, 134, 230), (230, 115, 90), (90, 192, 140), (230, 184, 90), (180, 90, 230), (90, 200, 230)]


def png(w: int, h: int, rgb) -> bytes:
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def movie(i, title, year, has=True, added=0):
    return {"type": "movie", "tmdbId": 600 + i, "title": title, "year": year, "overview": f"{title}: a test overview that is long enough to wrap onto a second line on the TV.",
            "poster": f"/img/{i}.png", "fanart": f"/img/{i}.png", "genres": ["Action", "Sci-Fi"], "rating": 7.5 + i / 10,
            "inLibrary": has, "hasFile": has, "addedAt": added}


MOVIES = [movie(3, "The Matrix", 1999, True, 1700000003), movie(4, "Wanted", 2008, True, 1700000009), movie(5, "Heat", 1995, True, 1700000001)]
SERIES = [{"type": "series", "tvdbId": 81189, "tmdbId": 1396, "title": "Breaking Bad", "year": 2008, "overview": "A teacher.", "poster": "/img/1.png",
           "fanart": "/img/1.png", "inLibrary": True, "hasFile": True, "addedAt": 1700000005}]


@app.get("/img/{n}.png")
def img(n: int):
    return Response(png(40, 60, COLORS[n % len(COLORS)]), media_type="image/png")


@app.get("/api/health")
def health(request: Request):
    pid = request.headers.get("X-Streaminc-Profile", "")
    kids = pid == "kid"
    return {"bridge": "test", "features": {"liveTv": True, "music": False, "requests": not kids, "audioLanguage": "ru"},
            "profile": {"id": pid or "main", "name": "Ana" if kids else "Main", "kids": kids}, "secure": {"running": False}}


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
                                                    {"id": 2975, "name": "Laurence Fishburne", "role": "Morpheus", "photo": "/img/3.png"}], "crew": []}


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


@app.post("/api/{kind}/{item}/auto")
def auto(kind: str, item: int):
    STATE["auto"].append(f"{kind}:{item}")
    STATE["status"][f"{kind}:{item}"] = {"state": "downloading", "progress": 0.1, "playable": False, "timeLeft": "5 min"}
    return {"ok": True}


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
    for part in ("marks", "progress"):
        STATE["watch"][part].update(doc.get(part) or {})
    return STATE["watch"]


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
    return {"enabled": True, "channels": [{"id": "c1", "number": 1, "name": "TVR 1", "now": {"title": "News", "start": 1700000000, "stop": 1700003600}},
                                          {"id": "c2", "number": 2, "name": "Pro TV", "now": {"title": "Film", "start": 1700000000, "stop": 1700007200}}]}


@app.get("/api/person/{pid}")
def person(pid: int):
    return {"id": pid, "name": "Keanu Reeves", "department": "Acting", "biography": "An actor.", "knownFor": MOVIES[:2]}


@app.get("/stream/{kind}/{item}")
@app.get("/live/stream/{item}")
def stream(item: str, kind: str = "live"):
    return FileResponse(CLIP, media_type="video/x-matroska")


@app.get("/_state")
def state():
    return STATE


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
