import httpx

from app import libraries as libs
from app import main


ROOTS = [{"path": "/movies", "freeSpace": 1}, {"path": "/kids-movies/", "freeSpace": 1}]


def test_labels_and_kids_detection():
    assert libs.label("/data/kids-movies/") == "Kids movies"
    assert libs.label("/movies") == "Movies"
    assert libs.is_kids_folder("/media/Desene animate") and libs.is_kids_folder("/tv/kids series")
    assert not libs.is_kids_folder("/movies")
    assert libs.is_kids_folder("/mnt/media/kmovies") and libs.label("/mnt/media/kmovies") == "Kids movies"
    assert libs.is_kids_folder("/mnt/media/k_series") and libs.label("/mnt/media/k_series") == "Kids series"
    assert not libs.is_kids_folder("/mnt/media/kings") and not libs.is_kids_folder("/mnt/media/movies")


def test_suggest():
    roots = [{"path": "/movies", "kids": False}, {"path": "/kids-movies", "kids": True}]
    assert libs.suggest({"genres": ["Animation", "Comedy"]}, roots) == "/kids-movies"
    assert libs.suggest({"genres": ["Drama"], "certification": "PG"}, roots) == "/kids-movies"
    assert libs.suggest({"genres": ["Action"], "certification": "R"}, roots) == "/movies"
    assert libs.suggest({"genres": ["Animation"]}, [roots[0]]) == "/movies"  # no kids folder
    assert libs.item_root({"path": "/kids-movies/Up (2009)"}, roots) == "/kids-movies"
    assert libs.item_root({"rootFolderPath": "/movies/"}, roots) == "/movies"


class Radarr:
    enabled = True
    base_url = "http://radarr-test"

    def __init__(self):
        self.posts, self.puts = [], []

    async def get(self, path, **kw):
        if path == "/rootfolder":
            return ROOTS
        if path == "/movie":
            if kw.get("tmdbId") == 5:
                return [{"id": 50, "tmdbId": 5, "title": "Old", "path": "/movies/Old (2001)"}]
            if kw.get("tmdbId"):
                return []
            return [{"id": 50, "tmdbId": 5, "title": "Old", "path": "/movies/Old (2001)", "added": "2"},
                    {"id": 51, "tmdbId": 6, "title": "Cars", "rootFolderPath": "/kids-movies", "added": "1"}]
        if path == "/movie/lookup/tmdb":
            return {"tmdbId": kw["tmdbId"], "title": "Toy Story", "genres": ["Animation", "Family"]}
        raise KeyError(path)

    async def post(self, path, body):
        self.posts.append((path, body))
        return {**body, "id": 99}

    async def put(self, path, body):
        self.puts.append((path, body))

    async def default_root_and_profile(self, a, b):
        return "/movies", 1

    async def releases(self, **kw):
        return []

    async def command(self, name, **kw):
        pass


async def test_flow(monkeypatch):
    libs.clear_cache()
    r = Radarr()
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "radarr_root", "")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        d = (await c.get("/api/movie/7")).json()
        assert d["rootFolder"] == "/kids-movies" and [x["label"] for x in d["roots"]] == ["Movies", "Kids movies"]
        # default add -> kids folder (animation)
        await c.post("/api/movie/7/auto")
        assert r.posts[-1][1]["rootFolderPath"] == "/kids-movies"
        # explicit choice wins
        await c.post("/api/movie/8/auto", params={"root": "/movies"})
        assert r.posts[-1][1]["rootFolderPath"] == "/movies"
        assert (await c.post("/api/movie/9/auto", params={"root": "/etc"})).status_code == 400
        # move existing movie
        assert (await c.post("/api/movie/5/move", json={"root": "/kids-movies"})).status_code == 200
        assert r.puts[-1] == ("/movie/editor", {"movieIds": [50], "rootFolderPath": "/kids-movies", "moveFiles": True})
        lib = (await c.get("/api/library")).json()
        assert [m["library"] for m in lib["movies"]] == ["Movies", "Kids movies"]


async def test_series_with_new_season_moves_up_in_recently_added(monkeypatch):
    import httpx
    from app import main

    class Radarr:
        enabled = True
        name = "Radarr"

        async def get(self, path, **kw):
            if path == "/movie":
                return [{"id": 1, "tmdbId": 10, "title": "Old Movie", "hasFile": True, "added": "2026-01-01T00:00:00Z",
                         "movieFile": {"dateAdded": "2026-01-02T00:00:00Z"}}]
            if path == "/rootfolder":
                return [{"path": "/movies"}]
            raise KeyError(path)

    class Sonarr:
        enabled = True
        name = "Sonarr"

        async def get(self, path, **kw):
            if path == "/series":
                return [{"id": 5, "tvdbId": 50, "title": "Long Show", "added": "2024-05-01T00:00:00Z",
                         "statistics": {"episodeFileCount": 30}}]
            if path == "/rootfolder":
                return [{"path": "/tv"}]
            if path == "/history":
                now = main.time.time()
                from datetime import datetime, timezone
                iso = datetime.fromtimestamp(now - 3600, timezone.utc).isoformat()
                return {"records": [{"eventType": "downloadFolderImported", "seriesId": 5, "date": iso,
                                     "episode": {"seasonNumber": 3}}]}
            raise KeyError(path)

    monkeypatch.setattr(main, "radarr", Radarr())
    monkeypatch.setattr(main, "sonarr", Sonarr())
    monkeypatch.setattr(main.settings, "api_key", "")
    main._imports_cache.update(at=0.0, data={})
    main.libs.clear_cache()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        lib = (await c.get("/api/library")).json()
    show, movie = lib["series"][0], lib["movies"][0]
    assert show["badge"] == "New · Season 3"
    assert show["addedAt"] > movie["addedAt"]
