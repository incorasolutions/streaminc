"""Rich metadata from TMDB: cast & crew with photos, trailers (YouTube), IMDb ids, actor pages.

TMDB is the database Trakt, Plex and Seerr use for images and credits. IMDb ids/ratings are included
so the app can show them; IMDb itself has no public API.
"""
from __future__ import annotations

from .discover import IMG, LibraryIndex, Tmdb, tmdb_card
from .config import settings


def _lang2() -> str:
    return (settings.tmdb_language or "en-US").split("-")[0]


def _photo(path: str | None, size: str = "w185") -> str | None:
    return f"{IMG}{size}{path}" if path else None


def _trailers(videos: dict) -> list[dict]:
    lang = _lang2()
    vids = [v for v in (videos or {}).get("results", []) if v.get("site") == "YouTube" and v.get("key")]
    order = {"Trailer": 0, "Teaser": 1, "Clip": 2, "Featurette": 3, "Behind the Scenes": 4}
    vids.sort(key=lambda v: (order.get(v.get("type"), 9), not v.get("official"),
                             v.get("iso_639_1") not in (lang, "en"), v.get("published_at") or ""))
    return [{
        "key": v["key"], "name": v.get("name") or v.get("type"), "type": v.get("type"),
        "thumb": f"https://img.youtube.com/vi/{v['key']}/hqdefault.jpg",
    } for v in vids[:10]]


def _logo(images: dict) -> str | None:
    """The title's logo art (TMDB "logos": a transparent PNG of the film's own lettering) in the language, else English
    or without words. The TV box shows it instead of the plain title."""
    lang = _lang2()
    logos = [x for x in (images or {}).get("logos", []) if x.get("file_path") and x.get("iso_639_1") in (lang, "en", None)]
    logos.sort(key=lambda x: ({lang: 0, "en": 1}.get(x.get("iso_639_1"), 2), not x["file_path"].endswith(".png"),
                              -(x.get("vote_average") or 0)))
    return _photo(logos[0]["file_path"], "w500") if logos else None


def _cast(credits: dict, aggregate: bool = False) -> list[dict]:
    out = []
    for c in (credits or {}).get("cast", [])[:24]:
        role = c.get("character")
        if aggregate:
            roles = c.get("roles") or []
            role = roles[0].get("character") if roles else None
        out.append({"id": c["id"], "name": c.get("name"), "role": role or "", "photo": _photo(c.get("profile_path"))})
    return out


def _crew(credits: dict, jobs: tuple[str, ...]) -> list[dict]:
    seen, out = set(), []
    for c in (credits or {}).get("crew", []):
        job = c.get("job") or (c.get("jobs") or [{}])[0].get("job")
        if job in jobs and c["id"] not in seen:
            seen.add(c["id"])
            out.append({"id": c["id"], "name": c.get("name"), "role": job, "photo": _photo(c.get("profile_path"))})
    return out[:6]


async def movie_meta(tmdb: Tmdb, tmdb_id: int) -> dict:
    d = await tmdb.get(
        f"/movie/{tmdb_id}", append_to_response="credits,videos,release_dates,external_ids,images",
        include_video_language=f"{_lang2()},en,null", include_image_language=f"{_lang2()},en,null",
    )
    cert = ""
    for region in (settings.tmdb_region, "US"):
        for r in (d.get("release_dates") or {}).get("results", []):
            if r.get("iso_3166_1") == region:
                cert = next((x.get("certification") for x in r.get("release_dates", []) if x.get("certification")), "")
        if cert:
            break
    credits = d.get("credits") or {}
    return {
        "tmdbId": tmdb_id,
        "imdbId": (d.get("external_ids") or {}).get("imdb_id") or d.get("imdb_id"),
        "tagline": d.get("tagline") or "",
        "overview": d.get("overview") or "",
        "releaseDate": d.get("release_date"),
        "runtime": d.get("runtime"),
        "certification": cert,
        "genres": [g["name"] for g in d.get("genres", [])],
        "tmdbRating": round(d["vote_average"], 1) if d.get("vote_average") else None,
        "voteCount": d.get("vote_count"),
        "studios": [c["name"] for c in d.get("production_companies", [])][:3],
        "companies": [{"id": c["id"], "name": c.get("name")} for c in d.get("production_companies", []) if c.get("id")][:3],
        "collection": (d.get("belongs_to_collection") or {}).get("name"),
        "collectionId": (d.get("belongs_to_collection") or {}).get("id"),
        "cast": _cast(credits),
        "crew": _crew(credits, ("Director", "Screenplay", "Writer", "Original Music Composer", "Producer")),
        "trailers": _trailers(d.get("videos")),
        "logo": _logo(d.get("images")),
    }


async def tv_tmdb_id(tmdb: Tmdb, tvdb_id: int) -> int | None:
    d = await tmdb.get(f"/find/{tvdb_id}", ttl=30 * 86400, external_source="tvdb_id")
    res = d.get("tv_results") or []
    return res[0]["id"] if res else None


async def tv_meta(tmdb: Tmdb, tmdb_id: int) -> dict:
    d = await tmdb.get(
        f"/tv/{tmdb_id}", append_to_response="aggregate_credits,videos,content_ratings,external_ids,images",
        include_video_language=f"{_lang2()},en,null", include_image_language=f"{_lang2()},en,null",
    )
    cert = ""
    for region in (settings.tmdb_region, "US"):
        cert = next((r.get("rating") for r in (d.get("content_ratings") or {}).get("results", [])
                     if r.get("iso_3166_1") == region and r.get("rating")), "")
        if cert:
            break
    credits = d.get("aggregate_credits") or {}
    nxt = d.get("next_episode_to_air") or {}
    return {
        "tmdbId": tmdb_id,
        "imdbId": (d.get("external_ids") or {}).get("imdb_id"),
        "tagline": d.get("tagline") or "",
        "overview": d.get("overview") or "",
        "releaseDate": d.get("first_air_date"),
        "runtime": (d.get("episode_run_time") or [None])[0],
        "certification": cert,
        "genres": [g["name"] for g in d.get("genres", [])],
        "tmdbRating": round(d["vote_average"], 1) if d.get("vote_average") else None,
        "voteCount": d.get("vote_count"),
        "studios": [n["name"] for n in d.get("networks", [])][:3],
        "companies": [{"id": n["id"], "name": n.get("name"), "network": True} for n in d.get("networks", []) if n.get("id")][:3],
        "status": d.get("status"),
        "seasons": d.get("number_of_seasons"),
        "nextEpisode": (f"S{nxt.get('season_number', 0):02d}E{nxt.get('episode_number', 0):02d} · {nxt.get('air_date')}"
                        if nxt else None),
        "cast": _cast(credits, aggregate=True),
        "crew": [{"id": c["id"], "name": c.get("name"), "role": "Creator", "photo": _photo(c.get("profile_path"))}
                 for c in d.get("created_by", [])][:4],
        "trailers": _trailers(d.get("videos")),
        "logo": _logo(d.get("images")),
    }


async def person(tmdb: Tmdb, person_id: int, library: LibraryIndex) -> dict:
    d = await tmdb.get(f"/person/{person_id}", append_to_response="combined_credits,external_ids")
    if not d.get("biography") and _lang2() != "en":
        # Many bios only exist in English.
        en = await tmdb.get(f"/person/{person_id}", language="en-US")
        d["biography"] = en.get("biography") or ""
    credits = d.get("combined_credits") or {}
    works = credits.get("cast", []) + credits.get("crew", [])
    works.sort(key=lambda w: -(w.get("vote_count") or 0))
    seen, known = set(), []
    for w in works:
        kind = w.get("media_type")
        if kind not in ("movie", "tv") or (kind, w["id"]) in seen:
            continue
        seen.add((kind, w["id"]))
        c = tmdb_card(w, kind, library)
        if c:
            c["role"] = w.get("character") or w.get("job") or ""
            known.append(c)
        if len(known) >= 40:
            break
    return {
        "id": person_id,
        "name": d.get("name"),
        "biography": d.get("biography") or "",
        "birthday": d.get("birthday"),
        "deathday": d.get("deathday"),
        "placeOfBirth": d.get("place_of_birth"),
        "department": d.get("known_for_department"),
        "photo": _photo(d.get("profile_path"), "h632"),
        "imdbId": (d.get("external_ids") or {}).get("imdb_id"),
        "knownFor": known,
    }


async def more_from_company(tmdb: Tmdb, kind: str, company_id: int, library: LibraryIndex,
                            network: bool = False) -> list[dict]:
    """Popular titles from the same studio (movies) or TV network (series)."""
    if kind == "movie":
        d = await tmdb.get("/discover/movie", with_companies=company_id, sort_by="popularity.desc")
        k = "movie"
    else:
        key = "with_networks" if network else "with_companies"
        d = await tmdb.get("/discover/tv", **{key: company_id}, sort_by="popularity.desc")
        k = "tv"
    out = []
    for i in d.get("results", []):
        c = tmdb_card(i, k, library)
        if c:
            out.append(c)
    return out[:20]


async def reviews(tmdb: Tmdb, kind: str, tmdb_id: int) -> list[dict]:
    """Reader reviews from TMDB (your language first, then English)."""
    langs = [settings.tmdb_language]
    if not settings.tmdb_language.startswith("en"):
        langs.append("en-US")
    seen, out = set(), []
    for lang in langs:
        d = await tmdb.get(f"/{kind}/{tmdb_id}/reviews", language=lang)
        for r in d.get("results", []):
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            details = r.get("author_details") or {}
            out.append({
                "id": r["id"],
                "author": r.get("author") or details.get("username") or "Anonymous",
                "rating": details.get("rating"),
                "content": (r.get("content") or "").strip(),
                "date": (r.get("created_at") or "")[:10],
                "avatar": _photo(details.get("avatar_path"), "w185")
                if (details.get("avatar_path") or "").startswith("/") and "http" not in details.get("avatar_path", "") else None,
            })
    return out[:12]


async def search_people(tmdb: Tmdb, query: str) -> list[dict]:
    d = await tmdb.get("/search/person", query=query, ttl=3600)
    out = []
    for p in d.get("results", [])[:20]:
        out.append({
            "id": p["id"], "name": p.get("name"), "role": p.get("known_for_department") or "",
            "photo": _photo(p.get("profile_path")),
        })
    return [p for p in out if p["photo"]] + [p for p in out if not p["photo"]]
