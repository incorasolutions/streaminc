import httpx

from app import main


class Radarr:
    enabled = True

    def __init__(self, has_file=False, queue=()):
        self.commands, self.has_file, self.queue = [], has_file, list(queue)
        self.movie = None

    async def get(self, path, **kw):
        if path == "/movie":
            return [self.movie] if self.movie else []
        if path == "/movie/lookup/tmdb":
            return {"tmdbId": kw.get("tmdbId"), "title": "Dune", "year": 2021, "images": []}
        if path == "/rootfolder":
            return [{"path": "/mnt/media/movies"}]
        raise KeyError(path)

    async def queue_details(self, **kw):
        return self.queue

    async def command(self, name, **kw):
        self.commands.append((name, kw))


class Sonarr:
    enabled = True

    def __init__(self):
        self.commands, self.puts = [], []
        self.series = {"id": 4, "tvdbId": 82459, "title": "The Mentalist", "year": 2008, "images": [], "monitored": False,
                       "seasons": [{"seasonNumber": 0, "monitored": False}, {"seasonNumber": 1, "monitored": False},
                                   {"seasonNumber": 2, "monitored": False}]}

    async def get(self, path, **kw):
        if path == "/series":
            return [self.series]
        if path == "/episode":
            return [
                {"id": 11, "seasonNumber": 1, "hasFile": True, "airDateUtc": "2008-09-23T01:00:00Z"},
                {"id": 12, "seasonNumber": 1, "hasFile": False, "airDateUtc": "2008-09-30T01:00:00Z"},
                {"id": 21, "seasonNumber": 2, "hasFile": False, "airDateUtc": "2009-09-30T01:00:00Z"},
            ]
        raise KeyError(path)

    async def put(self, path, body):
        self.puts.append((path, body))

    async def command(self, name, **kw):
        self.commands.append((name, kw))

    async def queue_details(self, **kw):
        return [{"episodeId": 12}]


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


def setup(monkeypatch, tmp_path, radarr=None, sonarr=None):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "")
    if radarr:
        monkeypatch.setattr(main, "radarr", radarr)
    if sonarr:
        monkeypatch.setattr(main, "sonarr", sonarr)


async def test_movie_request_downloads_and_lists_status(monkeypatch, tmp_path):
    r = Radarr()
    setup(monkeypatch, tmp_path, radarr=r)

    async def ensure(tmdb_id, root=None):
        r.movie = {"id": 9, "tmdbId": tmdb_id, "title": "Dune", "year": 2021, "hasFile": False, "images": []}
        return r.movie
    monkeypatch.setattr(main, "_ensure_movie", ensure)
    async with client() as c:
        e = (await c.post("/api/requests", json={"type": "movie", "tmdbId": 438631, "by": "Ana"})).json()
        assert e["title"] == "Dune" and e["by"] == "Ana"
        assert r.commands == [("MoviesSearch", {"movieIds": [9]})]
        # Requesting again doesn't duplicate the entry.
        await c.post("/api/requests", json={"type": "movie", "tmdbId": 438631})
        lst = (await c.get("/api/requests")).json()["requests"]
        assert len(lst) == 1 and lst[0]["state"] == "wanted"
        r.queue = [{"size": 1000, "sizeleft": 250, "status": "downloading", "protocol": "torrent"}]
        assert (await c.get("/api/requests")).json()["requests"][0]["status"] == "Downloading 75%"
        r.movie["hasFile"] = True
        assert (await c.get("/api/requests")).json()["requests"][0]["state"] == "ready"


async def test_movie_already_on_disk_is_not_searched(monkeypatch, tmp_path):
    r = Radarr()
    setup(monkeypatch, tmp_path, radarr=r)

    async def ensure(tmdb_id, root=None):
        return {"id": 9, "tmdbId": tmdb_id, "title": "Dune", "hasFile": True, "images": []}
    monkeypatch.setattr(main, "_ensure_movie", ensure)
    async with client() as c:
        await c.post("/api/requests", json={"type": "movie", "tmdbId": 1})
        assert r.commands == []


async def test_series_request_monitors_chosen_seasons(monkeypatch, tmp_path):
    s = Sonarr()
    setup(monkeypatch, tmp_path, sonarr=s)

    async def add(tvdb_id, root=None):
        return {}
    monkeypatch.setattr(main, "series_add", add)
    async with client() as c:
        e = (await c.post("/api/requests", json={"type": "series", "tvdbId": 82459, "seasons": "first"})).json()
        assert e["seasons"] == [1]
        assert s.puts[-1] == ("/episode/monitor", {"episodeIds": [11, 12], "monitored": True})
        assert s.commands == [("SeasonSearch", {"seriesId": 4, "seasonNumber": 1})]
        st = (await c.get("/api/requests")).json()["requests"][0]
        assert st["status"] == "1 of 2 episodes ready · 1 downloading"

        s.commands.clear()
        e = (await c.post("/api/requests", json={"type": "series", "tvdbId": 82459, "seasons": "latest"})).json()
        assert e["seasons"] == [2] and s.commands == [("SeasonSearch", {"seriesId": 4, "seasonNumber": 2})]
        s.commands.clear()
        e = (await c.post("/api/requests", json={"type": "series", "tvdbId": 82459, "seasons": "all"})).json()
        assert e["seasons"] == [1, 2] and s.commands == [("SeriesSearch", {"seriesId": 4})]
        assert len((await c.get("/api/requests")).json()["requests"]) == 1


async def test_bad_request_and_page(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    async with client() as c:
        assert (await c.post("/api/requests", json={"type": "movie"})).status_code == 400
        page = await c.get("/request")
        assert page.status_code == 200 and "Request" in page.text and "{{VERSION}}" not in page.text


async def test_slow_status_does_not_block_list(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    main._save_requests([{"type": "movie", "tmdbId": 1, "title": "Slow", "at": int(main.time.time())}])

    async def slow(r):
        await main.asyncio.sleep(60)
    monkeypatch.setattr(main, "_request_status", slow)
    real_wait_for = main.asyncio.wait_for
    monkeypatch.setattr(main.asyncio, "wait_for", lambda coro, timeout: real_wait_for(coro, 0.2))
    async with client() as c:
        r = (await c.get("/api/requests")).json()["requests"][0]
        assert r["title"] == "Slow" and "unavailable" in r["status"]
