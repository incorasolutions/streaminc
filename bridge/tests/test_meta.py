import httpx

from app import discover as d
from app import meta
from app import subtitles as s


def tmdb_with(routes):
    t = d.Tmdb("k")

    def handler(req):
        p = req.url.path.removeprefix("/3")
        return httpx.Response(200, json=routes[p](req) if callable(routes[p]) else routes[p])

    t._client = httpx.AsyncClient(base_url="https://api.themoviedb.org/3", transport=httpx.MockTransport(handler))
    return t


async def test_movie_meta():
    t = tmdb_with({"/movie/603": {
        "imdb_id": "tt0133093", "tagline": "Free your mind", "runtime": 136, "vote_average": 8.22,
        "genres": [{"name": "Action"}], "production_companies": [{"name": "Warner"}],
        "credits": {"cast": [{"id": 6384, "name": "Keanu Reeves", "character": "Neo", "profile_path": "/k.jpg"}],
                    "crew": [{"id": 9339, "name": "Lana Wachowski", "job": "Director"},
                             {"id": 9339, "name": "Lana Wachowski", "job": "Writer"}]},
        "videos": {"results": [{"site": "YouTube", "key": "teaser1", "type": "Teaser", "official": True},
                               {"site": "YouTube", "key": "trail1", "type": "Trailer", "official": True},
                               {"site": "Vimeo", "key": "x", "type": "Trailer"}]},
        "release_dates": {"results": [{"iso_3166_1": "US", "release_dates": [{"certification": "R"}]}]},
        "images": {"logos": [{"file_path": "/de.png", "iso_639_1": "de", "vote_average": 9},
                             {"file_path": "/en.svg", "iso_639_1": "en", "vote_average": 8},
                             {"file_path": "/en.png", "iso_639_1": "en", "vote_average": 5}]},
    }})
    m = await meta.movie_meta(t, 603)
    assert m["logo"] == d.IMG + "w500/en.png"          # English (the setting here), a PNG before an SVG
    assert m["imdbId"] == "tt0133093" and m["certification"] == "R" and m["tmdbRating"] == 8.2
    assert m["cast"][0] == {"id": 6384, "name": "Keanu Reeves", "role": "Neo", "photo": d.IMG + "w185/k.jpg"}
    assert [c["role"] for c in m["crew"]] == ["Director"]  # one entry per person
    assert [v["key"] for v in m["trailers"]] == ["trail1", "teaser1"]


async def test_person_filmography_marks_library():
    t = tmdb_with({"/person/6384": {
        "name": "Keanu Reeves", "biography": "Actor.", "profile_path": "/k.jpg",
        "combined_credits": {"cast": [
            {"id": 603, "media_type": "movie", "title": "The Matrix", "poster_path": "/m.jpg", "vote_count": 25000,
             "character": "Neo"},
            {"id": 1, "media_type": "movie", "title": "No poster", "vote_count": 99999},
            {"id": 77, "media_type": "tv", "name": "Show", "poster_path": "/s.jpg", "vote_count": 10},
        ]},
    }})
    lib = d.LibraryIndex()
    lib.movies = {603}
    lib.movie_files = {603}
    p = await meta.person(t, 6384, lib)
    assert [k["title"] for k in p["knownFor"]] == ["The Matrix", "Show"]
    assert p["knownFor"][0]["hasFile"] and p["knownFor"][0]["role"] == "Neo"
    assert p["knownFor"][1]["type"] == "series" and p["knownFor"][1]["id"] is None


def test_shift_srt():
    srt = "1\n00:00:01,500 --> 00:00:03,000\nHi\n"
    assert "00:00:02,000 --> 00:00:03,500" in s.shift_srt(srt, 500)
    assert "00:00:00,000 --> 00:00:00,500" in s.shift_srt(srt, -2500)


async def test_reviews_and_company_and_people():
    t = tmdb_with({
        "/movie/5/reviews": lambda req: {"results": [
            {"id": "r1", "author": "Ana", "content": "Great film.", "created_at": "2025-01-02T00:00:00Z",
             "author_details": {"rating": 8, "avatar_path": "/a.jpg"}}]},
        "/discover/movie": {"results": [{"id": 9, "title": "Same Studio", "poster_path": "/p.jpg"}]},
        "/search/person": {"results": [{"id": 1, "name": "No Photo"}, {"id": 2, "name": "Keanu", "profile_path": "/k.jpg",
                                        "known_for_department": "Acting"}]},
    })
    r = await meta.reviews(t, "movie", 5)
    assert r[0]["author"] == "Ana" and r[0]["rating"] == 8 and r[0]["date"] == "2025-01-02"
    more = await meta.more_from_company(t, "movie", 174, d.LibraryIndex())
    assert [m["title"] for m in more] == ["Same Studio"]
    people = await meta.search_people(t, "keanu")
    assert people[0]["name"] == "Keanu"  # people with photos first


def test_forget_drops_only_that_title():
    t = d.Tmdb("k")
    t._cache = {"/movie/603?append_to_response=x": (9e9, 1), "/movie/603/reviews?language=en": (9e9, 2),
                "/movie/6031?a=b": (9e9, 3), "/tv/603?x": (9e9, 4)}
    assert t.forget("/movie/603") == 2
    assert set(t._cache) == {"/movie/6031?a=b", "/tv/603?x"}
