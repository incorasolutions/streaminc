"""Streaminc bridge: a small HTTP API between the TV app and Radarr / Sonarr / qBittorrent.

Rules this service follows:
  * Searching, grabbing and importing go through Radarr / Sonarr only.
  * Video is served straight from the folders Radarr / Sonarr / qBittorrent already use.
  * It never deletes, moves or removes anything. Torrents keep seeding.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import hmac
import re
import os.path as _os_path
import time
from typing import Any

import httpx

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from . import chapters as chap
from . import detect
from . import ratings as ext_ratings
from . import tvheadend as tvh_mod
from . import music as music_mod
from . import music_requests as mreq
from . import music_mixes as mixes
from . import discover as discovery
from . import libraries as libs
from . import meta as tmeta
from . import streaming
from . import transcode
from . import subtitles as subs
from .arr import ArrClient, ArrError, pick_image
from . import config as cfg
from . import setup_page
from . import users as users_mod
from . import tls as tls_mod
from . import remote as remote_mod
from . import audio, quality
from . import profiles as profiles_mod
from . import watch as watch_mod
from . import appupdates
from . import metastore
from . import artfill
from . import activity as actlog
from . import translate as translate_mod
from . import upcoming
from . import collections as colls
from . import burn as burn_mod
from .prowlarr import Prowlarr, ProwlarrError
from .deluge import Deluge, DelugeError
from .transmission import Transmission, TransmissionError
from .config import settings
from .qbit import QbitClient, QbitError

VERSION = "2.0"
from contextlib import asynccontextmanager


@asynccontextmanager
async def _lifespan(_app):
    actlog.log("bridge", "bridge", f"Bridge started ({VERSION})")
    await _start_detection()  # defined further down
    await _start_gate()       # secure connection (TLS gate), defined further down
    duck_task = asyncio.create_task(_duckdns_loop())
    apps_task = asyncio.create_task(_app_updates_loop())
    meta_task = asyncio.create_task(_metadata_loop())
    burn_task = asyncio.create_task(_burn_loop())
    cert_task = asyncio.create_task(_cert_loop())
    hls_task = asyncio.create_task(_hls_sweep_loop())
    yield
    hls_task.cancel()
    await transcoder.close()
    cert_task.cancel()
    duck_task.cancel()
    apps_task.cancel()
    meta_task.cancel()
    burn_task.cancel()
    if _gate is not None:
        await _gate.stop()


app = FastAPI(title="Streaminc bridge", version=VERSION, lifespan=_lifespan)


def _metastore():
    """The library's metadata folder on the bridge (None when it can't be made, e.g. a read-only /config)."""
    try:
        st = metastore.get()
    except OSError:
        return None
    discovery.Tmdb.disk = st
    return st


_metastore()


@app.middleware("http")
async def _pictures_from_the_bridge(request: Request, call_next):
    """Devices that ask for it (X-Streaminc-Images: bridge — the TV box) get picture addresses on the bridge (/img/…),
    served from its metadata folder; the others keep the internet addresses."""
    response = await call_next(request)
    if (request.headers.get("x-streaminc-images") != "bridge" or not request.url.path.startswith("/api/")
            or not response.headers.get("content-type", "").startswith("application/json") or metastore.store is None):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    text = metastore.to_bridge(body.decode("utf-8"))
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(content=text.encode("utf-8"), status_code=response.status_code, headers=headers,
                    media_type="application/json")



def make_clients(s) -> tuple[ArrClient, ArrClient, QbitClient, discovery.Tmdb]:
    return (
        ArrClient("Radarr", s.radarr_url, s.radarr_key),
        ArrClient("Sonarr", s.sonarr_url, s.sonarr_key),
        QbitClient(s.qbit_url, s.qbit_user, s.qbit_pass, s.qbit_api_key),
        discovery.Tmdb(s.tmdb_key),
    )


radarr, sonarr, qbit, tmdb = make_clients(settings)
mdblist = ext_ratings.MdbList(settings.mdblist_key)


def make_tvh(s) -> tvh_mod.Tvheadend:
    return tvh_mod.Tvheadend(s.tvh_url, s.tvh_user, s.tvh_pass, s.tvh_profile, fallback=s.tvh_fallback)


tvh = make_tvh(settings)


def make_music(s) -> music_mod.Subsonic:
    mixes.forget()
    return music_mod.Subsonic(s.music_url, s.music_user, s.music_pass)


music = make_music(settings)


def make_music_requests(s) -> mreq.AurralRequests:
    """Music requests go to aurral (enabled when its API key is set)."""
    return mreq.AurralRequests(s.music_url, s.music_api_key)


music_req = make_music_requests(settings)


prowlarr2 = Prowlarr(settings.prowlarr2_url, settings.prowlarr2_key)
deluge = Deluge(settings.deluge_url, settings.deluge_pass)
transmission = Transmission(settings.transmission_url, settings.transmission_user, settings.transmission_pass)
burns = burn_mod.Burns()
BurnClientError = (QbitError, DelugeError, TransmissionError)


def burn_dl():
    """The burn download client: Transmission, Deluge or the bridge's qBittorrent."""
    return {"deluge": deluge, "transmission": transmission}.get(settings.burn_client, qbit)


def rebuild_clients() -> None:
    """Called after the setup page saves new settings: no restart needed."""
    global radarr, sonarr, qbit, tmdb, mdblist, tvh, music, music_req, prowlarr2, deluge, transmission
    prowlarr2 = Prowlarr(settings.prowlarr2_url, settings.prowlarr2_key)
    deluge = Deluge(settings.deluge_url, settings.deluge_pass)
    transmission = Transmission(settings.transmission_url, settings.transmission_user, settings.transmission_pass)
    radarr, sonarr, qbit, tmdb = make_clients(settings)
    mdblist = ext_ratings.MdbList(settings.mdblist_key)
    tvh = make_tvh(settings)
    music = make_music(settings)
    music_req = make_music_requests(settings)
    libs.clear_cache()
    _home_cache.clear()

# (kind, id) -> monotonic time an automatic search was started
_searching: dict[tuple[str, int], float] = {}
SEARCH_GRACE = 120.0


# --------------------------------------------------------------------------- auth / errors

def _users_file() -> str:
    return _os_path.join(_os_path.dirname(cfg.CONFIG_FILE) or ".", "users.json")


users_store = users_mod.Users(_users_file())


def require_key(request: Request) -> None:
    """The owner uses the bridge key (or nothing, when no key is set). Invited users use their own key
    (Users & invites add-on); request.state.user is then that user, else None (= the owner)."""
    request.state.user = None
    given = request.headers.get("x-api-key") or request.query_params.get("api_key") or ""
    if settings.api_key and hmac.compare_digest(given, settings.api_key):
        return
    if given and users_store.enabled:
        u = users_store.by_key(given)
        if u is not None:
            request.state.user = u
            users_store.touch(u, request.headers.get("user-agent", ""))
            return
    if not settings.api_key:
        return
    raise HTTPException(401, "Invalid or missing API key (or this invite was revoked or has expired)")


def _user(request: Request) -> dict | None:
    return getattr(request.state, "user", None)


def require_owner(request: Request) -> None:
    require_key(request)
    if _user(request) is not None:
        raise HTTPException(403, "Only the owner of this Streaminc can do that")
    if _profile(request).get("kids"):
        raise HTTPException(403, "Not from a Kids profile")


def require_request(request: Request) -> None:
    require_key(request)
    u = _user(request)
    if u is not None and not u.get("canRequest"):
        raise HTTPException(403, f"{u.get('name') or 'This account'} can watch but not download or request. Ask the owner.")
    if _profile(request).get("kids"):
        raise HTTPException(403, "Kids profiles can watch but not download or request.")


def require_live(request: Request) -> None:
    require_key(request)
    u = _user(request)
    if u is not None and not u.get("liveTv"):
        raise HTTPException(403, "Live TV isn't on for this account")


def require_music(request: Request) -> None:
    require_key(request)
    u = _user(request)
    if u is not None and not u.get("music"):
        raise HTTPException(403, "Music isn't on for this account")


def _is_kids(request: Request) -> bool:
    """A Kids account (invite) or a Kids profile: family titles and the kids libraries only."""
    u = _user(request)
    return (u is not None and u.get("kind") == "kids") or bool(_profile(request).get("kids"))


def _profiles_store() -> profiles_mod.Profiles:
    return profiles_mod.Profiles(_os_path.join(_os_path.dirname(cfg.CONFIG_FILE) or ".", "profiles"))


def _account_id(request: Request) -> str:
    u = _user(request)
    return u["id"] if u else "owner"


def _profile(request: Request) -> dict:
    """The profile the app is using (header X-Streaminc-Profile); the main one when none / unknown."""
    cached = getattr(request.state, "profile", None)
    if cached is None:
        cached = _profiles_store().get(_account_id(request), request.headers.get("x-streaminc-profile"))
        request.state.profile = cached
    return cached


def _kids_only(data):
    """For Kids accounts: keep only family titles (animation, family, kids genres or a kids rating) in any card list."""
    if isinstance(data, list):
        if data and all(isinstance(x, dict) and x.get("type") in ("movie", "series") for x in data):
            return [x for x in data if libs.looks_like_kids(x)]
        return [_kids_only(x) for x in data]
    if isinstance(data, dict):
        return {k: _kids_only(v) for k, v in data.items()}
    return data


@app.exception_handler(ArrError)
@app.exception_handler(QbitError)
async def _upstream_error(_: Request, exc: Exception):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


auth = [Depends(require_key)]
owner = [Depends(require_owner)]
can_request = [Depends(require_request)]
live_ok = [Depends(require_live)]
music_ok = [Depends(require_music)]


# --------------------------------------------------------------------------- shaping

def movie_card(m: dict) -> dict:
    return {
        "type": "movie",
        "id": m.get("tmdbId"),
        "tmdbId": m.get("tmdbId"),
        "title": m.get("title"),
        "year": m.get("year"),
        "overview": m.get("overview") or "",
        "poster": pick_image(m.get("images"), "poster"),
        "fanart": pick_image(m.get("images"), "fanart"),
        "runtime": m.get("runtime"),
        "genres": m.get("genres") or [],
        "rating": _rating(m),
        "inLibrary": bool(m.get("id")),
        "hasFile": bool(m.get("hasFile")),
        "arrId": m.get("id"),
    }


def series_card(s: dict) -> dict:
    stats = s.get("statistics") or {}
    return {
        "type": "series",
        "id": s.get("tvdbId"),
        "tvdbId": s.get("tvdbId"),
        "tmdbId": s.get("tmdbId"),
        "title": s.get("title"),
        "year": s.get("year"),
        "overview": s.get("overview") or "",
        "poster": pick_image(s.get("images"), "poster"),
        "fanart": pick_image(s.get("images"), "fanart"),
        "runtime": s.get("runtime"),
        "genres": s.get("genres") or [],
        "rating": _rating(s),
        "inLibrary": bool(s.get("id")),
        "hasFile": (stats.get("episodeFileCount") or 0) > 0,
        "arrId": s.get("id"),
    }


def _rating(item: dict) -> float | None:
    r = item.get("ratings") or {}
    for key in ("imdb", "tmdb"):
        v = (r.get(key) or {}).get("value")
        if v:
            return round(float(v), 1)
    v = r.get("value")
    return round(float(v), 1) if v else None


def release_row(r: dict) -> dict:
    q = ((r.get("quality") or {}).get("quality") or {}).get("name")
    return {
        "guid": r.get("guid"),
        "indexerId": r.get("indexerId"),
        "indexer": r.get("indexer"),
        "title": r.get("title"),
        "size": r.get("size") or 0,
        "seeders": r.get("seeders"),
        "leechers": r.get("leechers"),
        "quality": q,
        "protocol": r.get("protocol"),
        "ageHours": round(r.get("ageHours") or 0, 1),
        "languages": [lang.get("name") for lang in (r.get("languages") or []) if lang],
        "approved": bool(r.get("approved")),
        "rejections": r.get("rejections") or [],
        "customFormatScore": r.get("customFormatScore"),
        **audio.describe({"title": r.get("title"), "languages": [lang.get("name") for lang in (r.get("languages") or []) if lang]}),
    }


def sort_releases(rows: list[dict]) -> list[dict]:
    # Your preferred audio language first (e.g. Russian dub), then approved (matches your quality profile), then
    # torrents with the most seeders: those start streaming fastest.
    pref = settings.audio_language
    for r in rows:
        r["preferredAudio"] = audio.matches(r, pref)
    return sorted(
        rows,
        key=lambda r: (
            not r["preferredAudio"],
            not r["approved"],
            r["protocol"] != "torrent",
            -(r["seeders"] or 0),
        ),
    )


# --------------------------------------------------------------------------- health

@app.get("/api/health", dependencies=auth)
async def health(request: Request):
    async def check(coro):
        try:
            v = await coro
            return {"ok": True, "version": v.get("version") if isinstance(v, dict) else v}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    r, s, q = await asyncio.gather(
        check(radarr.system_status()), check(sonarr.system_status()), check(qbit.version())
    )
    return {"radarr": r, "sonarr": s, "qbittorrent": q, "tmdb": bool(settings.tmdb_key), "bridge": VERSION,
            "introDetection": await asyncio.to_thread(_detect_on),
            # Optional add-ons: each is off until set up on the setup page; the TV only shows what's on.
            "features": _profile_features(request), "user": _whoami(_user(request)), "profile": _profile(request),
            "transcode": _transcode_rates(),
            "secure": {"port": settings.secure_port, "running": bool(_gate and _gate.running), **_remote_info()}}


def _features(u: dict | None) -> dict:
    """Optional add-ons that are on, for this account (invited users get what their invite allows)."""
    f = {"liveTv": tvh.enabled, "music": music.enabled, "musicRequests": music_req.enabled, "requests": True,
         "audioLanguage": settings.audio_language, "burn": prowlarr2.enabled and burn_dl().enabled,
         "translate": translate_mod.enabled()}
    if u is not None:
        f["liveTv"] = f["liveTv"] and bool(u.get("liveTv"))
        f["music"] = f["music"] and bool(u.get("music"))
        f["requests"] = bool(u.get("canRequest"))
        f["musicRequests"] = f["musicRequests"] and f["music"] and f["requests"]
        f["burn"] = f["burn"] and f["requests"]
    return f


def _whoami(u: dict | None) -> dict:
    if u is None:
        return {"owner": True, "name": "", "kind": "standard", "canRequest": True}
    return {"owner": False, "name": u.get("name") or "", "kind": u.get("kind") or "standard",
            "canRequest": bool(u.get("canRequest")), "expires": u.get("expires")}


# --------------------------------------------------------------------------- browse

_imports_cache: dict = {"at": 0.0, "data": {}}


def _ts(iso: str | None) -> int:
    from datetime import datetime
    try:
        return int(datetime.fromisoformat((iso or "").replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


async def _recent_imports() -> dict[int, dict]:
    """seriesId -> {"at": newest episode import (unix s), "seasons": {season numbers imported in the last 14 days}}.
    One Sonarr history call, cached 5 minutes; {} if Sonarr is slow or doesn't answer."""
    if time.time() - _imports_cache["at"] < 300:
        return _imports_cache["data"]
    out: dict[int, dict] = {}
    try:
        hist = await asyncio.wait_for(sonarr.get("/history", page=1, pageSize=500, sortKey="date", sortDirection="descending",
                                                 includeEpisode="true"), timeout=6)
        recent = time.time() - 14 * 86400
        records = []
        for r in (hist or {}).get("records", []):
            if r.get("eventType") not in ("downloadFolderImported", 3) or r.get("seriesId") is None:
                continue
            records.append(r)
            at = _ts(r.get("date"))
            rec = out.setdefault(r["seriesId"], {"at": 0, "seasons": set()})
            rec["at"] = max(rec["at"], at)
            season = (r.get("episode") or {}).get("seasonNumber")
            if at >= recent and season:
                rec["seasons"].add(season)
    except Exception:  # noqa: BLE001 - the library must load anyway; Sonarr is asked again in 2 minutes, not every call
        _imports_cache["at"] = time.time() - 180
        return _imports_cache["data"]
    _imports_cache.update(at=time.time(), data=out, records=records)
    return out


_week_cache: dict[str, Any] = {"at": 0.0, "rows": []}


async def _week_rows() -> list[dict]:
    """Home's "Just arrived" (NEW) and "This week" rows from Sonarr's history and calendars; cached 5 minutes.
    A slow or missing Sonarr / Radarr just leaves its part out."""
    if time.time() - _week_cache["at"] < 300:
        return _week_cache["rows"]
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone().date()
    start, end = (today - dt.timedelta(days=1)).isoformat(), (today + dt.timedelta(days=upcoming.WEEK_DAYS + 1)).isoformat()

    async def safe(coro, empty):
        try:
            return await asyncio.wait_for(coro, timeout=8)
        except Exception:  # noqa: BLE001
            return empty
    if sonarr.enabled:
        await _recent_imports()
    records = _imports_cache.get("records") or []
    eps, movies, mcal = await asyncio.gather(
        safe(sonarr.get("/calendar", start=start, end=end, unmonitored="false", includeSeries="true"), []) if sonarr.enabled else _none([]),
        safe(radarr.get("/movie"), []) if radarr.enabled else _none([]),
        safe(radarr.get("/calendar", start=start, end=end, unmonitored="false"), []) if radarr.enabled else _none([]))
    # only the few series that got something in the last days (never the whole history's series: heavy for Sonarr)
    since = now.timestamp() - (upcoming.ARRIVED_DAYS + 1) * 86400
    sids = list(dict.fromkeys(r["seriesId"] for r in records if _ts(r.get("date")) >= since))[:20]
    found = await asyncio.gather(*(safe(sonarr.get(f"/series/{sid}"), None) for sid in sids))
    series = {sid: x for sid, x in zip(sids, found) if isinstance(x, dict)}
    rows = []
    arrived = upcoming.just_arrived(records, series, movies or [], series_card, movie_card, now)
    if arrived:
        rows.append({"key": "just_arrived", "title": "Just arrived", "subtitle": "New on your server in the last 3 days",
                     "style": "wide", "items": arrived})
    week = upcoming.this_week(eps or [], mcal or [], series_card, movie_card, today)
    if week:
        rows.append({"key": "this_week", "title": "This week", "subtitle": "Coming to your server in the next 7 days",
                     "style": "wide", "items": week})
    _week_cache.update(at=time.time(), rows=rows)
    return rows


async def _none(v):
    return v


# ------------------------------------------------------------------ collections

_colls_cache: dict[str, Any] = {"at": 0.0, "rows": []}


async def _collection_page(cid: int, library=None) -> dict:
    coll = await tmdb.get(f"/collection/{cid}", ttl=colls.COLLECTION_TTL)
    library = library or await discovery.library_index(radarr, sonarr)
    return colls.page(coll, lambda p: discovery.tmdb_card(p, "movie", library), dt.date.today())


async def _collection_rows() -> list[dict]:
    """Home's "Complete the collection": collections you've started (from Radarr) with films still missing.
    Rebuilt every 6 hours (and after Get the missing ones); TMDB answers are kept a week."""
    if time.time() - _colls_cache["at"] < 6 * 3600:
        return _colls_cache["rows"]
    rows: list[dict] = []
    if radarr.enabled and tmdb.enabled:
        try:
            movies, library = await asyncio.gather(radarr.get("/movie"), discovery.library_index(radarr, sonarr))
            have = colls.library_collections(movies or [])
            ids = sorted(have, key=lambda c: -have[c])[:colls.LOOKUP_MAX]
            gate = asyncio.Semaphore(6)

            async def one(cid):
                async with gate:
                    return await _collection_page(cid, library)
            pages = [p for p in await asyncio.gather(*(one(c) for c in ids), return_exceptions=True) if isinstance(p, dict)]
            items = colls.home_row(pages)
            if items:
                rows = [{"key": "collections", "title": "Complete the collection",
                         "subtitle": "Films missing from collections you've started", "style": "wide", "items": items}]
        except Exception:  # noqa: BLE001 - Home loads without it; tried again in 30 minutes, not on every Home
            _colls_cache["at"] = time.time() - 6 * 3600 + 1800
            return _colls_cache["rows"]
    _colls_cache.update(at=time.time(), rows=rows)
    return rows


@app.get("/api/collection/{cid}", dependencies=auth)
async def collection(cid: int, request: Request):
    """A collection's page: its films in order, which are on your server, which are missing."""
    if not tmdb.enabled:
        raise HTTPException(404, "Add a free TMDB key on the bridge setup page to see collections")
    out = await _collection_page(cid)
    if _is_kids(request):
        out["items"] = _kids_only(out["items"])
        out["missing"] = []
    return out


@app.post("/api/collection/{cid}/get", dependencies=can_request)
async def collection_get(cid: int, request: Request):
    """Get the missing ones: every released film of the collection that isn't here is added to Radarr and searched
    for (each shows under your requests like any other). Nothing is ever removed."""
    if not radarr.enabled or not tmdb.enabled:
        raise HTTPException(400, "Collections need Radarr and a TMDB key")
    p = await _collection_page(cid)
    u = _user(request)
    got = []
    for m in p["missing"]:
        try:
            await make_request(RequestBody(type="movie", tmdbId=m["tmdbId"], by=(u or {}).get("name") or ""))
            got.append(m["title"])
        except HTTPException:
            continue
    _colls_cache["at"] = 0
    if got:
        actlog.log("bridge", "requests", f"{p['title']}: asked for {len(got)} missing film(s): " + ", ".join(got))
    return {"requested": got, "title": p["title"]}


def _new_badge(series: dict, imp: dict | None) -> str | None:
    """'New · Season 3' when an existing series got episodes in the last 14 days."""
    if not imp or not imp["seasons"]:
        return None
    added = _ts(series.get("added"))
    if added and imp["at"] - added < 2 * 86400:  # the whole series is new, not a new season
        return None
    seasons = sorted(imp["seasons"])
    return "New · Season " + ", ".join(map(str, seasons)) if len(seasons) <= 2 else "New episodes"


@app.get("/api/library", dependencies=auth)
async def library(request: Request):
    imports = await _recent_imports() if sonarr.enabled else {}

    async def load(client: ArrClient, path: str, card):
        if not client.enabled:
            return [], []
        data, roots = await asyncio.gather(client.get(path), libs.roots(client))
        data.sort(key=lambda m: m.get("added") or "", reverse=True)
        labels = {r["path"]: r["label"] for r in roots}
        out = []
        for x in data:
            c = card(x)
            root = libs.item_root(x, roots)
            c["rootFolder"] = root
            c["library"] = labels.get(root)
            # When it last got something new: a movie's file, or a series' newest imported episode.
            if c["type"] == "movie":
                c["addedAt"] = _ts((x.get("movieFile") or {}).get("dateAdded")) or _ts(x.get("added"))
            else:
                imp = imports.get(x.get("id"))
                c["addedAt"] = max(imp["at"] if imp else 0, _ts(x.get("added")))
                c["badge"] = _new_badge(x, imp)
            out.append(c)
        return out, libs.public(roots)

    (m, mroots), (s, sroots) = await asyncio.gather(
        load(radarr, "/movie", movie_card), load(sonarr, "/series", series_card)
    )
    if _is_kids(request):  # Kids accounts: only the kids libraries
        m = [x for x in m if x.get("rootFolder") and libs.is_kids_folder(x["rootFolder"])]
        s = [x for x in s if x.get("rootFolder") and libs.is_kids_folder(x["rootFolder"])]
        mroots = [r for r in mroots if r.get("kids")]
        sroots = [r for r in sroots if r.get("kids")]
    await artfill.fill(tmdb, m + s)  # no empty tiles: missing pictures/plot come from TMDB
    return {"movies": m, "series": s, "movieRoots": mroots, "seriesRoots": sroots}


@app.get("/api/search", dependencies=auth)
async def search(q: str, request: Request):
    q = q.strip()
    if not q:
        return {"movies": [], "series": [], "people": []}

    async def movies():
        if not radarr.enabled:
            return []
        return [movie_card(m) for m in (await radarr.get("/movie/lookup", term=q))[:40] if m.get("tmdbId")]

    async def series():
        if not sonarr.enabled:
            return []
        return [series_card(s) for s in (await sonarr.get("/series/lookup", term=q))[:40] if s.get("tvdbId")]

    async def people():
        return await tmeta.search_people(tmdb, q) if tmdb.enabled else []

    imdb = re.search(r"\btt\d{5,}\b", q)
    if imdb and tmdb.enabled:  # an IMDb id or link: that exact title
        try:
            hit = await discovery.by_imdb(tmdb, radarr, sonarr, imdb.group(0))
            out = {**hit, "people": []}
            return _kids_only(out) if _is_kids(request) else out
        except Exception:  # noqa: BLE001 — fall back to a normal search
            pass

    m, s, p = await asyncio.gather(movies(), series(), people(), return_exceptions=True)
    out = {
        "movies": [] if isinstance(m, Exception) else m,
        "series": [] if isinstance(s, Exception) else s,
        "people": [] if isinstance(p, Exception) else p,
    }
    await artfill.fill(tmdb, out["movies"] + out["series"])
    return _kids_only(out) if _is_kids(request) else out


_home_cache: dict[str, tuple[float, dict]] = {}


@app.get("/api/discover", dependencies=auth)
async def discover(request: Request, refresh: bool = False):
    if refresh:
        _week_cache["at"] = 0
    if refresh:
        _colls_cache["at"] = 0
    home, week, coll = await asyncio.gather(_discover(refresh), _week_rows(), _collection_rows())
    data = _arrange_home({**home, "rows": week + coll + home.get("rows", [])})
    if not _is_kids(request):
        return data
    kids = _kids_only(data)  # Kids accounts: family titles only, empty rows dropped
    kids["rows"] = [r for r in kids.get("rows", []) if r.get("items")]
    return kids


def _arrange_home(data: dict) -> dict:
    """Home's rows in the order chosen in Control, hidden ones left out (applied per request: a change shows at
    once). Rows of the same kind (the streaming services, the genres…) stay together in their own order."""
    order = cfg.home_rows(settings.home_rows)
    pos = {k: i for i, (k, _) in enumerate(order)}
    hidden = {k for k, shown in order if not shown}
    rows = [r for r in data.get("rows", []) if r.get("key") not in hidden]
    rows.sort(key=lambda r: pos.get(r.get("key"), len(pos)))       # stable: same-kind rows keep their order
    return {**data, "rows": [{k: v for k, v in r.items() if k != "key"} for r in rows]}


async def _discover(refresh: bool = False):
    """Netflix-style home: hero banners + rows that rotate daily (TMDB + Radarr recommendations)."""
    hit = _home_cache.get("home")
    if hit and not refresh and hit[0] > time.time() and hit[1].get("date") == discovery._today():
        return hit[1]
    data = await discovery.build_home(tmdb, radarr, sonarr)
    _home_cache["home"] = (time.time() + 20 * 60, data)
    return data


@app.get("/api/explore/options", dependencies=auth)
async def explore_options():
    return discovery.explore_options()


@app.get("/api/explore", dependencies=auth)
async def explore(request: Request, kind: str = "movie", sort: str = "popular", genre: int | None = None,
                  decade: int | None = None, rating: float | None = None, service: int | None = None, page: int = 1):
    """What to watch: everything on TMDB with JustWatch-style filters (genre, decade, rating, popular on a service)."""
    if not tmdb.enabled:
        raise HTTPException(404, "Add a free TMDB key on the bridge setup page to explore")
    out = await discovery.explore(tmdb, radarr, sonarr, kind, sort, genre, decade, rating, service, page)
    return _kids_only(out) if _is_kids(request) else out


@app.get("/api/meta/{kind}/{tmdb_id}", dependencies=auth)
async def meta(kind: str, tmdb_id: int):
    """Cast, crew, trailers, tagline, IMDb id… for a detail page (kind: movie | tv)."""
    if kind not in ("movie", "tv"):
        raise HTTPException(404, "kind must be movie or tv")

    async def more_ratings():
        # Rotten Tomatoes, Metacritic, Letterboxd… (MDBList key on the setup page). Never holds up the page.
        try:
            return await asyncio.wait_for(mdblist.fetch(kind, tmdb_id), timeout=6)
        except Exception:  # noqa: BLE001
            return []
    if not tmdb.enabled:
        return {"tmdbId": tmdb_id, "cast": [], "crew": [], "trailers": [], "available": False,
                "ratings": await more_ratings()}
    base, extra = await asyncio.gather(
        tmeta.movie_meta(tmdb, tmdb_id) if kind == "movie" else tmeta.tv_meta(tmdb, tmdb_id), more_ratings())
    return {**base, "available": True, "ratings": extra}


@app.post("/api/movie/{tmdb_id}/refresh", dependencies=auth)
async def movie_refresh(tmdb_id: int):
    """Refresh metadata: Radarr re-reads TMDB (title, images, file info) and cached TMDB data is dropped."""
    tmdb.forget(f"/movie/{tmdb_id}")
    _home_cache.clear()
    m = await _movie_in_library(tmdb_id)
    if m:
        await radarr.command("RefreshMovie", movieIds=[m["id"]])
    return {"ok": True, "inLibrary": bool(m)}


@app.post("/api/series/{tvdb_id}/refresh", dependencies=auth)
async def series_refresh(tvdb_id: int, tmdb_id: int | None = None):
    if tmdb_id:
        tmdb.forget(f"/tv/{tmdb_id}")
    _home_cache.clear()
    s = await _series_in_library(tvdb_id)
    if s:
        await sonarr.command("RefreshSeries", seriesId=s["id"])
    return {"ok": True, "inLibrary": bool(s)}


@app.get("/api/more/company/{kind}/{company_id}", dependencies=auth)
async def more_company(kind: str, company_id: int, request: Request, network: bool = False):
    if not tmdb.enabled or kind not in ("movie", "tv"):
        return {"items": []}
    library = await discovery.library_index(radarr, sonarr)
    out = {"items": await tmeta.more_from_company(tmdb, kind, company_id, library, network)}
    return _kids_only(out) if _is_kids(request) else out


@app.get("/api/reviews/{kind}/{tmdb_id}", dependencies=auth)
async def get_reviews(kind: str, tmdb_id: int):
    if not tmdb.enabled or kind not in ("movie", "tv"):
        return {"reviews": []}
    try:
        return {"reviews": await tmeta.reviews(tmdb, kind, tmdb_id)}
    except Exception:  # noqa: BLE001 - optional section
        return {"reviews": []}


@app.get("/api/person/{person_id}", dependencies=auth)
async def person(person_id: int, request: Request):
    """Actor / director page: photo, biography and filmography."""
    if not tmdb.enabled:
        raise HTTPException(404, "Add a TMDB key on the bridge setup page to see cast details")
    library = await discovery.library_index(radarr, sonarr)
    out = await tmeta.person(tmdb, person_id, library)
    return _kids_only(out) if _is_kids(request) else out


@app.get("/api/similar/{kind}/{tmdb_id}", dependencies=auth)
async def similar(kind: str, tmdb_id: int, request: Request):
    if kind not in ("movie", "tv"):
        raise HTTPException(404, "kind must be movie or tv")
    try:
        out = {"items": await discovery.similar(tmdb, radarr, sonarr, kind, tmdb_id)}
        return _kids_only(out) if _is_kids(request) else out
    except Exception:  # noqa: BLE001 - optional row, never break the detail page
        return {"items": []}


@app.get("/api/series/tmdb/{tmdb_id}", dependencies=auth)
async def series_by_tmdb(tmdb_id: int):
    """Series cards from TMDB rows only know the TMDB id; Sonarr needs the TVDB id."""
    tvdb = await tmdb.tvdb_id(tmdb_id) if tmdb.enabled else None
    if not tvdb:
        raise HTTPException(404, "This series has no TVDB id, so Sonarr can't manage it")
    return await series_detail(tvdb)


# --------------------------------------------------------------------------- movies

async def _movie_in_library(tmdb_id: int) -> dict | None:
    data = await radarr.get("/movie", tmdbId=tmdb_id)
    return data[0] if data else None


async def _movie_lookup(tmdb_id: int) -> dict:
    m = await _movie_in_library(tmdb_id)
    if m:
        return m
    m = await radarr.get("/movie/lookup/tmdb", tmdbId=tmdb_id)
    if not m:
        raise HTTPException(404, "Movie not found")
    return m


async def _ensure_movie(tmdb_id: int, root: str | None = None) -> dict:
    """Add the movie to Radarr (monitored, no automatic search) if it is not there yet.

    root: library folder chosen in the app; default = kids folder for family titles, else the default."""
    m = await _movie_lookup(tmdb_id)
    if m.get("id"):
        return m
    default_root, profile = await radarr.default_root_and_profile(settings.radarr_root, settings.radarr_profile)
    roots = await libs.roots(radarr)
    if root and not any(r["path"] == root.rstrip("/") for r in roots):
        raise HTTPException(400, f"{root} is not a Radarr root folder")
    root = root or libs.suggest(m, roots, settings.radarr_root) or default_root
    body = {
        **m,
        "qualityProfileId": profile,
        "rootFolderPath": root,
        "monitored": True,
        "minimumAvailability": "released",
        "addOptions": {"searchForMovie": False},
    }
    body.pop("id", None)
    return await radarr.post("/movie", body)


def _file_info(f: dict | None) -> dict | None:
    """'2160p · HEVC · HDR10 · EAC3 Atmos 5.1 · 18.2 GB' style info for the detail page."""
    if not f:
        return None
    mi = f.get("mediaInfo") or {}
    q = ((f.get("quality") or {}).get("quality") or {}).get("name")
    ch = mi.get("audioChannels")
    return {
        "quality": q,
        "resolution": mi.get("resolution"),
        "videoCodec": mi.get("videoCodec"),
        "hdr": mi.get("videoDynamicRangeType") or mi.get("videoDynamicRange") or None,
        "audio": " ".join(x for x in (mi.get("audioCodec"), f"{ch:g}" if isinstance(ch, (int, float)) else None) if x),
        "audioLanguages": mi.get("audioLanguages"),
        "subtitles": mi.get("subtitles"),
        "size": f.get("size"),
        "releaseGroup": f.get("releaseGroup"),
    }


@app.get("/api/movie/{tmdb_id}", dependencies=auth)
async def movie_detail(tmdb_id: int):
    m = await _movie_lookup(tmdb_id)
    card = movie_card(m)
    roots = await libs.roots(radarr)
    card["roots"] = libs.public(roots)
    card["rootFolder"] = libs.item_root(m, roots) if m.get("id") else libs.suggest(m, roots, settings.radarr_root)
    card["certification"] = m.get("certification")
    card["studio"] = m.get("studio")
    card["imdbId"] = m.get("imdbId")
    card["imdbRating"] = ((m.get("ratings") or {}).get("imdb") or {}).get("value")
    card["file"] = _file_info(m.get("movieFile"))
    card["status"] = await movie_status(tmdb_id) if m.get("id") else _none_status()
    await artfill.fill(tmdb, [card])
    return card


@app.get("/api/movie/{tmdb_id}/releases", dependencies=auth)
async def movie_releases(tmdb_id: int, root: str | None = None):
    if existing := await _existing_movie(tmdb_id):
        raise _duplicate(existing)   # on the server / downloading: nothing to choose
    m = await _ensure_movie(tmdb_id, root)
    rows = [release_row(r) for r in await radarr.releases(movieId=m["id"])]
    return _limited_list(sort_releases(rows))


def _bridge_picks() -> bool:
    """The bridge searches and chooses the release itself (instead of Radarr/Sonarr's own pick) when there is a
    quality limit or a preferred audio language."""
    return quality.limited(settings.quality_range) or bool(settings.audio_language)


def _limited_list(rows: list[dict]) -> dict:
    """Only releases within the download quality limit (setup page); says how many were left out."""
    keep, hidden = quality.filter_rows(rows, settings.quality_range)
    return {"releases": keep, "hidden": hidden, "limit": quality.label(settings.quality_range)
            if quality.limited(settings.quality_range) else ""}


# Automatic downloads within the quality limit: the bridge searches, keeps 720p–1080p (or the chosen limit)
# and grabs the best one itself, instead of letting Radarr/Sonarr pick with their own profile (which may be 4K).
_auto_running: set[tuple[str, int]] = set()
_auto_failed: dict[tuple[str, int], str] = {}


async def _auto_pick(key: tuple[str, int], search, grab, season_pack: bool = False) -> None:
    _auto_running.add(key)
    _auto_failed.pop(key, None)
    try:
        found = await search()
        rows = [release_row(r) for r in found]
        for row, raw in zip(rows, found):
            row["fullSeason"] = bool(raw.get("fullSeason"))
        pref = settings.audio_language
        best = quality.pick(rows, settings.quality_range, season_pack, prefer=(lambda r: audio.matches(r, pref)) if pref else None)
        if best is None:
            _auto_failed[key] = (f"No {quality.label(settings.quality_range)} release found"
                                 f" ({len(rows)} other{'s' if len(rows) != 1 else ''}). Try Choose stream later.")
            _searching.pop(key, None)
            return
        await grab(best)
        _searching[key] = time.monotonic()   # the download shows up in the queue in a moment
    except Exception as e:  # noqa: BLE001 - reported on the status line
        _auto_failed[key] = f"Automatic search failed: {e}"
        _searching.pop(key, None)
    finally:
        _auto_running.discard(key)


def _start_auto(key: tuple[str, int], search, grab, season_pack: bool = False) -> None:
    if key in _auto_running:
        return
    _searching[key] = time.monotonic()
    asyncio.get_running_loop().create_task(_auto_pick(key, search, grab, season_pack))


class Grab(BaseModel):
    guid: str
    indexerId: int


# --------------------------------------------------------------------------- no duplicate downloads

def _queue_info(q: dict | None) -> dict | None:
    if not q:
        return None
    size = q.get("size") or 0
    done = 1 - (q.get("sizeleft") or 0) / size if size else 0.0
    return {"state": "downloading", "release": q.get("title"), "progress": round(done, 3)}


async def _existing_movie(tmdb_id: int) -> dict | None:
    """What is already there for this movie: on disk, or downloading. None = nothing yet."""
    m = await _movie_in_library(tmdb_id)
    if not m:
        return None
    if m.get("hasFile"):
        return {"state": "ready", "release": (m.get("movieFile") or {}).get("relativePath"), "progress": 1.0}
    return _queue_info(_best_queue_item(await radarr.queue_details(movieId=m["id"])))


async def _existing_episode(episode_id: int) -> dict | None:
    e = await _episode(episode_id)
    if e.get("hasFile"):
        return {"state": "ready", "release": None, "progress": 1.0}
    queue = [q for q in await sonarr.queue_details(episodeIds=episode_id) if q.get("episodeId") in (None, episode_id)]
    return _queue_info(_best_queue_item(queue))


async def _existing_season(e: dict) -> dict | None:
    """A whole-season pack would download again the episodes of this season that are already there."""
    eps = await sonarr.get("/episode", seriesId=e["seriesId"], seasonNumber=e["seasonNumber"]) or []
    have = sum(1 for x in eps if x.get("hasFile"))
    queued = await sonarr.queue_details(seriesId=e["seriesId"])
    busy = sum(1 for q in queued if (q.get("seasonNumber") == e["seasonNumber"]
                                     or (q.get("episode") or {}).get("seasonNumber") == e["seasonNumber"]))
    if have or busy:
        return {"state": "season", "have": have, "busy": busy}
    return None


def _duplicate(existing: dict) -> HTTPException:
    """Never a second copy: a title on the server or downloading can't be downloaded again from the apps
    (that filled the disk with 2, 3… versions). To replace a file, delete it in Radarr/Sonarr first."""
    if existing["state"] == "ready":
        msg = "Already on your server."
    elif existing["state"] == "season":
        parts = [f"{existing['have']} on the server"] if existing["have"] else []
        parts += [f"{existing['busy']} downloading"] if existing["busy"] else []
        msg = f"Some episodes of this season are already there ({', '.join(parts)}): choose single episodes instead."
    else:
        msg = f"Already downloading ({existing['progress']:.0%}): {existing.get('release') or 'a release'}."
    return HTTPException(409, msg)


@app.get("/api/{kind}/{item_id:int}/existing", dependencies=auth)
async def existing_download(kind: str, item_id: int):
    if kind not in ("movie", "episode"):
        raise HTTPException(400, "kind must be movie or episode")
    return {"existing": await (_existing_movie(item_id) if kind == "movie" else _existing_episode(item_id))}


@app.post("/api/movie/{tmdb_id}/grab", dependencies=can_request)
async def movie_grab(tmdb_id: int, body: Grab, root: str | None = None, force: bool = False):
    """Download the release you picked. Refuses (409) when the movie is already downloading or on disk (always:
    `force` from older apps is ignored), so there is never a second copy."""
    if existing := await _existing_movie(tmdb_id):
        raise _duplicate(existing)
    m = await _ensure_movie(tmdb_id, root)
    await radarr.grab(body.guid, body.indexerId)
    _searching[("movie", m["id"])] = time.monotonic()
    return {"ok": True}


@app.post("/api/movie/{tmdb_id}/auto", dependencies=can_request)
async def movie_auto(tmdb_id: int, root: str | None = None):
    """Let Radarr pick the best release using your quality profile. Does nothing if it is already downloading
    or on disk (Play simply waits for / plays that one)."""
    if existing := await _existing_movie(tmdb_id):
        return {"ok": True, "already": existing}
    m = await _ensure_movie(tmdb_id, root)
    if _bridge_picks():
        _start_auto(("movie", m["id"]), lambda: radarr.releases(movieId=m["id"]),
                    lambda r: radarr.grab(r["guid"], r["indexerId"]))
        return {"ok": True, "limit": quality.label(settings.quality_range)}
    await radarr.command("MoviesSearch", movieIds=[m["id"]])
    _searching[("movie", m["id"])] = time.monotonic()
    return {"ok": True}


async def _movie_source(tmdb_id: int) -> tuple[streaming.Source | None, dict | None, dict | None]:
    m = await _movie_in_library(tmdb_id)
    if not m:
        return None, None, None
    if m.get("hasFile") and m.get("movieFile"):
        f = m["movieFile"]
        return streaming.library_source(f["path"], f.get("size") or 0), None, m
    queue = await radarr.queue_details(movieId=m["id"])
    item = _best_queue_item(queue)
    if item and item.get("protocol") == "torrent" and item.get("downloadId") and qbit.enabled:
        src = await streaming.torrent_source(qbit, item["downloadId"])
        return src, item, m
    return None, item, m


@app.get("/api/movie/{tmdb_id}/status", dependencies=auth)
async def movie_status(tmdb_id: int):
    src, item, m = await _movie_source(tmdb_id)
    st = await _status("movie", m["id"], src, item, f"/stream/movie/{tmdb_id}") if m else _none_status()
    return await _with_burn("movie", tmdb_id, st)


@app.api_route("/stream/movie/{tmdb_id}", methods=["GET", "HEAD"], dependencies=auth)
async def stream_movie(tmdb_id: int, request: Request):
    src, _, _ = await _movie_source(tmdb_id)
    if not src and burns.get(f"movie:{tmdb_id}"):
        return await burn_stream("movie", tmdb_id, request)          # not in the library: its Watch & burn
    if not src:
        raise HTTPException(404, "Nothing playable yet for this movie")
    if src.torrent:
        await qbit.ensure_streaming_mode(src.torrent.hash, src.torrent.file_index)
    return await streaming.serve(src, request, qbit)


EXTRA_DIRS = {"extras": "Extra", "featurettes": "Featurette", "behind the scenes": "Behind the scenes",
              "deleted scenes": "Deleted scene", "interviews": "Interview", "scenes": "Scene", "shorts": "Short",
              "trailers": "Trailer", "other": "Extra"}
VIDEO_EXT = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".webm")


def _extras(movie_file: str) -> list[dict]:
    """Extras next to the film, in the usual folders (Extras, Featurettes, Behind The Scenes, Deleted Scenes…):
    [{n, title, kind, size, path}]. Only video files inside the film's own folder are listed (and can be played)."""
    import os
    folder = _os_path.dirname(settings.map_path(movie_file))
    out = []
    try:
        subs_ = sorted(os.listdir(folder))
    except OSError:
        return []
    for d in subs_:
        kind = EXTRA_DIRS.get(d.lower())
        full = _os_path.join(folder, d)
        if not kind or not _os_path.isdir(full):
            continue
        for f in sorted(os.listdir(full)):
            p = _os_path.join(full, f)
            if f.lower().endswith(VIDEO_EXT) and _os_path.isfile(p):
                out.append({"n": len(out), "title": _os_path.splitext(f)[0].replace(".", " ").replace("_", " "),
                            "kind": kind, "size": _os_path.getsize(p), "path": p})
    return out[:40]


@app.get("/api/movie/{tmdb_id}/versions", dependencies=auth)
async def movie_versions(tmdb_id: int):
    """Versions and extras (details page): the film's file (quality, size, picture and sound) and its extras."""
    m = await _movie_in_library(tmdb_id)
    f = (m or {}).get("movieFile") if m and m.get("hasFile") else None
    if not f:
        return {"versions": [], "extras": []}
    mi = f.get("mediaInfo") or {}
    v = {"quality": ((f.get("quality") or {}).get("quality") or {}).get("name") or "", "size": f.get("size") or 0,
         "resolution": mi.get("resolution") or "", "video": mi.get("videoCodec") or "",
         "hdr": mi.get("videoDynamicRangeType") or mi.get("videoDynamicRange") or "",
         "audio": " ".join(x for x in (mi.get("audioCodec") or "", str(mi.get("audioChannels") or "")) if x),
         "edition": f.get("edition") or "", "languages": [x.get("name") for x in f.get("languages") or [] if x.get("name")]}
    ex = await asyncio.to_thread(_extras, f.get("path") or "")
    return {"versions": [v], "extras": [{k: e[k] for k in ("n", "title", "kind", "size")} for e in ex]}


@app.api_route("/stream/extra/{tmdb_id}/{n}", methods=["GET", "HEAD"], dependencies=auth)
async def stream_extra(tmdb_id: int, n: int, request: Request):
    m = await _movie_in_library(tmdb_id)
    f = (m or {}).get("movieFile") if m and m.get("hasFile") else None
    ex = await asyncio.to_thread(_extras, (f or {}).get("path") or "") if f else []
    if not 0 <= n < len(ex):
        raise HTTPException(404, "No such extra")
    e = ex[n]
    return await streaming.serve(streaming.Source(candidates=[e["path"]], size=e["size"], name=_os_path.basename(e["path"])), request, qbit)


# --------------------------------------------------------------------------- series

async def _series_in_library(tvdb_id: int) -> dict | None:
    data = await sonarr.get("/series", tvdbId=tvdb_id)
    # Older Sonarr ignores the filter, so filter here too.
    data = [s for s in (data or []) if s.get("tvdbId") == tvdb_id]
    return data[0] if data else None


async def _series_lookup(tvdb_id: int) -> dict:
    s = await _series_in_library(tvdb_id)
    if s:
        return s
    found = await sonarr.get("/series/lookup", term=f"tvdb:{tvdb_id}")
    if not found:
        raise HTTPException(404, "Series not found")
    return found[0]


@app.post("/api/series/{tvdb_id}/add", dependencies=can_request)
async def series_add(tvdb_id: int, root: str | None = None):
    """Add the series to Sonarr *without* monitoring or downloading anything,
    so its episode list is available. Nothing is downloaded until you pick an episode."""
    s = await _series_lookup(tvdb_id)
    if s.get("id"):
        return series_card(s)
    default_root, profile = await sonarr.default_root_and_profile(settings.sonarr_root, settings.sonarr_profile)
    roots = await libs.roots(sonarr)
    if root and not any(r["path"] == root.rstrip("/") for r in roots):
        raise HTTPException(400, f"{root} is not a Sonarr root folder")
    root = root or libs.suggest(s, roots, settings.sonarr_root) or default_root
    body = {
        **s,
        "qualityProfileId": profile,
        "rootFolderPath": root,
        "monitored": True,
        "seasonFolder": True,
        "addOptions": {
            "monitor": "none",
            "searchForMissingEpisodes": False,
            "searchForCutoffUnmetEpisodes": False,
        },
    }
    body.pop("id", None)
    try:  # Sonarr v3 still needs a language profile
        langs = await sonarr.get("/languageprofile")
        if langs:
            body["languageProfileId"] = langs[0]["id"]
    except ArrError:
        pass
    return series_card(await sonarr.post("/series", body))


@app.get("/api/series/{tvdb_id}", dependencies=auth)
async def series_detail(tvdb_id: int):
    s = await _series_lookup(tvdb_id)
    card = series_card(s)
    card["network"] = s.get("network")
    roots = await libs.roots(sonarr)
    card["roots"] = libs.public(roots)
    card["rootFolder"] = libs.item_root(s, roots) if s.get("id") else libs.suggest(s, roots, settings.sonarr_root)
    card["imdbId"] = s.get("imdbId")
    if not card.get("tmdbId") and tmdb.enabled:
        try:
            card["tmdbId"] = await tmeta.tv_tmdb_id(tmdb, tvdb_id)
        except Exception:  # noqa: BLE001
            pass
    await artfill.fill(tmdb, [card])
    card["seasons"] = []
    if not s.get("id"):
        card["seasons"] = [
            {"seasonNumber": x["seasonNumber"], "episodes": []}
            for x in s.get("seasons") or [] if x["seasonNumber"] > 0
        ]
        return card
    episodes = await sonarr.get("/episode", seriesId=s["id"], includeImages="true")
    queue = await sonarr.queue_details(seriesId=s["id"])
    downloading = {q.get("episodeId") for q in queue}
    seasons: dict[int, list] = {}
    for e in sorted(episodes, key=lambda e: (e["seasonNumber"], e["episodeNumber"])):
        seasons.setdefault(e["seasonNumber"], []).append({
            "id": e["id"],
            "seasonNumber": e["seasonNumber"],
            "episodeNumber": e["episodeNumber"],
            "title": e.get("title") or f"Episode {e['episodeNumber']}",
            "overview": e.get("overview") or "",
            "airDate": e.get("airDate"),
            "hasFile": bool(e.get("hasFile")),
            "downloading": e["id"] in downloading,
            "still": pick_image(e.get("images"), "screenshot"),
        })
    order = sorted(seasons, key=lambda n: (n == 0, n))  # specials last
    card["seasons"] = [{"seasonNumber": n, "episodes": seasons[n]} for n in order]
    return card


async def _episode(episode_id: int) -> dict:
    return await sonarr.get(f"/episode/{episode_id}")


@app.get("/api/episode/{episode_id}/releases", dependencies=auth)
async def episode_releases(episode_id: int, scope: str = "episode"):
    """scope=episode: releases for this episode. scope=season: whole-season packs (and anything else
    Sonarr finds for that season) — useful when nobody uploaded the single episode."""
    if scope == "season":
        e = await _episode(episode_id)
        if existing := await _existing_season(e):
            raise _duplicate(existing)
        found = await sonarr.releases(seriesId=e["seriesId"], seasonNumber=e["seasonNumber"])
        rows = [release_row(r) for r in found]
        for r, raw in zip(rows, found):
            r["fullSeason"] = bool(raw.get("fullSeason"))
        rows.sort(key=lambda r: not r.get("fullSeason"))
        return _limited_list(sort_releases(rows) if not any(r.get("fullSeason") for r in rows)
                else [r for r in sort_releases(rows) if r.get("fullSeason")] + [r for r in sort_releases(rows) if not r.get("fullSeason")])
    if existing := await _existing_episode(episode_id):
        raise _duplicate(existing)
    rows = [release_row(r) for r in await sonarr.releases(episodeId=episode_id)]
    return _limited_list(sort_releases(rows))


async def _monitor_episode(episode_id: int, whole_season: bool = False) -> None:
    ids = [episode_id]
    if whole_season:
        e = await _episode(episode_id)
        eps = await sonarr.get("/episode", seriesId=e["seriesId"], seasonNumber=e["seasonNumber"])
        ids = [x["id"] for x in eps or []] or ids
    await sonarr.put("/episode/monitor", {"episodeIds": ids, "monitored": True})


@app.post("/api/episode/{episode_id}/grab", dependencies=can_request)
async def episode_grab(episode_id: int, body: Grab, scope: str = "episode", force: bool = False):
    if existing := await _existing_episode(episode_id):
        raise _duplicate(existing)
    if scope == "season" and (existing := await _existing_season(await _episode(episode_id))):
        raise _duplicate(existing)
    await _monitor_episode(episode_id, whole_season=scope == "season")
    await sonarr.grab(body.guid, body.indexerId)
    _searching[("episode", episode_id)] = time.monotonic()
    return {"ok": True}


@app.post("/api/episode/{episode_id}/auto", dependencies=can_request)
async def episode_auto(episode_id: int, scope: str = "episode"):
    if scope != "season" and (existing := await _existing_episode(episode_id)):
        return {"ok": True, "already": existing}
    if _bridge_picks():
        await _monitor_episode(episode_id, whole_season=scope == "season")
        _start_episode_auto(episode_id, scope == "season", await _episode(episode_id) if scope == "season" else None)
        return {"ok": True, "limit": quality.label(settings.quality_range)}
    if scope == "season":
        e = await _episode(episode_id)
        await _monitor_episode(episode_id, whole_season=True)
        await sonarr.command("SeasonSearch", seriesId=e["seriesId"], seasonNumber=e["seasonNumber"])
    else:
        await _monitor_episode(episode_id)
        await sonarr.command("EpisodeSearch", episodeIds=[episode_id])
    _searching[("episode", episode_id)] = time.monotonic()
    return {"ok": True}


def _start_episode_auto(episode_id: int, season: bool, e: dict | None = None) -> None:
    if season and e:
        search = lambda: sonarr.releases(seriesId=e["seriesId"], seasonNumber=e["seasonNumber"])  # noqa: E731
    else:
        search = lambda: sonarr.releases(episodeId=episode_id)  # noqa: E731
    _start_auto(("episode", episode_id), search, lambda r: sonarr.grab(r["guid"], r["indexerId"]), season_pack=season)


# --------------------------------------------------------------------------- automatic intro / credits detection

_detect_store: detect.Store | None = None
_detect_queue: asyncio.PriorityQueue | None = None
_detect_state: dict = {"available": None, "current": None, "done": 0, "queued": {}, "problem": None,
                       "sweepAt": None}
PRIO_WATCH, PRIO_RECENT, PRIO_SWEEP, PRIO_MOVIES = 0, 1, 2, 3   # what you're watching first, the library last
_detect_seq = 0


def _store() -> detect.Store:
    global _detect_store
    if _detect_store is None:
        import os
        _detect_store = detect.Store(os.path.join(os.path.dirname(cfg.CONFIG_FILE) or ".", "detections.json"))
    return _detect_store


def _detect_on() -> bool:
    if settings.auto_detect.strip().lower() in ("off", "false", "0", "no"):
        return False
    if _detect_state["available"] is None:
        _detect_state["available"] = detect.available()
    return bool(_detect_state["available"])


async def _season_files(series_id: int, season: int) -> list[str]:
    eps = await sonarr.get("/episode", seriesId=series_id, seasonNumber=season) or []
    files = {f["id"]: f for f in await sonarr.get("/episodefile", seriesId=series_id) or []}
    out = []
    for e in sorted(eps, key=lambda e: e.get("episodeNumber", 0)):
        f = files.get(e.get("episodeFileId"))
        if e.get("hasFile") and f and f.get("path"):
            local = settings.map_path(f["path"])
            if local not in out:
                out.append(local)
    return out


def _queue(key: tuple, prio: int, force: bool = False) -> bool:
    global _detect_seq
    if not _detect_on() or _detect_queue is None:
        return False
    if _detect_state["current"] == key and not force:
        return True
    have = _detect_state["queued"].get(key)
    if have is not None and have <= prio and not force:
        return True
    _detect_state["queued"][key] = prio
    _detect_seq += 1
    _detect_queue.put_nowait((prio, _detect_seq, key, force))
    return True


def queue_season(series_id: int, season: int, force: bool = False, prio: int = PRIO_WATCH) -> bool:
    """Ask the background worker to analyze a season (returns False when detection is off)."""
    if season <= 0:
        return False
    return _queue(("season", series_id, season), prio, force)


def queue_movie(path: str | None, prio: int = PRIO_WATCH) -> bool:
    if not path or _store().get(path) is not None:
        return False
    return _queue(("movie", path), prio)


def _unreachable(files: list[str]) -> None:
    _detect_state["problem"] = (
        f"The bridge can't open {files[0]} — check the path mappings in the bridge setup (the bridge needs to see "
        "your media folders, read only is enough)")


async def _analyze_season(series_id: int, season: int, force: bool) -> None:
    import os
    files = await _season_files(series_id, season)
    paths = [p for p in files if os.path.isfile(p)]
    if files and not paths:
        _unreachable(files)
        return
    sig = "|".join(f"{p}:{os.path.getsize(p)}" for p in paths)
    skey = f"{series_id}:{season}"
    if not paths or (not force and _store().season_signature(skey) == sig):
        return
    refs: list[str] = []
    if len(paths) < 3:  # a short season: compare with the neighbouring seasons' episodes too
        for other, pick in ((season - 1, slice(-2, None)), (season + 1, slice(0, 2))):
            if other > 0:
                try:
                    refs += [p for p in (await _season_files(series_id, other))[pick] if os.path.isfile(p)]
                except Exception:  # noqa: BLE001
                    pass
    if len(paths) + len(refs) < 2:
        return
    results = await asyncio.to_thread(detect.analyze_season, paths, refs)
    st = _store()
    for p, rec in results.items():
        st.put(p, rec)
    st.mark_season(skey, sig)
    await asyncio.to_thread(st.save)
    _detect_state["problem"] = None
    _detect_state["done"] += 1


async def _analyze_movie(path: str) -> None:
    import os
    if not os.path.isfile(path):
        _unreachable([path])
        return
    rec = await asyncio.to_thread(detect.analyze_movie, path)
    st = _store()
    st.put(path, rec)  # an empty result is kept too: the movie isn't analyzed again until its file changes
    await asyncio.to_thread(st.save)
    _detect_state["done"] += 1


async def _detect_worker() -> None:
    while True:
        prio, _, key, force = await _detect_queue.get()
        if _detect_state["queued"].get(key) != prio:
            continue  # a stale copy: the same job was queued again with a higher priority (or already done)
        _detect_state["queued"].pop(key, None)
        _detect_state["current"] = key
        try:
            if key[0] == "season":
                await _analyze_season(key[1], key[2], force)
            else:
                await _analyze_movie(key[1])
        except Exception as e:  # noqa: BLE001 - one bad season must not stop the worker
            detect.log.warning("detection failed for %s: %s", key, e)
        finally:
            _detect_state["current"] = None


async def _detect_recent_loop() -> None:
    """Every 3 hours, analyze seasons that got new episodes recently (so intros are known before you watch)."""
    await asyncio.sleep(60)
    while True:
        try:
            if _detect_on() and sonarr.enabled:
                hist = await sonarr.get("/history", page=1, pageSize=200, sortKey="date", sortDirection="descending")
                cutoff = time.time() - 3 * 86400
                seen = set()
                for r in (hist or {}).get("records", []):
                    if r.get("eventType") not in ("downloadFolderImported", 3):
                        continue
                    try:
                        from datetime import datetime
                        when = datetime.fromisoformat(r["date"].replace("Z", "+00:00")).timestamp()
                    except (KeyError, ValueError):
                        continue
                    if when < cutoff or not r.get("episodeId"):
                        continue
                    e = await _episode(r["episodeId"])
                    k = (e["seriesId"], e["seasonNumber"])
                    if k not in seen:
                        seen.add(k)
                        queue_season(*k, prio=PRIO_RECENT)
        except Exception as e:  # noqa: BLE001
            detect.log.info("recent-season scan skipped: %s", e)
        await asyncio.sleep(3 * 3600)


async def _detect_sweep() -> int:
    """Queue every season and movie of the library (already analyzed ones are skipped quickly)."""
    n = 0
    if sonarr.enabled:
        for s in await sonarr.get("/series") or []:
            for se in s.get("seasons") or []:
                if se.get("seasonNumber", 0) > 0 and ((se.get("statistics") or {}).get("episodeFileCount") or 0) > 0:
                    n += queue_season(s["id"], se["seasonNumber"], prio=PRIO_SWEEP)
    if radarr.enabled:
        for m in await radarr.get("/movie") or []:
            f = m.get("movieFile") or {}
            if m.get("hasFile") and f.get("path"):
                n += queue_movie(settings.map_path(f["path"]), prio=PRIO_MOVIES)
    _detect_state["sweepAt"] = int(time.time())
    return n


async def _detect_sweep_loop() -> None:
    """The whole library, in the background at low priority: 5 minutes after start, then twice a day.
    Intros and credits are then known for everything before anyone presses play."""
    await asyncio.sleep(300)
    while True:
        hours = settings.detect_sweep_hours
        if hours and _detect_on():
            try:
                n = await _detect_sweep()
                actlog.log("bridge", "detection", f"Intro/credits library pass: {n} seasons/movies queued"
                             if n else "Intro/credits library pass: everything already known")
            except Exception as e:  # noqa: BLE001
                actlog.log("bridge", "detection", f"Intro/credits library pass skipped: {e}", "warning")
        # (Control: 0 = off; checked again every hour, so a change applies without a restart)
        slept = 0
        while slept < max(hours, 1) * 3600 and settings.detect_sweep_hours == hours:
            await asyncio.sleep(600)
            slept += 600


async def _start_detection() -> None:
    global _detect_queue
    _detect_queue = asyncio.PriorityQueue()
    asyncio.create_task(_detect_worker())
    asyncio.create_task(_detect_recent_loop())
    asyncio.create_task(_detect_sweep_loop())


@app.get("/api/detect/status", dependencies=auth)
async def detect_status():
    on = _detect_on()
    q = _detect_state["queued"]
    cur = _detect_state["current"]
    return {"enabled": on, "available": _detect_state["available"],
            "method": detect.method() if _detect_state["available"] else None,
            "current": list(cur) if cur else None, "queued": len(q),
            "queuedWatching": sum(1 for p in q.values() if p == PRIO_WATCH),
            "done": _detect_state["done"], "seasonsDone": _detect_state["done"],
            "known": len(_store().data["files"]), "problem": _detect_state["problem"],
            "sweepAt": _detect_state["sweepAt"]}


@app.post("/api/detect/episode/{episode_id}", dependencies=owner)
async def detect_episode_season(episode_id: int):
    """Analyze this episode's season again now (e.g. after new episodes arrived)."""
    e = await _episode(episode_id)
    if not queue_season(e["seriesId"], e["seasonNumber"], force=True):
        raise HTTPException(409, "Automatic detection is off or ffmpeg is missing on the bridge")
    return {"queued": True}


@app.post("/api/detect/library", dependencies=owner)
async def detect_library():
    """Analyze the whole library now (in the background, what you watch still goes first)."""
    if not _detect_on():
        raise HTTPException(409, "Automatic detection is off or ffmpeg is missing on the bridge")
    return {"queued": await _detect_sweep()}


# --------------------------------------------------------------------------- Watch & burn (Prowlarr2)

def _burn_key(kind: str, item_id: int) -> str:
    if kind not in ("movie", "episode"):
        raise HTTPException(404, "kind must be movie or episode")
    return f"{kind}:{item_id}"


async def _burn_query(kind: str, item_id: int) -> tuple[str, list[int], str, int | None, int | None]:
    """What to search Prowlarr2 for: "Title Year" (movies) or "Series S01E02" (episodes)."""
    if kind == "movie":
        title, year = "", None
        if tmdb.enabled:
            d = await tmdb.get(f"/movie/{item_id}", ttl=7 * 86400)
            title, year = d.get("title") or d.get("original_title") or "", (d.get("release_date") or "")[:4]
        if not title and radarr.enabled:
            got = await radarr.get("/movie", tmdbId=item_id)
            if got:
                title, year = got[0].get("title") or "", str(got[0].get("year") or "")
        if not title:
            raise HTTPException(404, "Movie not found")
        return f"{title} {year}".strip(), [2000], title, None, None
    e = await _episode(item_id)
    s = await sonarr.get(f"/series/{e['seriesId']}")
    se, ep = int(e.get("seasonNumber") or 0), int(e.get("episodeNumber") or 0)
    return f"{s.get('title', '')} S{se:02d}E{ep:02d}", [5000], f"{s.get('title', '')} · S{se:02d}E{ep:02d}", se, ep


_burn_links: dict[str, str] = {}      # release guid -> its download link (from the last searches)
_burn_rows: dict[str, list[dict]] = {}  # burn key -> the releases last listed (for ⚡ Fastest)
RACE_N, RACE_WINDOW, RACE_HEAD = 3, 45, 48 * 1024 * 1024
indexer_stats = burn_mod.IndexerStats(_os_path.join(_os_path.dirname(burn_mod.FILE) or ".", "burn-indexers.json"))


@app.get("/api/burn/{kind}/{item_id}/releases", dependencies=can_request)
async def burn_releases(kind: str, item_id: int):
    """Watch & burn: what Prowlarr2's (burning) indexers have for this movie / episode."""
    _burn_key(kind, item_id)
    query, cats, title, _, _ = await _burn_query(kind, item_id)
    name = title.split(" · ")[0]
    try:
        found = await prowlarr2.search(query, cats)
    except ProwlarrError as e:
        raise HTTPException(502, str(e))
    now = time.time()
    rows = []
    for r in found or []:
        if (r.get("protocol") or "torrent") != "torrent" or not burn_mod.title_matches(name, r.get("title") or ""):
            continue
        if r.get("guid"):
            _burn_links[r["guid"]] = r.get("magnetUrl") or r.get("downloadUrl") or ""
        pub = _ts(r.get("publishDate")) or now
        rows.append({"guid": r.get("guid"), "indexerId": r.get("indexerId"), "indexer": r.get("indexer"),
                     "title": r.get("title") or "", "size": r.get("size") or 0, "seeders": r.get("seeders"),
                     "leechers": r.get("leechers"), "quality": burn_mod.guess_quality(r.get("title") or ""),
                     "ageHours": round(max(0, now - pub) / 3600, 1), "infoHash": (r.get("infoHash") or "").lower() or None,
                     "approved": True, "rejections": [], **audio.describe({"title": r.get("title"), "languages": []})})
    rows.sort(key=lambda r: (-(r.get("seeders") or 0), -(r.get("size") or 0)))
    # left out when there's anything better: dead torrents (no seeders) and indexers that keep being slow
    alive = [r for r in rows if (r.get("seeders") or 0) > 0 and not indexer_stats.slow(r.get("indexer") or "")]
    rows = alive or rows
    rows.sort(key=lambda r: (-(r.get("seeders") or 0) * (0.5 + indexer_stats.score(r.get("indexer") or "")), -(r.get("size") or 0)))
    _burn_rows[_burn_key(kind, item_id)] = rows
    if len(rows) >= 2:
        best = rows[:RACE_N]
        rows = [{"guid": "auto", "indexerId": 0, "indexer": "streaminc", "title": f"⚡ Fastest: downloads the best {len(best)} "
                 "at once and keeps the quickest", "size": best[0].get("size") or 0, "seeders": best[0].get("seeders"),
                 "leechers": None, "quality": "⚡ Fastest", "ageHours": best[0].get("ageHours"), "infoHash": None,
                 "approved": True, "rejections": []}] + rows
    return _limited_list(rows)


class BurnBody(BaseModel):
    guid: str
    indexerId: int
    title: str = ""
    infoHash: str | None = None


@app.post("/api/burn/{kind}/{item_id}/start", dependencies=can_request)
async def burn_start(kind: str, item_id: int, body: BurnBody):
    """The bridge adds the release to the burn download client itself (Deluge / qBittorrent, its default folder);
    Prowlarr2's own grab is the fallback. Then it downloads in playback order with seeding off and plays while it
    downloads."""
    key = _burn_key(kind, item_id)
    _, _, title, season, episode = await _burn_query(kind, item_id)
    rows = _burn_rows.get(key) or []
    if body.guid == "auto":
        return await _burn_race(key, kind, item_id, title, season, episode, rows[:RACE_N])
    info_hash, err = body.infoHash, None
    link = _burn_links.get(body.guid)
    if link:
        try:
            got = await burn_dl().add(*(await prowlarr2.fetch(link)), settings.burn_category or None)
            info_hash = got or info_hash
        except (ProwlarrError, BurnClientError) as e:
            err = str(e)
    if not link or err:
        try:
            await prowlarr2.grab(body.guid, body.indexerId)
        except ProwlarrError as e:
            raise HTTPException(502, err or str(e))
    it = burns.start(key, title=title, release=body.title, info_hash=info_hash, season=season, episode=episode)
    it["indexer"] = next((r.get("indexer") for r in rows if r.get("guid") == body.guid), "") or ""
    burns.save()
    asyncio.create_task(_burn_measure_later(key))
    return {"ok": True, "stream": f"/stream/burn/{kind}/{item_id}"}


async def _burn_race(key, kind, item_id, title, season, episode, cands: list[dict]) -> dict:
    """⚡ Fastest: the best releases download at once; after RACE_WINDOW s (or as soon as one has enough to start
    playing) the one that got furthest is kept and the others are deleted (they're this burn's own)."""
    if not cands:
        raise HTTPException(409, "Search again first (the list is gone)")
    racers, errors = [], []
    for r in cands:
        try:
            h = await burn_dl().add(*(await prowlarr2.fetch(_burn_links.get(r["guid"]) or "")), settings.burn_category or None)
        except (ProwlarrError, BurnClientError) as e:
            errors.append(str(e))
            continue
        if h and h not in [x["hash"] for x in racers]:
            racers.append({"hash": h, "indexer": r.get("indexer") or "", "release": r.get("title") or ""})
            for f in (burn_dl().no_seeding, burn_dl().ensure_streaming_mode):
                try:
                    await f(h)
                except BurnClientError:
                    pass
    if not racers:
        raise HTTPException(502, errors[0] if errors else "None of the releases could be added")
    it = burns.start(key, title=title, release=racers[0]["release"], info_hash=racers[0]["hash"], season=season, episode=episode)
    it.update(state="downloading", indexer=racers[0]["indexer"], race=racers, raceStart=time.time())
    burns.save()
    asyncio.create_task(_burn_measure_later(key))
    return {"ok": True, "stream": f"/stream/burn/{kind}/{item_id}", "racing": len(racers)}


async def _burn_race_step(it: dict, force: bool = False) -> None:
    """Follow the race: the leader is the burn's download for now; settle when it's time (or forced: playback)."""
    race = it.get("race")
    if not race:
        return
    done = {}
    for r in race:
        try:
            t = await burn_dl().torrent(r["hash"])
        except BurnClientError:
            t = None
        done[r["hash"]] = float((t or {}).get("progress") or 0) * float((t or {}).get("size") or 0)
    lead = max(race, key=lambda r: done[r["hash"]])
    it.update(hash=lead["hash"], release=lead["release"], indexer=lead["indexer"])
    elapsed = max(1.0, time.time() - float(it.get("raceStart") or time.time()))
    if not (force or elapsed >= RACE_WINDOW or done[lead["hash"]] >= RACE_HEAD):
        burns.save()
        return
    arr = await _arr_download_ids()
    for r in race:
        indexer_stats.record(r["indexer"], r is lead, done[r["hash"]] / elapsed)
        if r is not lead and r["hash"] not in arr and "*unknown*" not in arr:
            try:
                await burn_dl().delete(r["hash"], files=True)
            except BurnClientError:
                pass
    it.pop("race", None)
    burns.save()


async def _burn_measure_later(key: str) -> None:
    """After the race window: settle a race; for a single pick, note how fast its indexer was."""
    await asyncio.sleep(RACE_WINDOW)
    it = burns.get(key)
    if not it:
        return
    if it.get("race"):
        await _burn_race_step(it, force=True)
    elif it.get("hash") and it.get("indexer"):
        try:
            t = await burn_dl().torrent(it["hash"])
        except BurnClientError:
            return
        if t:
            got = float(t.get("progress") or 0) * float(t.get("size") or 0)
            rate = got / max(1.0, time.time() - float(it.get("started") or time.time()))
            indexer_stats.record(it["indexer"], rate >= burn_mod.MIN_RATE or float(t.get("progress") or 0) >= 1, rate)


async def _burn_torrent(it: dict) -> dict | None:
    """The burn's torrent in qBittorrent (found and set up the first time: playback order, seeding off)."""
    torrents = await burn_dl().all(settings.burn_category or None) if not it.get("hash") else await burn_dl().all()
    h = it.get("hash") if it.get("state") != "grabbing" else burns.find_torrent(it, torrents)
    if not h:
        return None
    t = next((x for x in torrents if x.get("hash", "").lower() == h), None)
    if t and it.get("state") == "grabbing":
        it.update(hash=h, state="downloading")
        burns.save()
        try:
            await burn_dl().no_seeding(h)
        except BurnClientError:
            pass
    return t


@app.get("/api/burn/{kind}/{item_id}/status", dependencies=auth)
async def burn_status(kind: str, item_id: int):
    it = burns.get(_burn_key(kind, item_id))
    if not it:
        return {"state": "none", "playable": False}
    try:
        await _burn_race_step(it)
        t = await _burn_torrent(it)
    except BurnClientError as e:
        return {"state": "searching", "playable": False, "message": str(e)}
    if t is None:
        return {"state": "searching", "playable": False, "message": "Waiting for the download client to start it…"}
    src = await streaming.torrent_source(burn_dl(), it["hash"], it.get("season"), it.get("episode"))
    if src is None:
        return {"state": "downloading", "playable": False, "progress": float(t.get("progress") or 0), "message": "Getting the file list…"}
    await burn_dl().ensure_streaming_mode(it["hash"], src.torrent.file_index if src.torrent else None)
    ready = await streaming.ready_from_start(burn_dl(), src)
    head = min(src.size, 48 * 1024 * 1024)
    return {"state": "downloading" if float(t.get("progress") or 0) < 1 else "ready", "playable": ready >= head,
            "progress": float(t.get("progress") or 0), "buffered": min(1.0, ready / max(1, head)),
            "streamPath": f"/stream/burn/{kind}/{item_id}", "burn": True,
            "speed": int(t.get("dlspeed") or 0), "seeds": int(t.get("num_seeds") or 0), "peers": int(t.get("num_leechs") or 0),
            "racing": len(it.get("race") or []), "release": it.get("release") or ""}


@app.get("/stream/burn/{kind}/{item_id}", dependencies=auth)
async def burn_stream(kind: str, item_id: int, request: Request):
    key = _burn_key(kind, item_id)
    it = burns.get(key)
    if not it or not it.get("hash"):
        raise HTTPException(404, "Not started (Watch & burn)")
    if it.get("race"):
        try:
            await _burn_race_step(it, force=True)                     # playing: keep this one, the others go
        except BurnClientError:
            pass
    src = await streaming.torrent_source(burn_dl(), it["hash"], it.get("season"), it.get("episode"))
    if src is None:
        raise HTTPException(404, "The file isn't there yet")
    burns.played(key)
    return await streaming.serve(src, request, burn_dl())


class BurnDone(BaseModel):
    positionMs: int = 0
    durationMs: int = 0


@app.post("/api/burn/{kind}/{item_id}/finished", dependencies=auth)
async def burn_finished(kind: str, item_id: int, body: BurnDone):
    """The player stopped: watched (credits / 95%) → burned now; else kept 48 h after the last playback."""
    key = _burn_key(kind, item_id)
    burns.played(key)
    if body.durationMs > 0 and body.positionMs / body.durationMs >= burn_mod.WATCHED:
        await _burn_delete(key)
        return {"burned": True}
    return {"burned": False, "keptHours": burn_mod.KEEP_UNFINISHED // 3600}


@app.post("/api/burn/{kind}/{item_id}/burn", dependencies=auth)
async def burn_now(kind: str, item_id: int):
    """Burn it now (you're done with it)."""
    return {"burned": await _burn_delete(_burn_key(kind, item_id))}


async def _arr_download_ids() -> set[str]:
    """Downloads Radarr / Sonarr are handling: never burned, whatever happens."""
    ids: set[str] = set()
    for client in (radarr, sonarr):
        if not client.enabled:
            continue
        try:
            q = await client.get("/queue", pageSize=1000)
            for r in (q or {}).get("records", []):
                if r.get("downloadId"):
                    ids.add(str(r["downloadId"]).lower())
        except Exception:  # noqa: BLE001
            ids.add("*unknown*")              # can't tell: burn nothing this time
    return ids


async def _burn_delete(key: str) -> bool:
    """Deletes a Watch & burn download — only one the bridge started as a burn, in the burn category, and not a
    download Radarr / Sonarr handles. Your library and your seeding torrents are never touched."""
    it = burns.get(key)
    if not it:
        return False
    if it.get("race"):
        try:
            await _burn_race_step(it, force=True)          # the race's other downloads go first
        except BurnClientError:
            return False
    h = it.get("hash")
    dl = burn_dl()
    if h and dl.enabled:
        try:
            t = await dl.torrent(h)
        except BurnClientError:
            return False                      # try again at the next clean-up
        if t is not None:
            arr = await _arr_download_ids()
            label = t.get("category") or ""
            # Deluge / Transmission (burn-only clients): a torrent without a label is fine; a label must match
            category_ok = (not settings.burn_category or label == settings.burn_category
                           or (dl in (deluge, transmission) and not label))
            if "*unknown*" in arr or h in arr or not category_ok:
                burns.forget(key)             # not ours to delete: forget it, leave the files alone
                return False
            try:
                await dl.delete(h, files=True)
            except BurnClientError:
                return False
    burns.forget(key)
    return True


async def _burn_loop() -> None:
    """Every 10 minutes: unfinished burns not played for 48 h are deleted; finished downloads are stopped (no seeding)."""
    while True:
        await asyncio.sleep(600)
        if not burn_dl().enabled:
            continue
        for key in burns.due():
            await _burn_delete(key)
        for key, it in list(burns.items.items()):
            if it.get("hash"):
                try:
                    t = await burn_dl().torrent(it["hash"])
                    if t and float(t.get("progress") or 0) >= 1 and "UP" in (t.get("state") or "").upper():
                        await burn_dl().stop(it["hash"])
                except BurnClientError:
                    pass


# --------------------------------------------------------------------------- library metadata (Emby-style)

@app.get("/img/{source}/{rest:path}", dependencies=auth)
async def bridge_picture(source: str, rest: str):
    """A picture from the bridge's metadata folder (fetched from the internet once)."""
    st = metastore.store
    path = await st.image(source, rest) if st is not None else None
    if not path:
        raise HTTPException(404, "No such picture")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/api/metadata/status", dependencies=auth)
async def metadata_status():
    st = metastore.store
    if st is None:
        return {"enabled": False}
    return {"enabled": True, **st.scan, "folder": st.root}


@app.post("/api/metadata/scan", dependencies=auth)
async def metadata_scan_now():
    if metastore.store is None or metastore.store.scan["running"]:
        return {"started": False}
    asyncio.create_task(_scan_library())
    return {"started": True}


async def _scan_library() -> None:
    """Every movie and series: its details, cast, ratings and pictures (poster, background, cast photos, episode
    stills) into the bridge's metadata folder — like Emby's library scan. A little at a time."""
    st = metastore.store
    if st is None or st.scan["running"]:
        return
    st.scan.update(running=True, done=0, total=0, error="")
    try:
        movies = await radarr.get("/movie") if radarr.enabled else []
        series = await sonarr.get("/series") if sonarr.enabled else []
        st.scan["total"] = len(movies or []) + len(series or [])
        for m in movies or []:
            try:
                await st.keep_pictures(m.get("images"))
                if tmdb.enabled and m.get("tmdbId"):
                    await st.keep_pictures(await tmeta.movie_meta(tmdb, m["tmdbId"]))
            except Exception:  # noqa: BLE001
                pass
            st.scan["done"] += 1
            await asyncio.sleep(0.2)
        for x in series or []:
            try:
                await st.keep_pictures(x.get("images"))
                eps = await sonarr.get("/episode", seriesId=x["id"], includeImages="true")
                await st.keep_pictures([e.get("images") for e in eps or []])
                tid = x.get("tmdbId") or (await tmeta.tv_tmdb_id(tmdb, x["tvdbId"]) if tmdb.enabled and x.get("tvdbId") else None)
                if tmdb.enabled and tid:
                    await st.keep_pictures(await tmeta.tv_meta(tmdb, tid))
            except Exception:  # noqa: BLE001
                pass
            st.scan["done"] += 1
            await asyncio.sleep(0.2)
        st.scan["at"] = time.time()
    except Exception as e:  # noqa: BLE001
        st.scan["error"] = str(e)[:200]
    finally:
        st.scan["running"] = False


async def _metadata_loop() -> None:
    """The library scan: a minute after the bridge starts, then every night at about 03:30."""
    if _metastore() is None:
        return
    await asyncio.sleep(60)
    first = True
    while True:
        when = settings.metadata_scan_time
        if when != "off":
            await _scan_library()
            st = metastore.store
            if st is not None:
                actlog.log("bridge", "metadata", f"Library scan: {st.scan['done']} of {st.scan['total']} titles"
                             + (f" ({st.scan['error']})" if st.scan.get("error") else ""),
                             "warning" if st.scan.get("error") else "info")
        elif first:
            actlog.log("bridge", "metadata", "Library scan is off (Control)")
        first = False
        # wait for the next scan time (Control), looking again every 10 minutes so a change applies at once
        while True:
            await asyncio.sleep(600)
            t = settings.metadata_scan_time
            if t != when:
                when = t
            if t == "off":
                continue
            h, m = map(int, t.split(":"))
            now = time.localtime()
            if (now.tm_hour, now.tm_min // 10) == (h, m // 10):
                break


# --------------------------------------------------------------------------- music (Subsonic: aurral, Navidrome…)

async def _music_call(make):
    """make: a function returning the call, so nothing is started when Music isn't set up."""
    if not music.enabled:
        raise HTTPException(404, "The Music add-on is not set up")
    try:
        return await make()
    except music_mod.SubsonicError as e:
        raise HTTPException(502, str(e))


@app.get("/api/music/home", dependencies=music_ok)
async def music_home():
    """Rows for the Music screen. Each row is optional: one failing (e.g. no play history yet) doesn't hide the rest."""
    if not music.enabled:
        return {"enabled": False}

    async def safe(coro, default):
        try:
            return await asyncio.wait_for(coro, timeout=15)
        except Exception:  # noqa: BLE001
            return default
    newest, frequent, recent, random_, lists = await asyncio.gather(
        safe(music.album_list("newest"), []), safe(music.album_list("frequent"), []),
        safe(music.album_list("recent"), []), safe(music.album_list("random"), []), safe(music.playlists(), []))
    made = await safe(mixes.cards(music), []) if settings.music_mixes == "on" else []
    if not (newest or random_ or lists):
        try:
            await music.ping()
        except music_mod.SubsonicError as e:
            raise HTTPException(502, str(e))
    return {"enabled": True, "newest": newest, "frequent": frequent, "recent": recent, "random": random_,
            "playlists": lists, "mixes": made}


@app.get("/api/music/artists", dependencies=music_ok)
async def music_artists():
    return {"artists": await _music_call(lambda: music.artists())}


@app.get("/api/music/artist/{artist_id}", dependencies=music_ok)
async def music_artist(artist_id: str):
    return await _music_call(lambda: music.artist(artist_id))


@app.get("/api/music/album/{album_id}", dependencies=music_ok)
async def music_album(album_id: str):
    return await _music_call(lambda: music.album(album_id))


@app.get("/api/music/playlist/{playlist_id}", dependencies=music_ok)
async def music_playlist(playlist_id: str):
    if mixes.is_mix(playlist_id):
        return await _music_call(lambda: mixes.playlist(music, playlist_id))
    return await _music_call(lambda: music.playlist(playlist_id))


@app.get("/api/music/search", dependencies=music_ok)
async def music_search(q: str):
    return await _music_call(lambda: music.search(q))


@app.get("/api/music/random", dependencies=music_ok)
async def music_random(size: int = 50):
    return {"songs": await _music_call(lambda: music.random_songs(min(max(size, 1), 200)))}


@app.get("/api/music/lyrics/{song_id}", dependencies=music_ok)
async def music_lyrics(song_id: str):
    """Lyrics from the music server; if it has none, synced lyrics from LRCLIB (free, public)."""
    found = await _music_call(lambda: music.lyrics(song_id))
    if found.get("lines"):
        return found
    try:
        s = await music.song(song_id)
        return await mreq.lrclib(s.get("artist", ""), s.get("title", ""), s.get("album", ""), s.get("duration"))
    except music_mod.SubsonicError:
        return {}


@app.get("/api/music/lyrics-for", dependencies=music_ok)
async def music_lyrics_for(artist: str = "", title: str = "", album: str = "", duration: int | None = None):
    """Synced lyrics from LRCLIB for a song that isn't in the Subsonic library (aurral Discover playlists)."""
    if not (artist and title):
        return {}
    return await mreq.lrclib(artist, title, album, duration)


@app.post("/api/music/played/{song_id}", dependencies=music_ok)
async def music_played(song_id: str):
    """Count a play on the music server ("most played", history)."""
    await _music_call(lambda: music.scrobble(song_id))
    return {"ok": True}


async def _open_plain(url: str, params: dict, headers: dict | None = None) -> httpx.Response:
    """Streaming GET of an outside link (a Deezer preview clip), without any of our keys."""
    client = httpx.AsyncClient(timeout=httpx.Timeout(None, connect=8.0), follow_redirects=True, transport=_PLAIN_TRANSPORT)
    r = await client.send(client.build_request("GET", url, params=params or None, headers=headers or {}), stream=True)
    r.extensions["streaminc_client"] = client
    return r


_PLAIN_TRANSPORT = None  # tests swap in a fake


async def _relay(path: str, params: dict, request: Request | None, default_type: str, cache: str | None = None,
                 opener=None):
    from fastapi.responses import StreamingResponse
    headers = {"Range": request.headers["range"]} if request is not None and "range" in request.headers else {}
    try:
        upstream = await (opener or music.open)(path, params, headers)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Music server unreachable: {e}")
    if upstream.status_code in (301, 302, 303, 307, 308) and opener is not None and opener is not _open_plain:
        # aurral's song previews point to Deezer: fetched by the bridge with a plain request (no key goes along).
        location = upstream.headers.get("location", "")
        await upstream.aclose()
        await upstream.extensions["streaminc_client"].aclose()
        if not location.startswith(("http://", "https://")):
            raise HTTPException(502, "Music server refused")
        return await _relay(location, {}, request, default_type, cache, opener=_open_plain)
    if upstream.status_code >= 400:
        await upstream.aclose()
        await upstream.extensions["streaminc_client"].aclose()
        raise HTTPException(upstream.status_code if upstream.status_code in (404, 416) else 502, "Music server refused")
    out_headers = {k: v for k, v in upstream.headers.items()
                   if k.lower() in ("content-length", "content-range", "accept-ranges")}
    if cache:
        out_headers["Cache-Control"] = cache

    async def body():
        try:
            if upstream.is_stream_consumed:  # already read (test transports)
                yield upstream.content
            else:
                async for chunk in upstream.aiter_raw(64 * 1024):
                    yield chunk
        finally:
            await upstream.aclose()
            await upstream.extensions["streaminc_client"].aclose()
    return StreamingResponse(body(), status_code=upstream.status_code,
                             media_type=upstream.headers.get("content-type", default_type), headers=out_headers)


@app.get("/music/stream/{song_id}", dependencies=music_ok)
async def music_stream(song_id: str, request: Request):
    """The song's audio, relayed with seeking (Range) support."""
    if not music.enabled:
        raise HTTPException(404, "The Music add-on is not set up")
    return await _relay(*music.stream_request(song_id), request, "audio/mpeg")


@app.get("/music/cover/{cover_id}", dependencies=music_ok)
async def music_cover(cover_id: str, size: int = 300):
    if not music.enabled:
        raise HTTPException(404, "The Music add-on is not set up")
    return await _relay(*music.cover_request(cover_id, min(max(size, 32), 1200)), None, "image/jpeg", "max-age=86400")


# --------------------------------------------------------------------------- music requests (aurral)

def _mreq_file() -> str:
    import os
    return os.path.join(os.path.dirname(cfg.CONFIG_FILE) or ".", "music_requests.json")


def _load_mreq() -> list[dict]:
    import json
    try:
        with open(_mreq_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_mreq(items: list[dict]) -> None:
    import json
    import os
    with open(_mreq_file() + ".tmp", "w", encoding="utf-8") as f:
        json.dump(items[:200], f, indent=1)
    os.replace(_mreq_file() + ".tmp", _mreq_file())


async def _mreq_call(make):
    if not music_req.enabled:
        raise HTTPException(404, "Music requests are not set up (aurral API key on the setup page)")
    try:
        return await make()
    except ArrError as e:
        raise HTTPException(502, str(e))


@app.get("/api/music/catalog", dependencies=music_ok)
async def music_catalog(q: str):
    """Find any artist or album (aurral's catalog, MusicBrainz), marked "in library" / "following"."""
    return await _mreq_call(lambda: music_req.search(q.strip()))


@app.get("/api/music/catalog/artist/{foreign_artist_id}", dependencies=music_ok)
async def music_catalog_artist(foreign_artist_id: str):
    return await _mreq_call(lambda: music_req.artist_albums(foreign_artist_id))


class MusicRequestBody(BaseModel):
    kind: str                # "album" | "artist"
    id: str                  # MusicBrainz id (foreignAlbumId / foreignArtistId)
    title: str = ""
    artist: str = ""
    artistId: str = ""       # the artist's MusicBrainz id (aurral needs it for albums)
    cover: str | None = None
    by: str = ""


@app.post("/api/music/request", dependencies=can_request + music_ok)
async def music_request(body: MusicRequestBody):
    """Get an album (aurral queues it; nothing twice) or follow an artist (new releases)."""
    if body.kind == "album":
        result = await _mreq_call(lambda: music_req.request_album(body.id, body.title, body.artist, body.artistId))
    elif body.kind == "artist":
        result = await _mreq_call(lambda: music_req.follow_artist(body.id))
    else:
        raise HTTPException(400, "kind must be album or artist")
    entry = {"kind": body.kind, "id": body.id, "title": body.title, "artist": body.artist, "cover": body.cover,
             "by": body.by.strip()[:40], "at": int(time.time()), "libraryId": result.get("libraryId")}
    items = [r for r in _load_mreq() if (r.get("kind"), r.get("id")) != (body.kind, body.id)]
    await asyncio.to_thread(_save_mreq, [entry] + items)
    return {**entry, **{k: v for k, v in result.items() if k == "state"}}


@app.get("/music/aurral/{path:path}", dependencies=music_ok)
async def music_aurral_asset(path: str, request: Request):
    """Pictures aurral serves behind its login (cover art, artist photos), relayed with the key kept here."""
    if not music_req.enabled or not path.startswith("api/") or ".." in path:
        raise HTTPException(404, "Not found")
    params = {k: v for k, v in request.query_params.items() if k != "api_key"}
    try:
        r = await music_req.relay("/" + path, params or None)
    except httpx.HTTPError:
        raise HTTPException(502, "aurral unreachable")
    if r.status_code >= 400:
        raise HTTPException(404, "Not found")
    return Response(r.content, media_type=r.headers.get("content-type", "image/jpeg"), headers={"Cache-Control": "max-age=86400"})


# Only these aurral paths carry audio (library songs, 30-second Deezer previews).
_AURRAL_AUDIO = ("api/library/stream/", "api/library/file-stream/", "api/deezer/preview")


@app.get("/music/aurral-audio/{path:path}", dependencies=music_ok)
async def music_aurral_audio(path: str, request: Request):
    """A song from aurral (Discover playlists), relayed with seeking (Range) support and the key kept here."""
    if not music_req.enabled or not path.startswith(_AURRAL_AUDIO) or ".." in path:
        raise HTTPException(404, "Not found")
    params = {k: v for k, v in request.query_params.items() if k != "api_key"}
    return await _relay("/" + path, params, request, "audio/mpeg", opener=music_req.open)


@app.get("/api/music/discover", dependencies=music_ok)
async def music_discover():
    """aurral's Discover page for the TV: made for you, playlists, new releases, news, recommended & trending artists."""
    if not music_req.enabled:
        return {"enabled": False}
    return await music_req.discover()


@app.get("/api/music/discover/playlist/{pl_id}", dependencies=music_ok)
async def music_discover_playlist(pl_id: str):
    if not music_req.enabled:
        raise HTTPException(404, "Music requests are not set up (aurral API key on the setup page)")
    return await _mreq_call(lambda: music_req.playlist(pl_id))


@app.post("/api/music/discover/playlist/{pl_id}/get", dependencies=can_request + music_ok)
async def music_discover_playlist_get(pl_id: str):
    """Get playlist: aurral keeps it in its library and downloads the songs that are missing (nothing is deleted)."""
    if not music_req.enabled:
        raise HTTPException(404, "Music requests are not set up (aurral API key on the setup page)")
    return await _mreq_call(lambda: music_req.save_playlist(pl_id))


@app.get("/api/music/requests", dependencies=music_ok)
async def music_requests_list(days: int = 60):
    if not music_req.enabled:
        return {"requests": []}
    cutoff = time.time() - days * 86400
    items = [r for r in _load_mreq() if r.get("at", 0) >= cutoff][:40]

    async def status(r: dict) -> dict:
        if r.get("kind") == "artist":
            return {**r, "state": "following", "status": "Following: new releases download automatically", "progress": 0.0}
        try:
            return {**r, **await asyncio.wait_for(music_req.album_status(r["id"], r.get("libraryId")), timeout=6)}
        except Exception:  # noqa: BLE001
            return {**r, "state": "wanted", "status": "Status unavailable", "progress": 0.0}
    return {"requests": await asyncio.gather(*(status(r) for r in items))}


# --------------------------------------------------------------------------- live TV (Tvheadend)

def _logo_url(icon: str | None) -> str | None:
    if not icon:
        return None
    if icon.startswith(("http://", "https://")):
        return icon  # an internet logo: the TV loads it directly
    return "/live/logo/" + icon.lstrip("/")


@app.get("/api/live/channels", dependencies=live_ok)
async def live_channels():
    """Channels with what's on now / next. {"enabled": false} when no Tvheadend is set up."""
    if not tvh.enabled:
        return {"enabled": False, "channels": []}
    try:
        chans = await tvh.channels()
    except tvh_mod.TvhError as e:
        raise HTTPException(502, str(e))
    try:
        epg = await asyncio.wait_for(tvh.now_next(), timeout=10)
    except Exception:  # noqa: BLE001 - the channel list works without the guide
        epg = {}
    try:
        fallback = await asyncio.wait_for(tvh.fallback_profile(), timeout=5)
    except Exception:  # noqa: BLE001
        fallback = None
    try:
        tags = await asyncio.wait_for(tvh.tags(), timeout=5)
    except Exception:  # noqa: BLE001 - groups are a nicety
        tags = {}
    out = []
    for c in chans:
        g = epg.get(c["id"], {})
        out.append({"id": c["id"], "number": c["number"], "name": c["name"], "logo": _logo_url(c.get("icon")),
                    "now": g.get("now"), "next": g.get("next"),
                    "groups": [tags[t] for t in c.get("tags") or [] if t in tags]})
    return {"enabled": True, "channels": out, "fallbackProfile": fallback}


class RecordBody(BaseModel):
    eventId: int = 0
    every: bool = False
    cancel: str = ""


@app.post("/api/live/record", dependencies=live_ok)
async def live_record(body: RecordBody, request: Request):
    """Record a programme to the server (Tvheadend's DVR): once, or every time it's on; or stop a scheduled one."""
    if _profile(request).get("kids"):
        raise HTTPException(403, "Not from a Kids profile")
    try:
        if body.cancel:
            return await tvh.cancel(body.cancel)
        if not body.eventId:
            raise HTTPException(400, "Which programme?")
        return await tvh.record(body.eventId, body.every)
    except tvh_mod.TvhError as e:
        raise HTTPException(502, str(e))


@app.get("/api/live/schedule/{channel_id}", dependencies=live_ok)
async def live_schedule(channel_id: str, hours: int = 24):
    try:
        return {"events": await tvh.schedule(channel_id, min(max(hours, 1), 72))}
    except tvh_mod.TvhError as e:
        raise HTTPException(502, str(e))


@app.get("/live/stream/{channel_id}", dependencies=live_ok)
async def live_stream(channel_id: str, profile: str | None = None):
    """The channel's live stream, relayed from Tvheadend (the TV never needs Tvheadend's password)."""
    from fastapi.responses import StreamingResponse
    path, params = tvh.stream_request(channel_id, profile)
    try:
        upstream = await tvh.open_stream(path, params)
    except (tvh_mod.TvhError, httpx.HTTPError) as e:
        raise HTTPException(502, str(e))

    async def body():
        try:
            if upstream.is_stream_consumed:  # already read (only happens with test transports)
                yield upstream.content
            else:
                async for chunk in upstream.aiter_raw(64 * 1024):
                    yield chunk
        finally:
            await upstream.aclose()
            client = upstream.extensions.get("streaminc_client")
            if client:
                await client.aclose()
    return StreamingResponse(body(), media_type=upstream.headers.get("content-type", "video/mp2t"),
                             headers={"Cache-Control": "no-store"})


@app.get("/live/logo/{path:path}", dependencies=live_ok)
async def live_logo(path: str):
    try:
        data, ctype = await tvh.logo(path)
    except tvh_mod.TvhError:
        raise HTTPException(404, "No logo")
    return Response(data, media_type=ctype, headers={"Cache-Control": "max-age=86400"})


# --------------------------------------------------------------------------- requests from a phone

def _requests_file() -> str:
    import os
    return os.path.join(os.path.dirname(cfg.CONFIG_FILE) or ".", "requests.json")


def _load_requests() -> list[dict]:
    import json
    try:
        with open(_requests_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_requests(items: list[dict]) -> None:
    import json
    import os
    path = _requests_file()
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(items[:100], f, indent=1)
    os.replace(path + ".tmp", path)


class RequestBody(BaseModel):
    type: str                 # "movie" | "series"
    tmdbId: int | None = None
    tvdbId: int | None = None
    seasons: str = "first"    # series: "first" | "latest" | "all"
    root: str | None = None   # library folder; empty = automatic (kids titles → kids folder)
    by: str = ""              # who asked (free text, optional)


@app.get("/api/roots", dependencies=auth)
async def library_roots():
    async def safe(client):
        try:
            return libs.public(await libs.roots(client)) if client.enabled else []
        except ArrError:
            return []
    m, s = await asyncio.gather(safe(radarr), safe(sonarr))
    return {"movieRoots": m, "seriesRoots": s}


async def _request_series(tvdb_id: int, which: str, root: str | None) -> dict:
    await series_add(tvdb_id, root)
    s = await _series_in_library(tvdb_id)
    if not s:
        raise HTTPException(500, "Sonarr did not add the series")
    numbers = sorted(x["seasonNumber"] for x in s.get("seasons") or [] if x["seasonNumber"] > 0)
    if not numbers:
        raise HTTPException(400, "This series has no seasons yet")
    chosen = numbers if which == "all" else [numbers[-1]] if which == "latest" else [numbers[0]]
    # Monitor the chosen seasons (and, for "all", future episodes too); nothing else changes.
    s["monitored"] = True
    for x in s.get("seasons") or []:
        if x["seasonNumber"] in chosen:
            x["monitored"] = True
    await sonarr.put(f"/series/{s['id']}", s)
    eps = await sonarr.get("/episode", seriesId=s["id"]) or []
    ids = [e["id"] for e in eps if e.get("seasonNumber") in chosen]
    if ids:
        await sonarr.put("/episode/monitor", {"episodeIds": ids, "monitored": True})
    if which == "all":
        await sonarr.command("SeriesSearch", seriesId=s["id"])
    else:
        for n in chosen:
            await sonarr.command("SeasonSearch", seriesId=s["id"], seasonNumber=n)
    return {**series_card(s), "seasonNumbers": chosen}


@app.post("/api/requests", dependencies=can_request)
async def make_request(body: RequestBody):
    """Request a movie or series from a phone: it is added to Radarr/Sonarr and downloaded normally (whole file,
    kept for seeding). Nothing is ever removed."""
    if body.type == "movie" and body.tmdbId:
        m = await _ensure_movie(body.tmdbId, body.root or None)
        if not m.get("hasFile") and not await _existing_movie(body.tmdbId):
            await radarr.command("MoviesSearch", movieIds=[m["id"]])
        card = movie_card(m)
        seasons: list[int] = []
    elif body.type == "series" and body.tvdbId:
        card = await _request_series(body.tvdbId, body.seasons, body.root or None)
        seasons = card.pop("seasonNumbers")
    else:
        raise HTTPException(400, "Send type=movie with tmdbId, or type=series with tvdbId")
    entry = {
        "type": body.type, "tmdbId": card.get("tmdbId"), "tvdbId": card.get("tvdbId"),
        "title": card.get("title"), "year": card.get("year"), "poster": card.get("poster"),
        "fanart": card.get("fanart"), "seasons": seasons, "by": body.by.strip()[:40],
        "at": int(time.time()),
    }
    key = (entry["type"], entry["tmdbId"] if body.type == "movie" else entry["tvdbId"])
    items = [r for r in _load_requests()
             if (r.get("type"), r.get("tmdbId") if r.get("type") == "movie" else r.get("tvdbId")) != key]
    await asyncio.to_thread(_save_requests, [entry] + items)
    return entry


async def _request_status(r: dict) -> dict:
    out = {**r, "state": "wanted", "status": "Waiting for a release", "progress": 0.0}
    try:
        if r["type"] == "movie":
            m = await _movie_in_library(r["tmdbId"])
            if not m:
                return {**out, "status": "Not in Radarr any more"}
            if m.get("hasFile"):
                return {**out, "state": "ready", "status": "Ready to watch", "progress": 1.0}
            q = _best_queue_item(await radarr.queue_details(movieId=m["id"]))
            if q:
                size = q.get("size") or 0
                done = 1 - (q.get("sizeleft") or 0) / size if size else 0.0
                return {**out, "state": "downloading", "status": f"Downloading {done:.0%}", "progress": done}
            return out
        s = await _series_in_library(r["tvdbId"])
        if not s:
            return {**out, "status": "Not in Sonarr any more"}
        eps = [e for e in await sonarr.get("/episode", seriesId=s["id"]) or []
               if e.get("seasonNumber") in (r.get("seasons") or []) and _aired(e)]
        have = sum(1 for e in eps if e.get("hasFile"))
        queue = await sonarr.queue_details(seriesId=s["id"])
        loading = len({q.get("episodeId") for q in queue if q.get("episodeId")})
        total = len(eps)
        if total and have >= total:
            return {**out, "state": "ready", "status": f"All {total} episodes ready", "progress": 1.0}
        parts = [f"{have} of {total} episodes ready"] + ([f"{loading} downloading"] if loading else [])
        return {**out, "state": "downloading" if loading or have else "wanted", "status": " · ".join(parts),
                "progress": have / total if total else 0.0}
    except (ArrError, HTTPException, KeyError):
        return {**out, "status": "Status unavailable"}


@app.get("/api/requests", dependencies=auth)
async def list_requests(days: int = 30):
    cutoff = time.time() - days * 86400
    items = [r for r in _load_requests() if r.get("at", 0) >= cutoff][:30]

    async def capped(r: dict) -> dict:
        # One slow Radarr/Sonarr answer must not hold up the whole list (the TV's home screen uses it).
        try:
            return await asyncio.wait_for(_request_status(r), timeout=6)
        except asyncio.TimeoutError:
            return {**r, "state": "wanted", "status": "Status unavailable (Radarr/Sonarr slow)", "progress": 0.0}
    return {"requests": await asyncio.gather(*(capped(r) for r in items))}


@app.get("/request", include_in_schema=False)
async def request_ui():
    from . import request_page
    return Response(request_page.HTML.replace("{{VERSION}}", VERSION), media_type="text/html")


# --------------------------------------------------------------------------- skip intro / credits

import json as _json
import os as _os


def _markers_file() -> str:
    return _os.path.join(_os.path.dirname(cfg.CONFIG_FILE) or ".", "markers.json")


def _load_markers() -> dict:
    try:
        with open(_markers_file(), encoding="utf-8") as f:
            return _json.load(f)
    except (OSError, ValueError):
        return {}


def _save_markers(data: dict) -> None:
    path = _markers_file()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        _json.dump(data, f, indent=1)
    _os.replace(tmp, path)


MARKER_KEYS = ("introStartMs", "introEndMs", "creditsBeforeEndMs")


def _segments(src, series_key: str | None) -> dict:
    path = src.existing_path() if src else None
    chs = chap.chapters(path)
    out = chap.segments(chs)
    out["chapters"] = [{"startMs": c.start_ms, "title": c.title} for c in chs]
    out["creditsBeforeEndMs"] = None
    out["creditsSource"] = "chapters" if out["creditsMs"] is not None else None
    m = _load_markers().get(series_key or "", {}) if series_key else {}
    out["markers"] = {k: m.get(k) for k in MARKER_KEYS}
    if out["intro"] is None and m.get("introEndMs"):
        out["intro"] = {"startMs": m.get("introStartMs") or 0, "endMs": m["introEndMs"], "source": "series"}
    if out["creditsMs"] is None and m.get("creditsBeforeEndMs"):
        out["creditsBeforeEndMs"] = m["creditsBeforeEndMs"]
        out["creditsSource"] = "series"
    # Automatic detection fills what chapters and your markers don't cover.
    auto = _store().get(path) if path else None
    if auto:
        if out["intro"] is None and auto.get("introEndMs"):
            out["intro"] = {"startMs": auto["introStartMs"], "endMs": auto["introEndMs"], "source": "auto"}
        if out["creditsMs"] is None and out["creditsBeforeEndMs"] is None and auto.get("creditsMs"):
            out["creditsMs"] = auto["creditsMs"]
            out["creditsSource"] = "auto"
    out["autoDetected"] = bool(auto)
    return out


@app.get("/api/movie/{tmdb_id}/segments", dependencies=auth)
async def movie_segments(tmdb_id: int):
    src, _, _ = await _movie_source(tmdb_id)
    seg = await asyncio.to_thread(_segments, src, f"movie:{tmdb_id}")
    if seg["creditsMs"] is None and seg["creditsBeforeEndMs"] is None and src:
        queue_movie(src.existing_path())  # the credits: found in the background for next time
    return seg


@app.get("/api/episode/{episode_id}/segments", dependencies=auth)
async def episode_segments(episode_id: int, tvdb: int | None = None):
    src, _, e = await _episode_source(episode_id)
    # Watching a season: make sure it gets analyzed (no-op when it already is).
    if e and e.get("seriesId") is not None:
        queue_season(e["seriesId"], e.get("seasonNumber", 0))
    return await asyncio.to_thread(_segments, src, f"series:{tvdb}" if tvdb else None)


@app.put("/api/markers/{kind}/{item_id}", dependencies=owner)
async def put_markers(kind: str, item_id: int, values: dict[str, Any]):
    """Remember where the intro / credits are for a whole series (kind=series, TVDB id) or a movie (kind=movie).
    A value of null clears it. (No DELETE routes exist on the bridge on purpose; the owner's Delete is a confirmed POST.)"""
    if kind not in ("series", "movie"):
        raise HTTPException(400, "kind must be series or movie")
    data = _load_markers()
    cur = data.get(f"{kind}:{item_id}", {})
    for k in MARKER_KEYS:
        if k in values:
            v = values[k]
            if v is None:
                cur.pop(k, None)
            elif isinstance(v, (int, float)) and 0 <= v < 6 * 3600 * 1000:
                cur[k] = int(v)
            else:
                raise HTTPException(400, f"bad value for {k}")
    if cur:
        data[f"{kind}:{item_id}"] = cur
    else:
        data.pop(f"{kind}:{item_id}", None)
    await asyncio.to_thread(_save_markers, data)
    return {"markers": {k: cur.get(k) for k in MARKER_KEYS}}


# --------------------------------------------------------------------------- up next

_prefetched: dict[int, float] = {}  # next-episode id -> when we asked Sonarr to search it


def _aired(e: dict) -> bool:
    when = e.get("airDateUtc")
    if not when:
        return False
    try:
        from datetime import datetime, timezone
        return datetime.fromisoformat(when.replace("Z", "+00:00")) <= datetime.now(timezone.utc)
    except ValueError:
        return False


async def _next_episode(episode_id: int) -> tuple[dict | None, dict]:
    """The episode after this one (next number, else the first of the next season). Specials are skipped."""
    cur = await _episode(episode_id)
    eps = await sonarr.get("/episode", seriesId=cur["seriesId"], includeImages="true") or []
    order = sorted((e for e in eps if e.get("seasonNumber", 0) > 0),
                   key=lambda e: (e["seasonNumber"], e["episodeNumber"]))
    key = (cur["seasonNumber"], cur["episodeNumber"])
    nxt = next((e for e in order if (e["seasonNumber"], e["episodeNumber"]) > key), None)
    return nxt, cur


async def _next_card(nxt: dict, cur: dict) -> dict:
    series = await sonarr.get(f"/series/{cur['seriesId']}")
    queue = await sonarr.queue_details(episodeIds=nxt["id"])
    return {
        "id": nxt["id"],
        "seasonNumber": nxt["seasonNumber"],
        "episodeNumber": nxt["episodeNumber"],
        "title": nxt.get("title") or f"Episode {nxt['episodeNumber']}",
        "overview": nxt.get("overview") or "",
        "airDate": nxt.get("airDate"),
        "aired": _aired(nxt),
        "hasFile": bool(nxt.get("hasFile")),
        "downloading": any(q.get("episodeId") in (None, nxt["id"]) for q in queue),
        "still": pick_image(nxt.get("images"), "screenshot"),
        "seriesTitle": series.get("title"),
        "tvdbId": series.get("tvdbId"),
        "fanart": pick_image(series.get("images"), "fanart"),
    }


@app.get("/api/episode/{episode_id}/next", dependencies=auth)
async def episode_next(episode_id: int):
    nxt, cur = await _next_episode(episode_id)
    return {"next": await _next_card(nxt, cur) if nxt else None}


@app.post("/api/episode/{episode_id}/prefetch-next", dependencies=auth)
async def episode_prefetch_next(episode_id: int):
    """While you watch an episode, make sure the next one is downloading, so it plays without waiting.
    Uses Sonarr's normal automatic search (your quality profile); never deletes or replaces anything."""
    nxt, cur = await _next_episode(episode_id)
    if not nxt:
        return {"next": None, "action": "none"}
    card = await _next_card(nxt, cur)
    if card["hasFile"]:
        action = "ready"
    elif card["downloading"]:
        action = "downloading"
    elif not card["aired"]:
        action = "not-aired"
    elif time.monotonic() - _prefetched.get(nxt["id"], -1e9) < 6 * 3600:
        action = "searching"  # asked recently: don't hammer the indexers
    else:
        await _monitor_episode(nxt["id"])
        if _bridge_picks():
            _start_episode_auto(nxt["id"], False)
        else:
            await sonarr.command("EpisodeSearch", episodeIds=[nxt["id"]])
        _prefetched[nxt["id"]] = time.monotonic()
        _searching[("episode", nxt["id"])] = time.monotonic()
        action = "searching"
    return {"next": card, "action": action}


async def _episode_source(episode_id: int):
    e = await _episode(episode_id)
    if e.get("hasFile") and e.get("episodeFileId"):
        f = await sonarr.get(f"/episodefile/{e['episodeFileId']}")
        return streaming.library_source(f["path"], f.get("size") or 0, movie=False), None, e
    queue = await sonarr.queue_details(episodeIds=episode_id)
    queue = [q for q in queue if q.get("episodeId") in (None, episode_id)]
    item = _best_queue_item(queue)
    if item and item.get("protocol") == "torrent" and item.get("downloadId") and qbit.enabled:
        src = await streaming.torrent_source(
            qbit, item["downloadId"], e["seasonNumber"], e["episodeNumber"]
        )
        return src, item, e
    return None, item, e


@app.get("/api/episode/{episode_id}/status", dependencies=auth)
async def episode_status(episode_id: int):
    src, item, _ = await _episode_source(episode_id)
    st = await _status("episode", episode_id, src, item, f"/stream/episode/{episode_id}")
    return await _with_burn("episode", episode_id, st)


@app.api_route("/stream/episode/{episode_id}", methods=["GET", "HEAD"], dependencies=auth)
async def stream_episode(episode_id: int, request: Request):
    src, _, _ = await _episode_source(episode_id)
    if not src and burns.get(f"episode:{episode_id}"):
        return await burn_stream("episode", episode_id, request)     # not in the library: its Watch & burn
    if not src:
        raise HTTPException(404, "Nothing playable yet for this episode")
    if src.torrent:
        await qbit.ensure_streaming_mode(src.torrent.hash, src.torrent.file_index)
    return await streaming.serve(src, request, qbit)


# --------------------------------------------------------------------------- transcoding for slow connections

transcoder = transcode.Transcoder()


async def _hls_sweep_loop() -> None:
    while True:
        await asyncio.sleep(30)
        try:
            await transcoder.sweep()
        except Exception:  # noqa: BLE001
            pass


def _transcode_rates() -> dict:
    """The bitrates the apps ask for (kbit/s, 0 = the original file): at home and away (Control)."""
    if not transcode.available():
        return {}
    num = lambda v: int(v) if str(v).isdigit() else 0  # noqa: E731
    return {"home": num(settings.transcode_home), "away": num(settings.transcode_away)}


async def _hls_input(kind: str, item_id: int, burn: bool, request: Request) -> tuple[str, str]:
    """What ffmpeg reads: the finished file itself, else (still downloading, Watch & burn) the bridge's own stream,
    which waits for the parts it needs."""
    if kind not in ("movie", "episode"):
        raise HTTPException(404, "Not found")
    if not transcode.available():
        raise HTTPException(404, "Transcoding needs ffmpeg in the bridge")
    if not burn:
        src = (await (_movie_source(item_id) if kind == "movie" else _episode_source(item_id)))[0]
        if src and not src.torrent and src.existing_path():
            return f"{kind}:{item_id}:file", src.existing_path()
        if not src and not burns.get(f"{kind}:{item_id}"):
            raise HTTPException(404, "Nothing playable yet")
    key = request.headers.get("x-api-key") or request.query_params.get("api_key") or ""
    path = f"/stream/burn/{kind}/{item_id}" if burn else f"/stream/{kind}/{item_id}"
    from urllib.parse import quote
    return f"{kind}:{item_id}:{'burn' if burn else 'net'}", f"http://127.0.0.1:{HTTP_PORT}{path}" + (f"?api_key={quote(key)}" if key else "")


def _profile_of(prof: str) -> tuple[int, str]:
    """"4000" or "4000.ron" (bitrate, preferred audio language)."""
    rate, _, lang = prof.partition(".")
    if not rate.isdigit() or not 300 <= int(rate) <= 40000:
        raise HTTPException(404, "Unknown quality")
    return int(rate), lang.lower()[:3]


async def _hls_playlist(kind: str, item_id: int, prof: str, burn: bool, request: Request):
    kbps, lang = _profile_of(prof)
    key, src = await _hls_input(kind, item_id, burn, request)
    try:
        info = await transcoder.info(key, src)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Couldn't read the file: {e}") from e
    if not info.get("duration"):
        raise HTTPException(409, "Not ready to transcode yet (unknown length)")
    return Response(transcode.playlist(info["duration"]), media_type="application/vnd.apple.mpegurl",
                    headers={"Cache-Control": "no-store"})


async def _hls_segment(kind: str, item_id: int, prof: str, n: int, burn: bool, request: Request):
    kbps, lang = _profile_of(prof)
    key, src = await _hls_input(kind, item_id, burn, request)
    job = await transcoder.job(key, src, kbps, lang)
    path = await job.segment(n)
    if not path:
        raise HTTPException(503, "This part couldn't be made right now")
    return FileResponse(path, media_type="video/mp2t", headers={"Cache-Control": "no-store"})


@app.get("/stream/{kind}/{item_id}/hls/{prof}/index.m3u8", dependencies=auth)
async def hls_playlist(kind: str, item_id: int, prof: str, request: Request):
    """The film or episode at a lower bitrate (HLS), for slow connections; the apps ask when Control says so."""
    return await _hls_playlist(kind, item_id, prof, False, request)


@app.get("/stream/{kind}/{item_id}/hls/{prof}/{n}.ts", dependencies=auth)
async def hls_segment(kind: str, item_id: int, prof: str, n: int, request: Request):
    return await _hls_segment(kind, item_id, prof, n, False, request)


@app.get("/stream/burn/{kind}/{item_id}/hls/{prof}/index.m3u8", dependencies=auth)
async def hls_burn_playlist(kind: str, item_id: int, prof: str, request: Request):
    return await _hls_playlist(kind, item_id, prof, True, request)


@app.get("/stream/burn/{kind}/{item_id}/hls/{prof}/{n}.ts", dependencies=auth)
async def hls_burn_segment(kind: str, item_id: int, prof: str, n: int, request: Request):
    return await _hls_segment(kind, item_id, prof, n, True, request)


# --------------------------------------------------------------------------- status

async def _with_burn(kind: str, item_id: int, st: dict) -> dict:
    """Not in the library but there's a Watch & burn of it: its status (downloading / ready, Play from the burn), so
    every app shows it as there. Watching it to the end burns it (/api/watch or /finished)."""
    if st.get("playable") or st.get("state") not in (None, "none", "searching") or not burns.get(f"{kind}:{item_id}"):
        return st
    try:
        b = await burn_status(kind, item_id)
    except Exception:  # noqa: BLE001  (the burn client is away: the library's answer)
        return st
    return {**_none_status(), **b, "burn": True} if b.get("state") not in (None, "none") else st


def _none_status() -> dict:
    return {"state": "none", "progress": 0.0, "buffered": 0.0, "playable": False, "streamPath": None}


def _best_queue_item(queue: list[dict]) -> dict | None:
    if not queue:
        return None
    torrents = [q for q in queue if q.get("protocol") == "torrent" and q.get("downloadId")]
    return (torrents or queue)[0]


async def _status(kind: str, key: int, src, item, path: str) -> dict:
    if src and not src.torrent:
        _searching.pop((kind, key), None)
        return {"state": "ready", "progress": 1.0, "buffered": 1.0, "playable": True,
                "streamPath": path, "fileName": src.name}
    if item:
        _searching.pop((kind, key), None)
        size = item.get("size") or 0
        left = item.get("sizeleft") or 0
        out = {
            "state": "downloading",
            "progress": round(1 - left / size, 4) if size else 0.0,
            "buffered": 0.0,
            "playable": False,
            "streamPath": None,
            "release": item.get("title"),
            "timeLeft": item.get("timeleft"),
            "message": "; ".join(
                m for sm in item.get("statusMessages") or [] for m in sm.get("messages") or []
            ) or item.get("errorMessage"),
        }
        if item.get("protocol") != "torrent":
            out["message"] = "Usenet downloads can be played after import."
        if src and src.torrent:
            # Make sure qBittorrent is downloading in order as early as possible.
            await qbit.ensure_streaming_mode(src.torrent.hash, src.torrent.file_index)
            t = await qbit.torrent(src.torrent.hash)
            ready = await streaming.ready_from_start(qbit, src)
            # Start once ~20 MB (or 1% of the file, whichever is larger) is ready from the beginning.
            need = min(src.size, max(20 * 1024 * 1024, src.size // 100))
            out["buffered"] = round(min(1.0, ready / need), 3) if need else 1.0
            out["readyBytes"] = ready
            out["playable"] = ready >= need or (t or {}).get("progress", 0) >= 1
            out["streamPath"] = path
            out["fileName"] = src.name
            if t:
                out["progress"] = round(t.get("progress", 0), 4)
                out["downloadSpeed"] = t.get("dlspeed")
                out["sequential"] = bool(t.get("seq_dl"))
                out["seeds"] = t.get("num_seeds")
                out["peers"] = t.get("num_leechs")
        return out
    started = _searching.get((kind, key))
    if (kind, key) in _auto_running or (started and time.monotonic() - started < SEARCH_GRACE):
        return {**_none_status(), "state": "searching"}
    if (kind, key) in _auto_failed:
        return {**_none_status(), "message": _auto_failed[(kind, key)]}
    return _none_status()


# --------------------------------------------------------------------------- activity

@app.get("/api/activity", dependencies=auth)
async def activity():
    """Downloads in progress and torrents that are seeding."""
    async def queue(client: ArrClient, kind: str):
        if not client.enabled:
            return []
        data = await client.get("/queue", pageSize=200, includeMovie="true", includeSeries="true",
                                includeEpisode="true")
        out = []
        for q in (data or {}).get("records", []):
            size = q.get("size") or 0
            title = (q.get("movie") or q.get("series") or {}).get("title") or q.get("title")
            ep = q.get("episode") or {}
            if ep:
                title = f"{title} S{ep.get('seasonNumber', 0):02d}E{ep.get('episodeNumber', 0):02d}"
            out.append({
                "kind": kind,
                "title": title,
                "release": q.get("title"),
                "progress": round(1 - (q.get("sizeleft") or 0) / size, 4) if size else 0,
                "status": q.get("trackedDownloadState") or q.get("status"),
                "timeLeft": q.get("timeleft"),
                "tmdbId": (q.get("movie") or {}).get("tmdbId"),
                "episodeId": q.get("episodeId"),
                "tvdbId": (q.get("series") or {}).get("tvdbId"),
            })
        return out

    async def seeding():
        if not qbit.enabled:
            return []
        r = await qbit._json("/torrents/info", filter="completed", sort="added_on", reverse="true")
        return [{
            "name": t["name"], "size": t.get("size"), "ratio": round(t.get("ratio", 0), 2),
            "uploadSpeed": t.get("upspeed"), "state": t.get("state"), "category": t.get("category"),
        } for t in r[:200]]

    results = await asyncio.gather(queue(radarr, "movie"), queue(sonarr, "episode"), seeding(),
                                   return_exceptions=True)
    m, s, seed = [[] if isinstance(x, Exception) else x for x in results]
    return {"downloading": m + s, "seeding": seed}


# --------------------------------------------------------------------------- libraries (root folders)

class Move(BaseModel):
    root: str


@app.post("/api/movie/{tmdb_id}/move", dependencies=owner)
async def movie_move(tmdb_id: int, body: Move):
    """Move a movie to another library folder (e.g. Kids movies). Radarr moves the files;
    on the same disk this is a rename, so hardlinks to the seeding torrent stay intact."""
    m = await _movie_in_library(tmdb_id)
    if not m:
        raise HTTPException(404, "Movie is not in Radarr")
    roots = await libs.roots(radarr)
    if not any(r["path"] == body.root.rstrip("/") for r in roots):
        raise HTTPException(400, f"{body.root} is not a Radarr root folder")
    await radarr.put("/movie/editor", {"movieIds": [m["id"]], "rootFolderPath": body.root, "moveFiles": True})
    return {"ok": True}


@app.post("/api/series/{tvdb_id}/move", dependencies=owner)
async def series_move(tvdb_id: int, body: Move):
    s = await _series_in_library(tvdb_id)
    if not s:
        raise HTTPException(404, "Series is not in Sonarr")
    roots = await libs.roots(sonarr)
    if not any(r["path"] == body.root.rstrip("/") for r in roots):
        raise HTTPException(400, f"{body.root} is not a Sonarr root folder")
    await sonarr.put("/series/editor", {"seriesIds": [s["id"]], "rootFolderPath": body.root, "moveFiles": True})
    return {"ok": True}


def _under(path: str | None, root: str) -> bool:
    return bool(path) and (path.rstrip("/") + "/").startswith(root.rstrip("/") + "/")


async def _move_failure(client: ArrClient, names: tuple[str, ...]) -> str | None:
    """Message of a recent failed move job in Radarr/Sonarr, if any."""
    try:
        cmds = await client.get("/command") or []
    except ArrError:
        return None
    for c in sorted(cmds, key=lambda c: c.get("queued") or "", reverse=True):
        if c.get("name") in names and c.get("status") == "failed":
            return c.get("message") or c.get("exception") or "the move job failed"
        if c.get("name") in names:
            return None  # newest move job didn't fail
    return None


@app.get("/api/movie/{tmdb_id}/location", dependencies=auth)
async def movie_location(tmdb_id: int, root: str):
    """Has a move to `root` finished? done = the file is in the new folder (or there is no file to move)."""
    m = await _movie_in_library(tmdb_id)
    if not m:
        raise HTTPException(404, "Movie is not in Radarr")
    f = m.get("movieFile") or {}
    path = f.get("path") or (m.get("path", "") + "/" + f.get("relativePath", "") if f else "")
    done = not m.get("hasFile") or (_under(m.get("path"), root) and _under(path, root))
    failed = None if done else await _move_failure(radarr, ("MoveMovie", "BulkMoveMovie", "RenameMovie"))
    return {"done": done, "failed": failed}


@app.get("/api/series/{tvdb_id}/location", dependencies=auth)
async def series_location(tvdb_id: int, root: str):
    s = await _series_in_library(tvdb_id)
    if not s:
        raise HTTPException(404, "Series is not in Sonarr")
    files = await sonarr.get("/episodefile", seriesId=s["id"]) or []
    done = _under(s.get("path"), root) and all(_under(f.get("path"), root) for f in files)
    failed = None if done else await _move_failure(sonarr, ("MoveSeries", "BulkMoveSeries", "RenameSeries"))
    return {"done": done, "failed": failed}


# --------------------------------------------------------------------------- subtitles

@app.get("/api/subtitles/file/{sid}", dependencies=auth)
async def subtitle_file(sid: str, offset: int = 0, translate: str = ""):
    """offset: milliseconds to shift the subtitle (positive = later), for the sync control. translate: a language code
    ("ro") to get it translated by the translation add-on (marked "translated" on the TV)."""
    try:
        text, mime = await subs.fetch(sid)
        if translate:
            if not translate_mod.enabled() or mime != "application/x-subrip":
                raise HTTPException(409, "Subtitle translation isn't set up on the bridge")
            src = (subs._results.get(sid) or {}).get("lang") or "en"
            text = await translate_mod.srt(text, src, re.sub(r"[^a-z-]", "", translate.lower())[:5],
                                           _os_path.join(subs._cache_dir(), f"{sid}.{translate[:5]}.srt"))
        if offset and mime == "application/x-subrip":
            text = subs.shift_srt(text, offset)
    except KeyError:
        raise HTTPException(404, "Unknown subtitle; open the subtitle menu again") from None
    except subs.SubtitleError as e:
        raise HTTPException(e.status, str(e)) from e
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Could not prepare the subtitle: {e}") from e
    return Response(content=text.encode("utf-8"), media_type=f"{mime}; charset=utf-8")


class SavedSubtitle(BaseModel):
    id: str = ""
    lang: str = ""
    langName: str = ""
    provider: str = ""
    label: str = ""
    offset: int = 0
    off: bool = False


@app.get("/api/subtitles/saved/{kind}/{item_id:int}", dependencies=auth)
async def subtitle_saved(kind: str, item_id: int):
    """The subtitle this movie/episode used last time (downloaded once, kept in /config/subtitles)."""
    return {"saved": await asyncio.to_thread(subs.saved, f"{kind}:{item_id}")}


@app.put("/api/subtitles/saved/{kind}/{item_id:int}", dependencies=auth)
async def subtitle_save(kind: str, item_id: int, body: SavedSubtitle):
    if kind not in ("movie", "episode"):
        raise HTTPException(404, "kind must be movie or episode")
    try:
        return {"saved": await asyncio.to_thread(subs.save, f"{kind}:{item_id}", body.model_dump())}
    except KeyError:
        raise HTTPException(404, "That subtitle isn't downloaded on the bridge") from None
    except OSError as e:
        raise HTTPException(500, f"Could not save: {e}") from e


@app.get("/api/subtitles/{kind}/{item_id:int}", dependencies=auth)
async def subtitle_search(kind: str, item_id: int, langs: str = ""):
    """kind: movie (id = tmdbId) or episode (id = Sonarr episode id)."""
    if kind == "movie":
        m = await _movie_in_library(item_id) or await radarr.get("/movie/lookup/tmdb", tmdbId=item_id)
        m = m or {}
        q = subs.Query(kind="movie", imdb_id=m.get("imdbId") or "", title=m.get("title") or "", year=m.get("year"))
        src = (await _movie_source(item_id))[0] if m.get("id") else None
    elif kind == "episode":
        e = await _episode(item_id)
        series = await sonarr.get(f"/series/{e['seriesId']}")
        q = subs.Query(kind="series", imdb_id=series.get("imdbId") or "", season=e["seasonNumber"],
                       episode=e["episodeNumber"], title=series.get("title") or "", year=series.get("year"))
        src = (await _episode_source(item_id))[0]
    else:
        raise HTTPException(404, "kind must be movie or episode")
    if not q.imdb_id:
        return {"subtitles": [], "message": "No IMDb id for this title, so subtitles can't be looked up."}
    if not subs.all_providers(subs._http):
        return {"subtitles": [], "message": "No subtitle services configured on the bridge setup page."}
    q.filename = src.name.removesuffix(".!qB") if src else ""
    q.size = src.size if src else 0
    local = src.existing_path() if src and not src.torrent else None
    q.hash = await asyncio.to_thread(subs.file_hash, local) if local else ""
    q.languages = [x for x in langs.split(",") if x]
    found = await subs.search(q)
    return {"subtitles": found[:80]}


# --------------------------------------------------------------------------- setup web page

# --------------------------------------------------------------------------- users & invites (optional add-on)

class InviteBody(BaseModel):
    name: str = ""
    kind: str = "standard"
    canRequest: bool | None = None
    liveTv: bool = True
    music: bool = True
    validDays: float = 7
    uses: int = 1
    accessDays: float | None = None


class JoinBody(BaseModel):
    code: str
    name: str = ""
    device: str = ""


_join_fails: dict[str, list[float]] = {}


def _client_ip(request: Request) -> str:
    """The real address, also for invite joins that come from outside through the secure port's gate."""
    ip = request.client.host if request.client else "?"
    if ip == "127.0.0.1" and request.headers.get("x-streaminc-unpaired") == "1":
        return request.headers.get("x-forwarded-for", ip)
    return ip


def _from_outside_unpaired(request: Request) -> bool:
    """A device without a certificate reaching the bridge from outside (the secure gate marks it; a client can't fake it)."""
    return request.headers.get("x-streaminc-unpaired") == "1" and bool(request.client) and request.client.host == "127.0.0.1"


def _join_guard(request: Request) -> None:
    """At most 10 wrong codes per address in 10 minutes (invite codes can't be guessed by trying)."""
    ip = _client_ip(request)
    now = time.time()
    _join_fails[ip] = [t for t in _join_fails.get(ip, []) if now - t < 600]
    if len(_join_fails[ip]) >= 10:
        raise HTTPException(429, "Too many wrong codes. Wait 10 minutes and try again.")


def _join_failed(request: Request) -> None:
    _join_fails.setdefault(_client_ip(request), []).append(time.time())


def _invite_link(request: Request, code: str) -> str:
    return str(request.base_url).rstrip("/") + "/join/" + code


def _remote_join() -> dict:
    """Joining from outside: in the streaminc app, this address + the invite code (only with remote access set up)."""
    if not settings.remote_host:
        return {}
    return {"remoteAddress": f"https://{settings.remote_host}:{int(settings.remote_port or settings.secure_port)}"}


# --------------------------------------------------------------------------- secure connection (own CA + TLS gate)

import os as _os_env

TLS_PORT = int(_os_env.environ.get("TLS_PORT", "8788"))
HTTP_PORT = int(_os_env.environ.get("PORT", "8787"))
_authority: tls_mod.Authority | None = None
_gate: tls_mod.Gate | None = None


def authority() -> tls_mod.Authority:
    """The bridge's own certificate authority, in /config/tls (made on first use)."""
    global _authority
    folder = _os_path.join(_os_path.dirname(cfg.CONFIG_FILE) or ".", "tls")
    if _authority is None or _authority.folder != folder:
        _authority = tls_mod.Authority(folder, settings.cert_years * 365, settings.cert_renew_days)
    _authority.cert_days = settings.cert_years * 365
    _authority.renew_days = settings.cert_renew_days
    return _authority


async def _start_gate() -> None:
    global _gate
    try:
        _gate = tls_mod.Gate(await asyncio.to_thread(authority), settings.secure_listen, HTTP_PORT)
        await _gate.start()
    except Exception as e:  # noqa: BLE001 - the bridge must start anyway (plain port keeps working)
        _gate = None
        print(f"Secure connection not started: {e}")


async def _cert_loop() -> None:
    """Once a day: renew the bridge's certificate and revocation list when less than a year is left."""
    while True:
        await asyncio.sleep(86400)
        try:
            done = await asyncio.to_thread(authority().renew_if_due)
            if done:
                await _gate_reload()
                actlog.log("bridge", "certificates", "Renewed by itself: " + " and ".join(done))
        except Exception as e:  # noqa: BLE001
            actlog.log("bridge", "certificates", f"Certificate renewal skipped: {e}", "warning")


async def _gate_reload() -> None:
    if _gate is not None:
        await _gate.restart()


def _secure_info() -> dict:
    a = authority()
    return {"port": settings.secure_port, "listen": settings.secure_listen, "plain": HTTP_PORT,
            "running": bool(_gate and _gate.running), "error": _gate.error if _gate else None,
            "caFingerprint": a.ca_fingerprint(), "caShort": tls_mod.short(a.ca_fingerprint())}


# --------------------------------------------------------------------------- remote access (optional)

duckdns = remote_mod.DuckDns()
own_ddns = remote_mod.CustomDdns()


def _remote_info() -> dict:
    """Where apps can reach the secure port from outside your home (only when set up)."""
    if not settings.remote_host:
        return {}
    return {"remote": {"host": settings.remote_host, "port": int(settings.remote_port or settings.secure_port)}}


async def _duckdns_loop() -> None:
    while True:
        try:
            await duckdns.update(settings.duckdns_domain, settings.duckdns_token)
            await own_ddns.update(settings.ddns_update_url)
        except Exception:  # noqa: BLE001 - never let the updater stop
            pass
        await asyncio.sleep(remote_mod.DUCKDNS_EVERY)


@app.get("/api/remote/check", dependencies=owner)
async def remote_check():
    """Does remote access work? Name → your home's address → the secure port answers as your bridge."""
    if settings.duckdns_token:
        await duckdns.update(settings.duckdns_domain, settings.duckdns_token)
    if settings.ddns_update_url:
        await own_ddns.update(settings.ddns_update_url)
    out = await remote_mod.check(settings.remote_host, int(settings.remote_port or settings.secure_port), authority().ca_pem())
    return {**out, "duckdns": duckdns.last, "ddns": own_ddns.last, "host": settings.remote_host, "port": int(settings.remote_port or settings.secure_port)}


class EnrollBody(BaseModel):
    publicKey: str
    name: str = ""


@app.post("/api/devices/enroll", dependencies=auth)
async def device_enroll(body: EnrollBody, request: Request):
    """Pair a device for the secure connection: it sends the public half of its own key and gets its certificate.
    Allowed with the owner key or an invited user's key (the device then belongs to that user)."""
    u = _user(request)
    # From outside without a certificate (the gate marks it): only a device that just joined with an invite code.
    # The owner's own devices pair at home.
    if _from_outside_unpaired(request):
        if settings.pair_outside == "nobody":
            raise HTTPException(403, "Pairing from outside your home is off: pair this device at home.")
        if not u and settings.pair_outside != "everyone":
            raise HTTPException(403, "Pair your own devices at home (from outside, only invited devices can pair).")
    try:
        rec = await asyncio.to_thread(authority().issue, body.publicKey, body.name or request.headers.get("user-agent", ""),
                                      u["id"] if u else "owner")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    actlog.log("bridge", "devices", f"Device paired: {rec['name']}" + (f" ({u['name']})" if u else " (owner)"))
    return {**rec, "port": settings.secure_port}


@app.get("/api/devices", dependencies=owner)
async def devices_list():
    names = {u["id"]: u["name"] for u in users_store.list()}
    devs = [{**d, "ownerName": "Owner" if d.get("owner") == "owner" else names.get(d.get("owner"), "?")}
            for d in await asyncio.to_thread(authority().devices)]
    return {"devices": devs, "ca": authority().ca_pem(), **_secure_info()}


@app.put("/api/devices/{serial}", dependencies=owner)
async def device_update(serial: str, changes: dict[str, Any]):
    """Revoke a device (its certificate stops working at once) or restore it. Nothing is deleted."""
    try:
        d = await asyncio.to_thread(authority().set_revoked, serial, bool(changes.get("revoked")))
    except KeyError:
        raise HTTPException(404, "No such device")
    await _gate_reload()
    actlog.log("bridge", "devices", f"{'Revoked' if d['revoked'] else 'Restored'}: {d['name']}")
    return d


class CsrBody(BaseModel):
    csr: str
    kind: str = "client"
    name: str = ""
    days: int = 3650
    hosts: list[str] = []


@app.post("/api/certificates/sign", dependencies=owner)
async def certificate_sign(body: CsrBody):
    """The owner signs a certificate request (CSR) with the bridge's own CA: a client certificate for the secure port,
    or a server certificate for one of your own services. Listed with the devices (Revoke / Restore)."""
    try:
        rec = await asyncio.to_thread(authority().sign_csr, body.csr, body.kind, body.name, body.days, body.hosts)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    actlog.log("bridge", "certificates", f"Signed a {rec['kind']} certificate from a request: {rec['name']}"
                 + (f" ({', '.join(rec['names'])})" if rec["names"] else ""))
    return rec


@app.get("/api/certificates/ca.pem", dependencies=owner)
async def certificate_ca():
    """The bridge's CA certificate (to trust its certificates elsewhere)."""
    return Response(authority().ca_pem(), media_type="application/x-pem-file",
                    headers={"Content-Disposition": 'attachment; filename="streaminc-ca.pem"'})


# --------------------------------------------------------------------------- Control + activity log

CONTROL = ("pair_outside", "secure_listen", "secure_port", "home_rows", "app_updates_source", "app_updates_hold", "cert_years", "cert_renew_days", "detect_sweep_hours", "metadata_scan_time", "artfill", "music_mixes", "app_updates_auto",
           "box_os_updates", "box_os_update_time", "box_protect", "box_protect_restart", "box_screen", "box_retry_seconds", "box_cache_gb", "box_details_days",
           "box_screensaver", "box_sleep_tv", "box_refresh", "transcode_home", "transcode_away",
           "box_tint", "box_motion", "box_sounds", "box_welcome", "box_off")


@app.get("/api/home/rows/default", dependencies=owner)
async def home_rows_default():
    return {"rows": [{"key": k, "label": v, "shown": True} for k, v in cfg.HOME_ROWS.items()]}


@app.get("/api/box/control", dependencies=auth)
async def box_control():
    """What the TV boxes do by themselves (set in the setup page → Control); boxes fetch it when they connect."""
    return {"osUpdates": settings.box_os_updates, "osUpdateTime": settings.box_os_update_time,
            "protect": settings.box_protect, "protectRestart": settings.box_protect_restart,
            "screen": settings.box_screen,
            "retrySeconds": settings.box_retry_seconds, "cacheGb": settings.box_cache_gb,
            "detailsDays": settings.box_details_days,
            "screensaverMinutes": settings.box_screensaver, "sleepTv": settings.box_sleep_tv,
            "refresh": settings.box_refresh,
            "tint": settings.box_tint, "motion": settings.box_motion, "sounds": settings.box_sounds, "welcome": settings.box_welcome,
            "off": [x for x in settings.box_off.split(",") if x.strip()]}


class ActivityBody(BaseModel):
    kind: str
    text: str
    level: str = "info"


@app.post("/api/log", dependencies=auth)
async def activity_add(body: ActivityBody, request: Request):
    """A device reports what it did by itself (the TV box: connected, system updated…), for the owner's log."""
    u = _user(request)
    dev = (request.headers.get("x-streaminc-device") or request.headers.get("user-agent") or "device")[:40]
    who = f"{dev} ({u['name']})" if u else dev
    actlog.log(who, body.kind, body.text, body.level if body.level in ("info", "warning", "error") else "info")
    return {"ok": True}


@app.get("/api/log", dependencies=owner)
async def activity_list(limit: int = 300, source: str = "", kind: str = "", level: str = ""):
    items = await asyncio.to_thread(actlog.recent, max(1, min(limit, 5000)), source, kind, level)
    return {"items": items, "sources": await asyncio.to_thread(actlog.sources)}


@app.get("/api/secure", dependencies=auth)
async def secure_info():
    return _secure_info()


# --------------------------------------------------------------------------- app updates (TV, phone, Windows)

def _apps_cache() -> str:
    return _os_path.join(_os_path.dirname(cfg.CONFIG_FILE) or ".", "apps-github")


async def _app_updates_loop() -> None:
    """Every 6 hours: newer apps from GitHub Releases, so devices update even when the bridge wasn't."""
    await asyncio.sleep(60)
    last = None
    while True:
        if settings.app_updates_auto != "off" and settings.app_updates_source in ("both", "github"):
            await appupdates.check_github(settings.app_updates_repo, _apps_cache())
            st = appupdates.status
            msg = f"App updates check: {st.get('message')}" + (f" ({st['release']})" if st.get("release") else "")
            if msg != last:          # only when something changed, not every 6 hours
                actlog.log("bridge", "updates", msg, "warning" if st.get("ok") is False else "info")
                last = msg
        await asyncio.sleep(6 * 3600)


@app.get("/api/apps", dependencies=auth)
async def apps_available():
    """The newest app for each device this bridge has (update zip or GitHub Releases); apps offer to update.
    Control decides from where (both, the update zip, GitHub, off) and which apps are held back."""
    return await asyncio.to_thread(appupdates.available, None, _apps_cache(), *_app_choice())


def _app_choice() -> tuple[str, tuple[str, ...]]:
    return settings.app_updates_source, tuple(p for p in settings.app_updates_hold.split(",") if p)


@app.get("/api/apps/status", dependencies=owner)
async def apps_status():
    source, hold = _app_choice()
    return {**appupdates.status, "repo": settings.app_updates_repo, "source": source, "hold": list(hold),
            "apps": await asyncio.to_thread(appupdates.available, None, _apps_cache(), source, hold)}


@app.post("/api/apps/check", dependencies=owner)
async def apps_check():
    """Check GitHub Releases now (the setup page's button)."""
    await appupdates.check_github(settings.app_updates_repo, _apps_cache())
    return await apps_status()


@app.get("/apps/{name}", dependencies=auth)
async def app_download(name: str):
    from fastapi.responses import FileResponse
    path = await asyncio.to_thread(appupdates.file_path, name, None, _apps_cache(), *_app_choice())
    if not path:
        raise HTTPException(404, "No such app file")
    media = ("application/vnd.android.package-archive" if name.endswith(".apk") else
             "application/vnd.debian.binary-package" if name.endswith(".deb") else
             "application/vnd.microsoft.portable-executable" if name.endswith(".exe") else "application/zip")
    return FileResponse(path, media_type=media, filename=name)


# --------------------------------------------------------------------------- watched ✓ / Continue watching sync

def _watch_store() -> watch_mod.WatchStore:
    return watch_mod.WatchStore(_os_path.join(_os_path.dirname(cfg.CONFIG_FILE) or ".", "watch"))


def _account(request: Request) -> str:
    """Whose Watched ✓ / Continue watching: the account, per profile (the main profile keeps the old history)."""
    acct = _account_id(request)
    pid = _profile(request)["id"]
    return acct if pid == profiles_mod.MAIN else f"{acct}.{pid}"


@app.post("/api/diag/player", dependencies=auth)
async def diag_player(body: dict):
    """An app reports that playback stopped early / failed (shown in the setup page's Playback log)."""
    streaming.log_player(body if isinstance(body, dict) else {})
    return {"ok": True}


@app.get("/api/diag/playback", dependencies=owner)
async def diag_playback():
    """The last stream requests (file, sizes, bytes sent, how each ended) and the apps' reports, newest first."""
    return {"entries": list(reversed(streaming.LOG))}


def _profile_features(request: Request) -> dict:
    f = _features(_user(request))
    if _profile(request).get("kids"):   # a Kids profile: watch only, no downloads / requests
        f["requests"] = False
        f["musicRequests"] = False
    return f


class ProfileBody(BaseModel):
    name: str = ""
    kids: bool = False
    color: int = 0
    pin: str | None = None


class PinBody(BaseModel):
    pin: str | None = None      # the current PIN (when one is set)
    newPin: str | None = None   # the new one; null = no PIN


def _profiles_guard(request: Request, pin: str | None) -> None:
    """Adding / changing profiles or the PIN: not from a Kids profile, and with the PIN when one is set."""
    if _profile(request).get("kids"):
        raise HTTPException(403, "Switch to a grown-up profile first")
    try:
        ok = _profiles_store().check_pin(_account_id(request), pin, _client_ip(request))
    except PermissionError as e:
        raise HTTPException(429, str(e)) from e
    if not ok:
        raise HTTPException(403, "Wrong PIN")


@app.get("/api/profiles", dependencies=auth)
async def profiles_list(request: Request):
    """Who's watching: this account's profiles, the one in use, and whether a PIN is set."""
    u = _user(request)
    out = await asyncio.to_thread(_profiles_store().list, _account_id(request), (u or {}).get("name") or "")
    return {**out, "current": _profile(request)}


@app.post("/api/profiles", dependencies=auth)
async def profiles_add(body: ProfileBody, request: Request):
    _profiles_guard(request, body.pin)
    try:
        return await asyncio.to_thread(_profiles_store().add, _account_id(request), body.name, body.kids, body.color)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.put("/api/profiles/{profile_id}", dependencies=auth)
async def profiles_update(profile_id: str, changes: dict[str, Any], request: Request):
    """Rename, colour, Kids on/off, or remove (hidden; its history stays). Needs the PIN when one is set."""
    _profiles_guard(request, changes.pop("pin", None))
    try:
        return await asyncio.to_thread(_profiles_store().update, _account_id(request), profile_id,
                                       {k: v for k, v in changes.items() if k in ("name", "color", "kids", "hidden")})
    except KeyError:
        raise HTTPException(404, "No such profile")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/profiles/pin", dependencies=auth)
async def profiles_pin(body: PinBody, request: Request):
    """Set, change or remove the PIN (asked when leaving a Kids profile and for changing profiles)."""
    _profiles_guard(request, body.pin)
    try:
        await asyncio.to_thread(_profiles_store().set_pin, _account_id(request), body.newPin or None)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"pinSet": bool(body.newPin)}


@app.post("/api/profiles/unlock", dependencies=auth)
async def profiles_unlock(body: PinBody, request: Request):
    """Leaving a Kids profile for a grown-up one: is this the PIN?"""
    try:
        ok = await asyncio.to_thread(_profiles_store().check_pin, _account_id(request), body.pin, _client_ip(request))
    except PermissionError as e:
        raise HTTPException(429, str(e)) from e
    if not ok:
        raise HTTPException(403, "Wrong PIN")
    return {"ok": True}


@app.get("/api/watch", dependencies=auth)
async def watch_get(request: Request):
    """Watched ✓ and Continue watching for this account (the same on every device)."""
    return await asyncio.to_thread(_watch_store().get, _account(request))


@app.put("/api/watch", dependencies=auth)
async def watch_put(body: dict[str, Any], request: Request):
    """Changes from one device (newest wins); returns everything, so the device can catch up too. A Watch & burn
    watched to the end (any app, any player) is burned."""
    out = await asyncio.to_thread(_watch_store().merge, _account(request), body)
    done = {k for k, v in ((body or {}).get("marks") or {}).items() if isinstance(v, dict) and v.get("w")}
    for key, v in ((body or {}).get("progress") or {}).items():
        p = (v.get("p") or {}) if isinstance(v, dict) else {}
        if isinstance(p, dict) and p.get("durationMs") and (p.get("positionMs") or 0) / p["durationMs"] >= burn_mod.WATCHED:
            done.add(key)
    for key in done:
        if isinstance(key, str) and burns.get(key):
            await _burn_delete(key)
    return out


@app.get("/api/watch/household", dependencies=auth)
async def watch_household(key: str, request: Request):
    """Who else at home has seen this title (details page): the other profiles of this account, with Watched ✓, how far
    they got and their own rating. A Kids profile sees nobody's (grown-ups' viewing stays private from children)."""
    me = _profile(request)
    if me.get("kids"):
        return {"people": []}
    acct = _account_id(request)
    plist = (await asyncio.to_thread(_profiles_store().list, acct, "")).get("profiles") or []
    store, out = _watch_store(), []
    for p in plist:
        if p["id"] == me["id"]:
            continue
        doc = await asyncio.to_thread(store.get, acct if p["id"] == profiles_mod.MAIN else f"{acct}.{p['id']}")
        mark = (doc["marks"].get(key) or {}).get("w")
        prog = ((doc["progress"].get(key) or {}).get("p") or {})
        frac = prog.get("positionMs", 0) / prog["durationMs"] if isinstance(prog, dict) and prog.get("durationMs") else 0
        rate = ((doc.get("rates") or {}).get(key) or {}).get("r")
        if mark or frac > 0.02 or rate is not None:
            out.append({"name": p["name"], "color": p.get("color", 0), "kids": bool(p.get("kids")), "watched": bool(mark),
                        "progress": round(frac, 3) if not mark else 1.0, "rate": rate})
    return {"people": out}


class DeleteBody(BaseModel):
    confirm: bool = False


@app.post("/api/{kind}/{item_id:int}/delete", dependencies=owner)
async def delete_title(kind: str, item_id: int, body: DeleteBody, request: Request):
    """Delete from your server (v2.0, owner only, after a confirm on the TV). Radarr/Sonarr remove the title and move
    its files to their Recycle bin, so it can be put back. If the recycle bin is off, nothing is deleted: the owner is
    asked to turn it on first (Settings → Media Management → Recycle Bin). kind: movie (TMDB id) or series (TVDB id)."""
    if kind not in ("movie", "series"):
        raise HTTPException(404, "Unknown kind")
    if not body.confirm:
        raise HTTPException(400, "Confirm first")
    if _profile(request).get("kids"):
        raise HTTPException(403, "Not from a Kids profile")
    arr = radarr if kind == "movie" else sonarr
    mm = await arr.get("/config/mediamanagement")
    if not (mm or {}).get("recycleBin"):
        raise HTTPException(409, f"Turn on the Recycle bin in {'Radarr' if kind == 'movie' else 'Sonarr'} first "
                                 "(Settings → Media Management), so a delete can be undone")
    found = await arr.get("/movie" if kind == "movie" else "/series", **({"tmdbId": item_id} if kind == "movie" else {"tvdbId": item_id}))
    found = [x for x in (found or []) if x.get("tmdbId" if kind == "movie" else "tvdbId") == item_id]
    if not found:
        raise HTTPException(404, "Not on your server")
    title = found[0].get("title") or str(item_id)
    await arr.delete(f"/{'movie' if kind == 'movie' else 'series'}/{found[0]['id']}", deleteFiles="true", addImportExclusion="false")
    dev = (request.headers.get("x-streaminc-device") or "device")[:40]
    actlog.log(dev, "delete", f"Deleted {title} (in the {'Radarr' if kind == 'movie' else 'Sonarr'} recycle bin)", "warning")
    return {"ok": True, "title": title, "recycleBin": mm["recycleBin"]}


@app.get("/api/users", dependencies=owner)
async def users_list(request: Request):
    users = [{**u, "link": _invite_link(request, u["code"]) if u.get("code") else None} for u in users_store.list()]
    return {"users": [u for u in users if not u.get("mergedInto")],
            "merged": [u for u in users if u.get("mergedInto")],
            # older one-off invites (each made a new user); new users have their own code instead
            "invites": [{**i, "link": _invite_link(request, i["code"]), **_remote_join()} for i in users_store.invites() if not i.get("user")],
            "ownerKeySet": bool(settings.api_key), **_remote_join()}


class UserBody(BaseModel):
    name: str = ""
    kind: str = "standard"
    canRequest: bool | None = None
    liveTv: bool = True
    music: bool = True
    accessDays: float | None = None


@app.post("/api/users", dependencies=owner)
async def user_create(body: UserBody, request: Request):
    """A person, with their own invite code: every device that uses it joins this same user (shared profiles,
    Continue watching, Watched)."""
    try:
        user, code = await asyncio.to_thread(users_store.create_user, body.name, body.kind, body.canRequest, body.liveTv,
                                             body.music, body.accessDays)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(500, f"Could not save users.json: {e}") from e
    return {"user": user, "code": code, "link": _invite_link(request, code), **_remote_join()}


@app.post("/api/users/{user_id}/code", dependencies=owner)
async def user_new_code(user_id: str, request: Request):
    """A new invite code for this user (the old one stops; devices already in keep working)."""
    try:
        code = await asyncio.to_thread(users_store.new_code, user_id)
    except KeyError:
        raise HTTPException(404, "No such user")
    return {"code": code, "link": _invite_link(request, code), **_remote_join()}


class MergeBody(BaseModel):
    into: str


def _merge_account_data(source: str, target: str) -> None:
    """History and profiles of a merged user go to the user that stays (newest change wins). The source's files stay."""
    ws, ps = _watch_store(), _profiles_store()
    mapping = ps.import_from(source, target)
    for spid, dpid in mapping.items():
        src = source if spid == profiles_mod.MAIN else f"{source}.{spid}"
        dst = target if dpid == profiles_mod.MAIN else f"{target}.{dpid}"
        ws.merge(dst, ws.get(src))


@app.post("/api/users/{user_id}/merge", dependencies=owner)
async def user_merge(user_id: str, body: MergeBody):
    """The same person twice: user_id's devices, profiles and history join body.into; user_id is hidden (kept)."""
    try:
        out = await asyncio.to_thread(users_store.merge, user_id, body.into)
    except KeyError:
        raise HTTPException(404, "No such user")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    await asyncio.to_thread(_merge_account_data, user_id, body.into)
    await asyncio.to_thread(authority().move_owner, user_id, body.into)
    return out


@app.post("/api/invites", dependencies=owner)
async def invite_create(body: InviteBody, request: Request):
    try:
        inv = await asyncio.to_thread(users_store.create_invite, body.name, body.kind, body.canRequest, body.liveTv,
                                      body.music, body.validDays, body.uses, body.accessDays)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(500, f"Could not save users.json: {e}") from e
    return {**inv, "link": _invite_link(request, inv["code"]), **_remote_join()}


@app.post("/api/invites/{code}/cancel", dependencies=owner)
async def invite_cancel(code: str):
    try:
        return await asyncio.to_thread(users_store.cancel_invite, code)
    except KeyError:
        raise HTTPException(404, "No such invite")


@app.put("/api/users/{user_id}", dependencies=owner)
async def user_update(user_id: str, changes: dict[str, Any]):
    """Change what a user may do, or revoke / restore them (nobody is ever deleted)."""
    try:
        out = await asyncio.to_thread(users_store.update, user_id, changes)
    except KeyError:
        raise HTTPException(404, "No such user")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if "revoked" in changes:  # a revoked user's devices lose their secure connection too (and get it back)
        if await asyncio.to_thread(authority().revoke_owner, user_id, bool(changes["revoked"])):
            await _gate_reload()
        actlog.log("bridge", "users", f"User {'revoked' if changes['revoked'] else 'restored'}: "
                     f"{out.get('name', user_id) if isinstance(out, dict) else user_id}")
    return out


@app.get("/api/join/{code}")
async def join_peek(code: str, request: Request):
    """What an invite is for (no key needed: the code is the secret)."""
    _join_guard(request)
    inv = users_store.peek(code)
    if inv is None:
        _join_failed(request)
        raise HTTPException(404, "This invite code isn't valid (wrong, used up, cancelled or expired)")
    u = users_store.get(inv["user"]) if inv.get("user") else None
    return {"code": inv["code"], "name": (u or inv).get("name") or "", "kind": (u or inv).get("kind") or "standard"}


@app.post("/api/join")
async def join(body: JoinBody, request: Request):
    """Redeem an invite code (TV or phone): returns this device's own key."""
    _join_guard(request)
    if settings.pair_outside == "nobody" and _from_outside_unpaired(request):
        raise HTTPException(403, "Joining from outside your home is off: join with this code at home.")
    got = await asyncio.to_thread(users_store.redeem, body.code, body.name,
                                  body.device or request.headers.get("user-agent", ""))
    if got is None:
        _join_failed(request)
        raise HTTPException(404, "This invite code isn't valid (wrong, used up, cancelled or expired)")
    user, key = got
    return {"key": key, "user": _whoami(user)}


@app.get("/join/{code}", include_in_schema=False)
async def join_page(code: str):
    from . import join_page as jp
    return Response(jp.page(users_mod.normalize_code(code), VERSION), media_type="text/html")


@app.get("/", include_in_schema=False)
async def setup_ui():
    """Web page to configure the bridge: http://SERVER:8787/"""
    return setup_page.page()


@app.get("/api/config", dependencies=owner)
async def get_config():
    return {"values": cfg.export(settings), "configFile": cfg.CONFIG_FILE,
            "homeRows": [{"key": k, "label": cfg.HOME_ROWS[k], "shown": shown} for k, shown in cfg.home_rows(settings.home_rows)]}


@app.post("/api/config", dependencies=owner)
async def save_config(values: dict[str, Any]):
    old_host = settings.remote_host
    before = cfg.export(settings)
    if str(values.get("secure_listen", "")).strip() == str(HTTP_PORT):
        raise HTTPException(400, f"Secure port the bridge listens on: {HTTP_PORT} is the plain port, choose another")
    try:
        cfg.apply(settings, values)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if _gate is not None and _gate.port != settings.secure_listen:   # the gate moves to the new port at once
        _gate.port = settings.secure_listen
        await _gate.restart()
    if settings.remote_host != old_host:  # the bridge's certificate also carries the public name
        try:
            await asyncio.to_thread(authority().make_server_cert, [settings.remote_host] if settings.remote_host else [])
            await _gate_reload()
        except Exception:  # noqa: BLE001 - informational only (apps pin the CA, not the name)
            pass
    try:
        cfg.save(settings)
    except OSError as e:
        raise HTTPException(
            500, f"Could not write {cfg.CONFIG_FILE}: {e}. Mount a writable folder at /config."
        ) from e
    rebuild_clients()
    after = cfg.export(settings)
    changed = [k for k in after if after[k] != before.get(k)]
    if changed:
        shown = [f"{k} = {after[k]}" if k in CONTROL else (f"{k} (changed)" if cfg.EDITABLE[k][1] == "secret" else k)
                 for k in changed]
        actlog.log("bridge", "settings", "Settings saved: " + "; ".join(shown))
    return {"ok": True}


@app.post("/api/config/test/{service}", dependencies=owner)
async def test_config(service: str, values: dict[str, Any]):
    """Try the values typed in the form without saving them."""
    tmp = cfg.Settings()
    for k, v in cfg.export(settings).items():
        setattr(tmp, k, v)
    try:
        cfg.apply(tmp, values)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    r, s, q, t = make_clients(tmp)
    try:
        if service in ("radarr", "sonarr"):
            client = r if service == "radarr" else s
            if not client.enabled:
                return {"ok": False, "error": "Enter the URL and API key"}
            status, roots, profiles = await asyncio.gather(
                client.system_status(), client.get("/rootfolder"), client.get("/qualityprofile")
            )
            return {
                "ok": True,
                "message": f"Connected to {status.get('appName', service)} {status.get('version', '')}",
                "rootFolders": [x["path"] for x in roots or []],
                "profiles": [x["name"] for x in profiles or []],
            }
        if service == "qbittorrent":
            if not q.enabled:
                return {"ok": False, "error": "Enter the URL"}
            return {"ok": True, "message": f"Connected to qBittorrent {await q.version()}"}
        if service == "subtitles":
            from .config import settings as live
            saved = {k: getattr(live, k) for k in ("subtitle_addons", "romanian_sources", "subsro_api_key")}
            for k in saved:
                setattr(live, k, getattr(tmp, k))
            try:
                q = subs.Query(kind="movie", imdb_id="tt0133093", title="The Matrix", year=1999, languages=["ro"])
                rows = []
                for p in subs.all_providers(subs._http):
                    try:
                        found = await p.search(q)
                        ro = [f for f in found if subs.norm_lang(f.lang) == "ro"]
                        rows.append({"name": p.name, "ok": True, "count": len(ro)})
                    except Exception as e:  # noqa: BLE001
                        msg = str(e)
                        if "403" in msg:
                            msg = "blocked (HTTP 403) — the site refuses this connection"
                        rows.append({"name": p.name, "ok": False, "error": msg[:160]})
            finally:
                for k, v in saved.items():
                    setattr(live, k, v)
            good = sum(1 for r in rows if r["ok"])
            return {"ok": good > 0, "message": f"{good} of {len(rows)} sources answered", "sources": rows,
                    "error": "No source answered" if not good else None}
        if service == "aurral":
            if not (tmp.music_url and tmp.music_api_key):
                return {"ok": False, "error": "Enter the music server address and the aurral API key"}
            a2 = mreq.AurralRequests(tmp.music_url, tmp.music_api_key)
            st = await a2.status()
            await a2.search("test")
            return {"ok": True, "message": f"aurral {st.get('version', '')} accepts the key: music requests go to aurral"}
        if service == "music":
            m2 = make_music(tmp)
            if not m2.enabled:
                return {"ok": False, "error": "Enter the music server address and username"}
            info = await m2.ping()
            artists = await m2.artists()
            return {"ok": True, "message": f"{info['server']} {info['version'] or ''} works: {len(artists)} artists"}
        if service == "tvheadend":
            t2 = make_tvh(tmp)
            if not t2.enabled:
                return {"ok": False, "error": "Enter the Tvheadend address (e.g. http://192.168.1.20:9981)"}
            info = await t2.server_info()
            chans = await t2.channels(ttl=0)
            try:
                profs, fb = await t2.profiles(), await t2.fallback_profile()
            except tvh_mod.TvhError:
                profs, fb = [], None
            extra = (f"; stream profiles: {', '.join(profs)}" if profs else "") + (
                f"; channels the TV can't decode will use \"{fb}\"" if fb else
                "; no transcoding profile found (add one in Tvheadend → Stream → Stream profiles for SD/MPEG-2 channels)")
            return {"ok": True, "message": f"Tvheadend {info.get('sw_version', '')} works: {len(chans)} channels{extra}"}
        if service == "prowlarr2":
            p2 = Prowlarr(tmp.prowlarr2_url, tmp.prowlarr2_key)
            if not p2.enabled:
                return {"ok": False, "error": "Enter Prowlarr2's address and API key (or leave empty to skip)"}
            info = await p2.ping()
            return {"ok": True, "message": f"Prowlarr2 {info.get('version', '')} works. Burns go to its download client: "
                                           f"{ {'deluge': 'Deluge', 'transmission': 'Transmission'}.get(tmp.burn_client, 'qBittorrent') }."}
        if service == "transmission":
            t = Transmission(tmp.transmission_url, tmp.transmission_user, tmp.transmission_pass)
            if not t.enabled:
                return {"ok": False, "error": "Enter Transmission's address (or leave empty to skip)"}
            ver, n = await t.version(), len(await t.all())
            return {"ok": True, "message": f"Transmission {ver} works: {n} torrent{'s' if n != 1 else ''} there"}
        if service == "deluge":
            d = Deluge(tmp.deluge_url, tmp.deluge_pass)
            if not d.enabled:
                return {"ok": False, "error": "Enter Deluge's Web UI address (or leave empty to skip)"}
            n = len(await d.all())
            return {"ok": True, "message": f"Deluge works: {n} torrent{'s' if n != 1 else ''} there"}
        if service == "mdblist":
            m = ext_ratings.MdbList(tmp.mdblist_key)
            if not m.enabled:
                return {"ok": False, "error": "Enter an MDBList key (or leave empty to skip)"}
            got = await m.fetch("movie", 550)  # Fight Club
            if not got:
                return {"ok": False, "error": "MDBList answered without ratings (daily limit reached, or try later)"}
            return {"ok": True, "message": "MDBList works: " + ", ".join(f"{r['label']} {r['display']}" for r in got)}
        if service == "tmdb":
            if not t.enabled:
                return {"ok": False, "error": "Enter a TMDB key (or leave empty to skip)"}
            data = await t.get("/movie/now_playing", ttl=0, region=tmp.tmdb_region)
            return {"ok": True, "message": f"TMDB works: {len(data.get('results', []))} movies in cinemas in {tmp.tmdb_region}"}
    except (ArrError, QbitError, ProwlarrError, DelugeError) as e:
        return {"ok": False, "error": str(e)}
    except Exception as e:  # noqa: BLE001 - shown to the user in the page
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    raise HTTPException(404, "unknown service")


@app.get("/api/config/pathcheck", dependencies=owner)
async def path_check():
    """Take a few real files from Radarr/Sonarr/qBittorrent and check the bridge can see them."""
    import os

    samples: list[tuple[str, str]] = []

    async def radarr_files():
        if radarr.enabled:
            movies, roots = await asyncio.gather(radarr.get("/movie"), libs.roots(radarr))
            done = set()
            for m in movies:
                root = libs.item_root(m, roots)
                if m.get("movieFile") and root not in done:
                    done.add(root)
                    samples.append((f"Radarr '{libs.label(root or '/')}'", m["movieFile"]["path"]))
            for r in roots:
                if r["path"] not in done:
                    samples.append((f"Radarr '{r['label']}' folder", r["path"]))

    async def sonarr_files():
        if sonarr.enabled:
            series, roots = await asyncio.gather(sonarr.get("/series"), libs.roots(sonarr))
            done = set()
            for sr in series:
                root = libs.item_root(sr, roots)
                if root in done or not (sr.get("statistics") or {}).get("episodeFileCount"):
                    continue
                files = await sonarr.get("/episodefile", seriesId=sr["id"])
                if files:
                    done.add(root)
                    samples.append((f"Sonarr '{libs.label(root or '/')}'", files[0]["path"]))
            for r in roots:
                if r["path"] not in done:
                    samples.append((f"Sonarr '{r['label']}' folder", r["path"]))

    async def qbit_files():
        if qbit.enabled:
            # Finished downloads only: a torrent that is queued, fetching metadata or just started may have no file
            # on disk yet, which is not a folder problem. Unfinished ones are used only when nothing has finished,
            # and only once they have written something.
            ts = await qbit._json("/torrents/info", filter="completed", sort="completion_on", reverse="true", limit=3)
            if not ts:
                ts = [t for t in await qbit._json("/torrents/info", sort="added_on", reverse="true", limit=10)
                      if (t.get("downloaded") or 0) > 0 or (t.get("progress") or 0) > 0][:3]
            for t in ts:
                samples.append(("qBittorrent download", t.get("content_path") or t.get("save_path")))
            # The folders qBittorrent itself writes to (default, incomplete, per-category).
            prefs = await qbit._json("/app/preferences")
            if prefs.get("save_path"):
                samples.append(("qBittorrent default save folder", prefs["save_path"]))
            if prefs.get("temp_path_enabled") and prefs.get("temp_path"):
                samples.append(("qBittorrent incomplete folder", prefs["temp_path"]))
            cats = await qbit._json("/torrents/categories")
            for name, c in (cats or {}).items():
                if c.get("savePath"):
                    samples.append((f"qBittorrent category '{name}'", c["savePath"]))

    errors = []
    for name, fn in (("Radarr", radarr_files), ("Sonarr", sonarr_files), ("qBittorrent", qbit_files)):
        try:
            await fn()
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    return {**diagnose_paths(samples), "errors": errors}


def _real_mounts() -> list[str]:
    """Folders actually mounted into this container (docker volumes), from /proc/self/mountinfo."""
    import os

    skip = ("/proc", "/sys", "/dev", "/etc/", "/run", "/tmp")
    out = []
    try:
        with open("/proc/self/mountinfo") as f:
            for line in f:
                mp = line.split()[4].replace("\\040", " ")
                if mp != "/" and not mp.startswith(skip) and mp not in ("/etc", "/config") and os.path.isdir(mp):
                    out.append(mp)
    except OSError:
        pass
    return sorted(set(out))


def diagnose_paths(samples: list[tuple[str, str]]) -> dict:
    """Explain in plain words why files are (not) visible, and what to change."""
    import os

    hints: list[str] = []
    checks = []
    for source, remote in samples:
        local = settings.map_path(remote)
        ok = os.path.exists(local) or os.path.exists(local + ".!qB")
        why = ""
        if not ok:
            # The folder that should be a volume: the mapped destination, or the first path component.
            top = next(
                (dst for src, dst in settings.path_mappings
                 if remote == src or remote.startswith(src.rstrip("/") + "/")),
                "/" + local.strip("/").split("/")[0],
            )
            if not os.path.isdir(top):
                why = f"{top} is not mounted in the bridge."
                hints.append(
                    f"Add a volume line for {top} in docker-compose.yml, e.g.  - /your/real/folder:{top}:ro"
                )
            elif not os.access(top, os.R_OK | os.X_OK):
                why = f"{top} is mounted but the bridge is not allowed to read it."
                hints.append(f"Make {top} readable (check folder permissions on the server).")
            elif not os.listdir(top):
                why = f"{top} is mounted but EMPTY."
                hints.append(
                    f"{top} is empty inside the bridge: the LEFT side of its volume line in docker-compose.yml "
                    f"is not your real folder (Docker silently creates an empty one). Use the same host folder "
                    f"that your {source.split()[0]} container mounts at {top}. "
                    f"If that folder is on a USB / network drive, also recreate the bridge after the drive is "
                    f"mounted (docker compose up -d --force-recreate): containers started before the drive "
                    f"was mounted only see an empty folder."
                )
            else:
                sample = ", ".join(sorted(os.listdir(top))[:4])
                why = f"{top} has other content ({sample}…) but not this file."
                hints.append(
                    f"{top} is mounted, but it's a different folder than the one {source.split()[0]} uses. "
                    f"Compare the volume lines of both containers."
                )
        checks.append({"source": source, "remote": remote, "local": local, "exists": ok, "why": why})

    # Mappings whose left side matches none of the paths the apps report are mistakes.
    unused = [f"{src} = {dst}" for src, dst in settings.path_mappings
              if samples and not any(r == src or r.startswith(src.rstrip("/") + "/") for _, r in samples)]
    if unused:
        tops = sorted({"/" + r.strip("/").split("/")[0] for _, r in samples})
        hints.append(
            f"These mappings are never used: {'; '.join(unused)}. The left side must be the path AS "
            f"Radarr/Sonarr/qBittorrent SHOW IT (here: {', '.join(tops)}), not the folder on your server. "
            f"If you mount your folders at those same paths in docker-compose.yml, just leave the mappings box empty."
        )
    mounts = _real_mounts()
    return {
        "checks": checks,
        "hints": list(dict.fromkeys(hints)),
        "visibleFolders": [
            {"path": m, "exists": True, "entries": len(os.listdir(m)) if os.access(m, os.R_OK) else -1}
            for m in mounts
        ],
    }


# --------------------------------------------------------------------------- seeding safety

# qBittorrent "when ratio/seeding time is reached" action codes
_QBIT_ACTIONS = {0: "Pause/Stop torrent", 1: "Remove torrent", 2: "Enable super seeding", 3: "Remove torrent and its files"}


async def _arr_safety(client: ArrClient, name: str, media_folder: str) -> list[dict]:
    out = []
    if not client.enabled:
        return out
    mm = await client.get("/config/mediamanagement")
    out.append({
        "app": name, "setting": "Media Management → Use Hardlinks instead of Copy",
        "ok": bool(mm.get("copyUsingHardlinks")),
        "fix": f"{name} → Settings → Media Management (Show Advanced) → Importing → turn ON 'Use Hardlinks instead of Copy'.",
    })
    for dc in await client.get("/downloadclient"):
        if not dc.get("enable") or dc.get("protocol") != "torrent":
            continue
        fields = {f.get("name"): f.get("value") for f in dc.get("fields") or []}
        if "sequentialOrder" in fields:
            out.append({
                "app": name, "setting": f"Download Clients → {dc.get('name')} → Sequential Order (for streaming)",
                "ok": bool(fields.get("sequentialOrder")) and bool(fields.get("firstAndLast", True)),
                "fix": f"{name} → Settings → Download Clients → {dc.get('name')} (Show Advanced) → turn ON "
                       f"'Sequential Order' and 'First and Last First', so new downloads can be streamed "
                       f"within seconds instead of after most of the file has downloaded.",
                "warnOnly": True,
            })
        removes = bool(dc.get("removeCompletedDownloads"))
        out.append({
            "app": name, "setting": f"Download Clients → {dc.get('name')} → Remove Completed",
            "ok": not removes,
            "fix": f"{name} → Settings → Download Clients → {dc.get('name')} → turn OFF 'Remove Completed' "
                   f"(otherwise {name} removes the torrent after import and it stops seeding).",
        })
    return out


def _same_disk(a: str, b: str) -> bool | None:
    import os
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return None


@app.get("/api/config/safety", dependencies=owner)
async def seeding_safety():
    """Check the settings that decide whether downloads stay on disk and keep seeding."""
    checks: list[dict] = []
    errors: list[str] = []
    for client, name, folder in ((radarr, "Radarr", "/movies"), (sonarr, "Sonarr", "/tv")):
        try:
            checks += await _arr_safety(client, name, folder)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    if qbit.enabled:
        try:
            p = await qbit._json("/app/preferences")
            act = p.get("max_ratio_act", 0)
            limited = any(p.get(k) for k in ("max_ratio_enabled", "max_seeding_time_enabled",
                                             "max_inactive_seeding_time_enabled"))
            checks.append({
                "app": "qBittorrent", "setting": "Options → BitTorrent → Seeding limits",
                "ok": not limited or act in (0, 2),
                "detail": "no limit" if not limited else f"when reached: {_QBIT_ACTIONS.get(act, act)}",
                "fix": "qBittorrent → Tools → Options → BitTorrent → Seeding Limits: untick the limits, or set "
                       "the action to 'Stop torrent' (never 'Remove torrent' / 'Remove torrent and its files').",
            })
        except Exception as e:  # noqa: BLE001
            errors.append(f"qBittorrent: {e}")
    # Hardlinks only work when downloads and media are on the same disk/filesystem.
    # Use the real folders: qBittorrent's save path and every Radarr/Sonarr root folder.
    import os
    dl_dirs: list[str] = []
    if qbit.enabled:
        try:
            p = await qbit._json("/app/preferences")
            dl_dirs = [settings.map_path(x) for x in (p.get("save_path"), p.get("temp_path") if p.get("temp_path_enabled") else None) if x]
        except Exception:  # noqa: BLE001
            pass
    if not dl_dirs and os.path.isdir("/downloads"):
        dl_dirs = ["/downloads"]
    media_dirs = []
    for client in (radarr, sonarr):
        for r in await libs.roots(client):
            media_dirs.append((r["label"], settings.map_path(r["path"])))
    for dl in dl_dirs:
        for label, media in media_dirs:
            same = _same_disk(dl, media)
            if same is None:
                continue
            checks.append({
                "app": "Disks", "setting": f"Downloads ({dl}) and {label} ({media}) on the same disk (needed for hardlinks)",
                "ok": same,
                "fix": f"{dl} and {media} are on different disks, so hardlinks are impossible: Radarr/Sonarr will COPY "
                       f"each file (seeding still works, but every title uses double space). Keep downloads and media "
                       f"on the same disk, inside ONE mount shared by qBittorrent, Radarr and Sonarr.",
                "warnOnly": True,
            })
    return {"checks": checks, "errors": errors}
