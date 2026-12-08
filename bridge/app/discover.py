"""Netflix-style home rows built from TMDB (the same source Seerr uses).

Rows change every day: streaming services, genres, "Because you watched…" picks and
the hero banner are rotated with a date-based seed, so the TV shows something new each morning.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import random
import time
from typing import Any, Awaitable, Callable

import httpx

from .arr import ArrClient, ArrError, pick_image
from .config import settings

IMG = "https://image.tmdb.org/t/p/"

# TMDB watch-provider ids. Rows that come back empty for your region are dropped.
PROVIDERS = [
    (8, "Netflix"),
    (337, "Disney+"),
    (9, "Prime Video"),
    (1899, "Max"),
    (350, "Apple TV+"),
    (531, "Paramount+"),
    (15, "Hulu"),
    (1773, "SkyShowtime"),
]

MOVIE_GENRES = {
    28: "Action", 12: "Adventure", 16: "Animation", 35: "Comedy", 80: "Crime", 99: "Documentary",
    18: "Drama", 10751: "Family", 14: "Fantasy", 36: "History", 27: "Horror", 10402: "Music",
    9648: "Mystery", 10749: "Romance", 878: "Science Fiction", 53: "Thriller", 10752: "War", 37: "Western",
}
TV_GENRES = {
    10759: "Action & Adventure", 16: "Animation", 35: "Comedy", 80: "Crime", 99: "Documentary",
    18: "Drama", 10751: "Family", 10762: "Kids", 9648: "Mystery", 10765: "Sci-Fi & Fantasy",
    10768: "War & Politics", 37: "Western",
}
GENRE_HINTS = {
    "Action": "Turn it up tonight", "Comedy": "Guaranteed laughs", "Horror": "Lights off, volume up",
    "Science Fiction": "Mind-bending worlds", "Thriller": "Edge-of-your-seat picks",
    "Romance": "For a cosy evening", "Animation": "Great for everyone", "Documentary": "Learn something new",
    "Crime": "Whodunnits and heists", "Drama": "Stories that stay with you", "Fantasy": "Escape to another world",
    "Family": "Watch together", "Mystery": "Keep guessing", "Adventure": "Big journeys",
}


class Tmdb:
    def __init__(self, key: str):
        self.key = key
        headers = {"Accept": "application/json"}
        params = {}
        if len(key) > 40:  # v4 "API Read Access Token"
            headers["Authorization"] = f"Bearer {key}"
        elif key:
            params["api_key"] = key
        self._params = params
        self._client = httpx.AsyncClient(
            base_url="https://api.themoviedb.org/3", headers=headers, timeout=20
        )
        self._cache: dict[str, tuple[float, Any]] = {}
        self._sem = asyncio.Semaphore(8)

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    disk = None   # metastore.Store: TMDB answers kept on the bridge's disk (survive restarts; used when TMDB is away)

    async def get(self, path: str, ttl: float = 6 * 3600, **params) -> Any:
        key = path + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items())) + "&lang=" + settings.tmdb_language
        hit = self._cache.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        saved = self.disk.tmdb_get(key) if self.disk is not None else None
        if saved and saved[0] > time.time():
            self._cache[key] = saved
            return saved[1]
        try:
            async with self._sem:
                r = await self._client.get(
                    path, params={**self._params, "language": settings.tmdb_language, **params}
                )
            r.raise_for_status()
        except httpx.HTTPError:
            if saved:                                  # TMDB slow or away: the bridge's copy
                return saved[1]
            raise
        data = r.json()
        self._cache[key] = (time.time() + ttl, data)
        if self.disk is not None:
            self.disk.tmdb_put(key, time.time() + ttl, data)
        return data

    def forget(self, prefix: str) -> int:
        """Drop cached responses whose path starts with prefix (e.g. "/movie/603")."""
        keys = [k for k in self._cache if k.split("?")[0] == prefix or k.startswith(prefix + "/")
                or k.startswith(prefix + "?")]
        for k in keys:
            self._cache.pop(k, None)
        return len(keys)

    async def tvdb_id(self, tmdb_tv_id: int) -> int | None:
        data = await self.get(f"/tv/{tmdb_tv_id}/external_ids", ttl=30 * 86400)
        return data.get("tvdb_id")


def _today() -> str:
    return dt.date.today().isoformat()


def _seed(salt: str) -> random.Random:
    return random.Random(f"{dt.date.today().isoformat()}:{salt}")


def tmdb_card(i: dict, kind: str, library: "LibraryIndex") -> dict | None:
    if not i.get("poster_path"):
        return None
    date = i.get("release_date") or i.get("first_air_date") or ""
    gmap = MOVIE_GENRES if kind == "movie" else TV_GENRES
    tmdb_id = i["id"]
    in_lib = tmdb_id in (library.movies if kind == "movie" else library.series)
    return {
        "type": "series" if kind == "tv" else "movie",
        "id": tmdb_id if kind == "movie" else library.series.get(tmdb_id),  # series: tvdbId if known
        "tmdbId": tmdb_id,
        "title": i.get("title") or i.get("name"),
        "year": int(date[:4]) if date[:4].isdigit() else None,
        "overview": i.get("overview") or "",
        "poster": f"{IMG}w342{i['poster_path']}",
        "fanart": f"{IMG}w1280{i['backdrop_path']}" if i.get("backdrop_path") else None,
        "rating": round(i["vote_average"], 1) if i.get("vote_average") else None,
        "genres": [gmap[g] for g in i.get("genre_ids", []) if g in gmap][:3],
        "inLibrary": in_lib,
        "hasFile": tmdb_id in library.movie_files if kind == "movie" else False,
        "releaseDate": date or None,
        "upcoming": bool(date) and date > _today(),
    }


class LibraryIndex:
    def __init__(self):
        self.movies: set[int] = set()
        self.movie_files: set[int] = set()
        self.series: dict[int, int] = {}  # tmdbId -> tvdbId
        self.recent: list[tuple[str, int, str]] = []  # (kind, tmdbId, title), newest first


async def library_index(radarr: ArrClient, sonarr: ArrClient) -> LibraryIndex:
    idx = LibraryIndex()

    async def movies():
        if radarr.enabled:
            return await radarr.get("/movie")
        return []

    async def series():
        if sonarr.enabled:
            return await sonarr.get("/series")
        return []

    m, s = await asyncio.gather(movies(), series(), return_exceptions=True)
    recent = []
    for x in [] if isinstance(m, Exception) else m:
        if x.get("tmdbId"):
            idx.movies.add(x["tmdbId"])
            if x.get("hasFile"):
                idx.movie_files.add(x["tmdbId"])
                recent.append((x.get("added") or "", "movie", x["tmdbId"], x["title"]))
    for x in [] if isinstance(s, Exception) else s:
        if x.get("tmdbId"):
            idx.series[x["tmdbId"]] = x["tvdbId"]
            if (x.get("statistics") or {}).get("episodeFileCount"):
                recent.append((x.get("added") or "", "tv", x["tmdbId"], x["title"]))
    recent.sort(reverse=True)
    idx.recent = [(k, i, t) for _, k, i, t in recent]
    return idx


async def build_home(tmdb: Tmdb, radarr: ArrClient, sonarr: ArrClient) -> dict:
    library = await library_index(radarr, sonarr)
    region = settings.tmdb_region
    today = dt.date.today()
    weekday = today.strftime("%A")

    def cards(results: list[dict], kind: str, limit: int = 20) -> list[dict]:
        out = []
        for i in results:
            k = i.get("media_type", kind)
            if k not in ("movie", "tv"):
                continue
            c = tmdb_card(i, k, library)
            if c:
                out.append(c)
            if len(out) >= limit:
                break
        return out

    def mix(a: list[dict], b: list[dict]) -> list[dict]:
        out = []
        for x, y in zip(a, b):
            out += [x, y]
        return out + a[len(b):] + b[len(a):]

    Row = Callable[[], Awaitable[dict | None]]
    rows: list[Row] = []

    def row(key: str, title: str, subtitle: str, style: str = "poster"):
        """key: which Home row it is (setup page → Control → Home rows: order, shown or hidden)."""
        def deco(fn):
            async def run():
                items = await fn()
                return {"key": key, "title": title, "subtitle": subtitle, "style": style, "items": items} if items else None
            rows.append(run)
            return fn
        return deco

    hero_pool: list[dict] = []

    if tmdb.enabled:
        @row("top10", "Top 10 today", "What everyone is watching right now", "top10")
        async def _():
            data = await tmdb.get("/trending/all/day", ttl=3 * 3600)
            items = cards(data["results"], "movie", 10)
            hero_pool.extend(c for c in items if c["fanart"])
            return items

        @row("top10_series", "Top 10 series today", "The most watched shows right now", "top10")
        async def _():
            data = await tmdb.get("/trending/tv/day", ttl=3 * 3600)
            return cards(data["results"], "tv", 10)

        @row("cinemas", "In cinemas now", f"Playing in theatres ({region})")
        async def _():
            data = await tmdb.get("/movie/now_playing", region=region)
            return cards(data["results"], "movie")

        # Three streaming services per day, rotating.
        for pid, pname in _seed("providers").sample(PROVIDERS, 3):
            @row("providers", f"Popular on {pname}", f"Hits on {pname} this week, ready to grab here", "wide")
            async def _(pid=pid):
                common = dict(watch_region=region, with_watch_providers=pid, sort_by="popularity.desc")
                mv, tv = await asyncio.gather(
                    tmdb.get("/discover/movie", **common), tmdb.get("/discover/tv", **common)
                )
                return mix(cards(tv["results"], "tv", 10), cards(mv["results"], "movie", 10))

        # "Because you watched…" from your own library (two titles per day).
        picks = library.recent[:15]
        for kind, tmdb_id, title in _seed("because").sample(picks, min(2, len(picks))):
            @row("because", f"Because you watched {title}", "More like something you enjoyed")
            async def _(kind=kind, tmdb_id=tmdb_id):
                data = await tmdb.get(f"/{kind}/{tmdb_id}/recommendations")
                return [c for c in cards(data["results"], kind) if not c["hasFile"]]

        @row("trending_series", "Trending series this week", "The shows people can't stop talking about", "wide")
        async def _():
            data = await tmdb.get("/trending/tv/week", ttl=6 * 3600)
            items = cards(data["results"], "tv")
            hero_pool.extend(c for c in items[:5] if c["fanart"])
            return items

        for gid in _seed("genres").sample(sorted(MOVIE_GENRES), 3):
            name = MOVIE_GENRES[gid]
            page = _seed(f"genre{gid}").randint(1, 3)

            @row("movie_genres", f"{name} movies", GENRE_HINTS.get(name, f"Today's {name.lower()} picks"))
            async def _(gid=gid, page=page):
                data = await tmdb.get("/discover/movie", with_genres=gid, sort_by="popularity.desc",
                                      **{"vote_count.gte": 300}, page=page)
                return cards(data["results"], "movie")

        @row("popular_movies", "Popular movies", "What people are watching everywhere")
        async def _():
            data, data2 = await asyncio.gather(tmdb.get("/movie/popular"), tmdb.get("/movie/popular", page=2))
            return cards(data["results"] + data2["results"], "movie", 30)

        @row("popular_series", "Popular series", "The most watched shows right now", "wide")
        async def _():
            data, data2 = await asyncio.gather(tmdb.get("/tv/popular"), tmdb.get("/tv/popular", page=2))
            return cards(data["results"] + data2["results"], "tv", 30)

        for gid in _seed("tvgenres").sample(sorted(TV_GENRES), 2):
            gname = TV_GENRES[gid]

            @row("series_genres", f"{gname} series", GENRE_HINTS.get(gname, f"{gname} shows worth a binge"))
            async def _(gid=gid):
                data = await tmdb.get("/discover/tv", with_genres=gid, sort_by="popularity.desc",
                                      **{"vote_count.gte": 150})
                return cards(data["results"], "tv")

        decade = _seed("decade").choice([1970, 1980, 1990, 2000, 2010])

        @row("decade", f"Best of the {decade}s", f"Classics from the {str(decade)[2:]}s everyone should see")
        async def _(decade=decade):
            data = await tmdb.get("/discover/movie", sort_by="vote_count.desc",
                                  **{"primary_release_date.gte": f"{decade}-01-01",
                                     "primary_release_date.lte": f"{decade + 9}-12-31"})
            return cards(data["results"], "movie")

        @row("new_streaming", "New on streaming this week", f"Just out to stream or rent ({region})", "wide")
        async def _():
            since = (today - dt.timedelta(days=21)).isoformat()
            data = await tmdb.get("/discover/movie", region=region, with_release_type="4|5", sort_by="popularity.desc",
                                  **{"release_date.gte": since, "release_date.lte": today.isoformat()})
            return cards(data["results"], "movie")

        @row("new_series", "New series", "Started in the last few weeks")
        async def _():
            since = (today - dt.timedelta(days=30)).isoformat()
            data = await tmdb.get("/discover/tv", sort_by="popularity.desc", **{
                "first_air_date.gte": since, "first_air_date.lte": today.isoformat(), "vote_count.gte": 5})
            return cards(data["results"], "tv")

        @row("coming_soon", "Coming soon to cinemas", "Add them now, they download on release")
        async def _():
            data = await tmdb.get("/movie/upcoming", region=region)
            return cards(data["results"], "movie")

        soon, year_out = (today + dt.timedelta(days=1)).isoformat(), (today + dt.timedelta(days=365)).isoformat()

        @row("anticipated", "Most anticipated movies", "Coming in the next months, add them now", "wide")
        async def _():
            q = {"primary_release_date.gte": soon, "primary_release_date.lte": year_out}
            data, data2 = await asyncio.gather(
                tmdb.get("/discover/movie", sort_by="popularity.desc", **q),
                tmdb.get("/discover/movie", sort_by="popularity.desc", page=2, **q))
            items = cards(data["results"] + data2["results"], "movie", 30)
            hero_pool.extend(c for c in items[:3] if c["fanart"])
            return items

        @row("upcoming_series", "Upcoming series", "New shows on the way")
        async def _():
            q = {"first_air_date.gte": soon, "first_air_date.lte": year_out}
            data, data2 = await asyncio.gather(
                tmdb.get("/discover/tv", sort_by="popularity.desc", **q),
                tmdb.get("/discover/tv", sort_by="popularity.desc", page=2, **q))
            return cards(data["results"] + data2["results"], "tv", 30)

        @row("gems", "Hidden gems", f"Highly rated picks for your {weekday}")
        async def _():
            page = _seed("gems").randint(1, 15)
            data = await tmdb.get("/movie/top_rated", page=page)
            results = data["results"]
            _seed("gems-order").shuffle(results)
            return cards(results, "movie")

        @row("airing_today", "New episodes today", "Series airing today", "wide")
        async def _():
            data = await tmdb.get("/tv/airing_today", ttl=3 * 3600)
            return cards(sorted(data["results"], key=lambda r: -r.get("popularity", 0)), "tv")

        @row("classics", "Binge-worthy classics", "Top rated series of all time")
        async def _():
            page = _seed("tvtop").randint(1, 5)
            data = await tmdb.get("/tv/top_rated", page=page)
            return cards(data["results"], "tv")

    if radarr.enabled:
        @row("radarr", "Radarr recommends", "Based on the movies in your library")
        async def _():
            data = await radarr.get("/importlist/movie", includeRecommendations="true")
            data = [m for m in (data or []) if not m.get("isExcluded") and m.get("tmdbId") not in library.movies]
            _seed("radarr-recs").shuffle(data)
            out = []
            for m in data:
                if len(out) >= 20:
                    break
                if not pick_image(m.get("images"), "poster"):
                    continue
                out.append({
                    "type": "movie", "id": m["tmdbId"], "tmdbId": m["tmdbId"], "title": m.get("title"),
                    "year": m.get("year"), "overview": m.get("overview") or "",
                    "poster": pick_image(m.get("images"), "poster"),
                    "fanart": pick_image(m.get("images"), "fanart"),
                    "rating": ((m.get("ratings") or {}).get("tmdb") or {}).get("value"),
                    "genres": (m.get("genres") or [])[:3], "inLibrary": False, "hasFile": False,
                })
            return out

    results = await asyncio.gather(*(r() for r in rows), return_exceptions=True)
    out_rows = [r for r in results if isinstance(r, dict)]

    # Hero: five big banners, a different order every day.
    seen, hero = set(), []
    for c in hero_pool:
        if c["tmdbId"] not in seen:
            seen.add(c["tmdbId"])
            hero.append(c)
    hero = hero[:10]
    _seed("hero").shuffle(hero)
    return {"hero": hero[:5], "rows": out_rows, "date": today.isoformat()}


async def similar(tmdb: Tmdb, radarr: ArrClient, sonarr: ArrClient, kind: str, tmdb_id: int) -> list[dict]:
    """'More like this' for a detail page (kind: movie | tv)."""
    if not tmdb.enabled:
        return []
    library, data = await asyncio.gather(
        library_index(radarr, sonarr), tmdb.get(f"/{kind}/{tmdb_id}/recommendations")
    )
    out = []
    for i in data.get("results", []):
        c = tmdb_card(i, kind, library)
        if c:
            out.append(c)
    return out[:20]


# --------------------------------------------------------------------------- "What to watch" explorer

SORTS = {
    "popular": "Popular",
    "trending": "Trending this week",
    "new": "Newest",
    "top": "Top rated",
    "gems": "Hidden gems",
}
DECADES = [2020, 2010, 2000, 1990, 1980, 1970, 1960]


def explore_options() -> dict:
    """Everything the TV's What to watch filters can offer."""
    return {
        "sorts": [{"id": k, "name": v} for k, v in SORTS.items()],
        "genres": {
            "movie": [{"id": k, "name": v} for k, v in sorted(MOVIE_GENRES.items(), key=lambda x: x[1])],
            "tv": [{"id": k, "name": v} for k, v in sorted(TV_GENRES.items(), key=lambda x: x[1])],
        },
        "services": [{"id": pid, "name": name} for pid, name in PROVIDERS],
        "decades": DECADES,
        "ratings": [8, 7, 6],
        "region": settings.tmdb_region,
    }


async def explore(tmdb: Tmdb, radarr: ArrClient, sonarr: ArrClient, kind: str = "movie", sort: str = "popular",
                  genre: int | None = None, decade: int | None = None, rating: float | None = None,
                  service: int | None = None, page: int = 1) -> dict:
    """JustWatch-style browsing of everything (not just your server): filters on top of TMDB discover.
    service = "popular on" a streaming service in your region (TMDB's watch-provider data, from JustWatch)."""
    kind = "tv" if kind in ("tv", "series") else "movie"
    page = max(1, min(int(page or 1), 50))
    library = await library_index(radarr, sonarr)
    today = dt.date.today().isoformat()
    date = "primary_release_date" if kind == "movie" else "first_air_date"
    filtered = any(x is not None for x in (genre, decade, rating, service))

    if sort == "trending" and not filtered:
        data = await tmdb.get(f"/trending/{kind}/week", ttl=6 * 3600, page=page)
    else:
        p: dict = {"page": page, "include_adult": "false"}
        min_votes = 300 if kind == "movie" else 150
        if sort == "new":
            p.update({"sort_by": f"{date}.desc", f"{date}.lte": today, "vote_count.gte": 20 if kind == "movie" else 10})
        elif sort == "top":
            p.update({"sort_by": "vote_average.desc", "vote_count.gte": min_votes * 2})
        elif sort == "gems":
            p.update({"sort_by": "vote_average.desc", "vote_count.gte": 100, "vote_count.lte": min_votes * 3,
                      "vote_average.gte": 7})
        else:  # popular, trending with filters
            p.update({"sort_by": "popularity.desc"})
        if genre:
            p["with_genres"] = int(genre)
        if decade:
            p[f"{date}.gte"] = f"{int(decade)}-01-01"
            p[f"{date}.lte"] = min(f"{int(decade) + 9}-12-31", today)
        if rating:
            p["vote_average.gte"] = max(float(rating), float(p.get("vote_average.gte", 0)))
            p.setdefault("vote_count.gte", 50)
        if service:
            p.update({"with_watch_providers": int(service), "watch_region": settings.tmdb_region})
        data = await tmdb.get(f"/discover/{kind}", ttl=3 * 3600, **p)

    items = [c for c in (tmdb_card(i, kind, library) for i in data.get("results", [])) if c]
    return {"items": items, "page": page, "totalPages": min(int(data.get("total_pages") or 1), 50)}


async def by_imdb(tmdb: Tmdb, radarr: ArrClient, sonarr: ArrClient, imdb_id: str) -> dict:
    """A title by its IMDb id (tt…), e.g. pasted from an IMDb link: {"movies": [...], "series": [...]}."""
    library = await library_index(radarr, sonarr)
    d = await tmdb.get(f"/find/{imdb_id}", ttl=7 * 86400, external_source="imdb_id")
    movies = [c for c in (tmdb_card(i, "movie", library) for i in d.get("movie_results") or []) if c]
    series = [c for c in (tmdb_card(i, "tv", library) for i in d.get("tv_results") or []) if c]
    return {"movies": movies, "series": series}
