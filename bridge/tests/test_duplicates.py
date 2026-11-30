import httpx

from app import main


class Radarr:
    enabled = True

    def __init__(self, movie=None, queue=()):
        self.movie, self.queue, self.grabs, self.commands = movie, list(queue), [], []

    async def get(self, path, **kw):
        if path == "/movie":
            return [self.movie] if self.movie else []
        raise KeyError(path)

    async def queue_details(self, **kw):
        return self.queue

    async def grab(self, guid, idx):
        self.grabs.append(guid)

    async def command(self, name, **kw):
        self.commands.append(name)


class Sonarr:
    enabled = True

    def __init__(self, has_file=False, queue=(), season_files=0):
        self.has_file, self.queue, self.grabs, self.commands, self.puts = has_file, list(queue), [], [], []
        self.season_files, self.searched = season_files, []

    async def get(self, path, **kw):
        if path == "/episode/7":
            return {"id": 7, "seriesId": 3, "seasonNumber": 1, "episodeNumber": 2, "hasFile": self.has_file}
        if path == "/episode":   # the season's episodes (7 = this one, the others may be on the server)
            return [{"id": 7, "hasFile": self.has_file}] + [{"id": 100 + i, "hasFile": i < self.season_files} for i in range(5)]
        raise KeyError(path)

    async def releases(self, **kw):
        self.searched.append(kw)
        return []

    async def queue_details(self, **kw):
        return self.queue

    async def grab(self, guid, idx):
        self.grabs.append(guid)

    async def command(self, name, **kw):
        self.commands.append(name)

    async def put(self, path, body):
        self.puts.append(path)


DL = {"title": "Dune.2021.1080p", "size": 1000, "sizeleft": 600, "status": "downloading", "protocol": "torrent",
      "episodeId": 7}


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_movie_grab_refuses_duplicate_even_forced(monkeypatch):
    r = Radarr(movie={"id": 9, "tmdbId": 1, "hasFile": False}, queue=[DL])
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main.settings, "api_key", "")

    async def ensure(tmdb_id, root=None):
        return r.movie
    monkeypatch.setattr(main, "_ensure_movie", ensure)
    async with client() as c:
        res = await c.post("/api/movie/1/grab", json={"guid": "b", "indexerId": 1})
        assert res.status_code == 409 and "Already downloading (40%)" in res.json()["detail"]
        assert r.grabs == []
        # Older apps sent force=true after a confirmation: never a second copy any more.
        assert (await c.post("/api/movie/1/grab", params={"force": "true"}, json={"guid": "b", "indexerId": 1})).status_code == 409
        assert r.grabs == []
        # Nothing to choose either: the release list refuses.
        assert (await c.get("/api/movie/1/releases")).status_code == 409
        # "Play" / best match: no second search, just reports what's there.
        res = (await c.post("/api/movie/1/auto")).json()
        assert res["already"]["state"] == "downloading" and r.commands == []
        assert (await c.get("/api/movie/1/existing")).json()["existing"]["release"] == "Dune.2021.1080p"


async def test_movie_on_disk_no_release_choice(monkeypatch):
    r = Radarr(movie={"id": 9, "tmdbId": 1, "hasFile": True, "movieFile": {"relativePath": "Dune.mkv"}})
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        res = await c.post("/api/movie/1/grab", json={"guid": "b", "indexerId": 1})
        assert res.status_code == 409 and res.json()["detail"] == "Already on your server."
        assert (await c.get("/api/movie/1/releases")).status_code == 409


async def test_new_movie_and_episode_download_normally(monkeypatch):
    r = Radarr(movie=None)
    s = Sonarr()
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main, "sonarr", s)
    monkeypatch.setattr(main.settings, "api_key", "")

    async def ensure(tmdb_id, root=None):
        return {"id": 9, "tmdbId": tmdb_id}
    monkeypatch.setattr(main, "_ensure_movie", ensure)
    async with client() as c:
        assert (await c.post("/api/movie/1/grab", json={"guid": "a", "indexerId": 1})).status_code == 200
        assert (await c.post("/api/episode/7/grab", json={"guid": "e", "indexerId": 1})).status_code == 200
        assert r.grabs == ["a"] and s.grabs == ["e"]


async def test_episode_duplicate(monkeypatch):
    s = Sonarr(queue=[DL])
    monkeypatch.setattr(main, "sonarr", s)
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        assert (await c.post("/api/episode/7/grab", json={"guid": "e", "indexerId": 1})).status_code == 409
        assert (await c.post("/api/episode/7/auto")).json()["already"]["state"] == "downloading"
        assert s.grabs == [] and s.commands == []
        # Other routes with the same shape still work (no 422 from route order).
        assert (await c.get("/api/movie/abc/existing")).status_code in (404, 422)


async def test_episode_on_server_and_season_packs(monkeypatch):
    s = Sonarr(has_file=True)
    monkeypatch.setattr(main, "sonarr", s)
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        assert (await c.get("/api/episode/7/releases")).status_code == 409
        assert (await c.post("/api/episode/7/grab", params={"force": "true"}, json={"guid": "e", "indexerId": 1})).status_code == 409
    # This episode is missing, but 2 others of the season are on the server: no whole-season pack (would re-download them).
    s = Sonarr(has_file=False, season_files=2)
    monkeypatch.setattr(main, "sonarr", s)
    async with client() as c:
        assert (await c.get("/api/episode/7/releases")).status_code == 200
        res = await c.get("/api/episode/7/releases", params={"scope": "season"})
        assert res.status_code == 409 and "2 on the server" in res.json()["detail"]
        assert (await c.post("/api/episode/7/grab", params={"scope": "season"}, json={"guid": "p", "indexerId": 1})).status_code == 409
        assert (await c.post("/api/episode/7/grab", json={"guid": "e", "indexerId": 1})).status_code == 200
        assert s.grabs == ["e"]
    # A season with nothing yet: packs are fine.
    s = Sonarr(has_file=False, season_files=0)
    monkeypatch.setattr(main, "sonarr", s)
    async with client() as c:
        assert (await c.get("/api/episode/7/releases", params={"scope": "season"})).status_code == 200
