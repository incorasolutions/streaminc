import httpx
import pytest

from app import main
from app.config import _parse_mappings, settings
from tests.test_streaming import FakeQbit


class FakeArr:
    enabled = True

    def __init__(self, routes):
        self.routes = routes
        self.posts = []

    async def get(self, path, **params):
        v = self.routes[path]
        return v(**params) if callable(v) else v

    async def post(self, path, body):
        self.posts.append((path, body))
        return {**body, "id": 77}

    async def put(self, path, body):
        self.posts.append((path, body))

    async def queue_details(self, **params):
        return self.routes.get("/queue/details", [])

    async def releases(self, **params):
        return self.routes["/release"]

    async def grab(self, guid, indexer_id):
        self.posts.append(("/release", {"guid": guid, "indexerId": indexer_id}))

    async def command(self, name, **body):
        self.posts.append(("/command", {"name": name, **body}))

    async def default_root_and_profile(self, a, b):
        return "/movies", 1


@pytest.fixture
def client(tmp_path, monkeypatch):
    lib = tmp_path / "movies"
    lib.mkdir()
    (lib / "Done.mkv").write_bytes(b"x" * 2048)
    dl = tmp_path / "dl" / "Show.S01"
    dl.mkdir(parents=True)
    (dl / "Show.S01E02.1080p.mkv.!qB").write_bytes(b"y" * 5000)
    monkeypatch.setattr(settings, "path_mappings",
                        _parse_mappings(f"/movies={lib};/downloads={tmp_path}/dl"))
    monkeypatch.setattr(settings, "api_key", "k")

    movies = {
        1: {"id": 10, "tmdbId": 1, "title": "Done", "hasFile": True,
            "movieFile": {"path": "/movies/Done.mkv", "size": 2048}, "images": []},
        2: {"id": 20, "tmdbId": 2, "title": "Busy", "hasFile": False, "images": []},
    }
    radarr = FakeArr({
        "/movie": lambda tmdbId=None: [movies[tmdbId]] if tmdbId in movies else [],
        "/movie/lookup/tmdb": lambda tmdbId: {"tmdbId": tmdbId, "title": "New", "images": []},
        "/queue/details": [{"protocol": "torrent", "downloadId": "ABC", "size": 100, "sizeleft": 50,
                            "title": "Busy.2024.1080p"}],
        "/release": [
            {"guid": "g1", "indexerId": 1, "title": "low seeds", "seeders": 2, "approved": True,
             "protocol": "torrent", "quality": {"quality": {"name": "1080p"}}},
            {"guid": "g2", "indexerId": 1, "title": "rejected", "seeders": 900, "approved": False,
             "protocol": "torrent"},
            {"guid": "g3", "indexerId": 2, "title": "many seeds", "seeders": 50, "approved": True,
             "protocol": "torrent"},
        ],
    })
    q = FakeQbit(tmp_path)
    q.states = [2] * len(q.states)
    q.files_ = [{"index": 0, "name": "Show.S01/Show.S01E02.1080p.mkv", "size": 5000, "priority": 1}]
    monkeypatch.setattr(main, "radarr", radarr)
    monkeypatch.setattr(main, "qbit", q)
    transport = httpx.ASGITransport(app=main.app)
    return httpx.AsyncClient(transport=transport, base_url="http://t", headers={"X-Api-Key": "k"}), radarr


async def test_auth_required(client):
    c, _ = client
    r = await c.get("/api/movie/1/status", headers={"X-Api-Key": "bad"})
    assert r.status_code == 401
    r = await c.get("/stream/movie/1?api_key=k")
    assert r.status_code == 200


async def test_library_movie_ready_and_streams(client):
    c, _ = client
    s = (await c.get("/api/movie/1/status")).json()
    assert s["state"] == "ready" and s["streamPath"] == "/stream/movie/1"
    r = await c.get("/stream/movie/1", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206 and r.content == b"x" * 10


async def test_downloading_movie_streams_from_torrent(client):
    c, _ = client
    s = (await c.get("/api/movie/2/status")).json()
    assert s["state"] == "downloading" and s["playable"] and s["buffered"] == 1.0
    r = await c.get("/stream/movie/2", headers={"Range": "bytes=10-19"})
    assert r.status_code == 206 and r.content == b"y" * 10
    assert r.headers["content-type"] == "video/x-matroska"


async def test_releases_sorted_and_grab_adds_movie(client):
    c, radarr = client
    assert (await c.get("/api/movie/2/releases")).status_code == 409   # downloading: nothing to choose
    rel = (await c.get("/api/movie/5/releases")).json()["releases"]
    assert [r["guid"] for r in rel] == ["g3", "g1", "g2"]
    r = await c.post("/api/movie/5/grab", json={"guid": "g3", "indexerId": 2})
    assert r.status_code == 200
    add = next(b for p, b in radarr.posts if p == "/movie")
    assert add["addOptions"] == {"searchForMovie": False} and add["rootFolderPath"] == "/movies"
    assert ("/release", {"guid": "g3", "indexerId": 2}) in radarr.posts


async def test_no_delete_routes():
    for route in main.app.routes:
        assert "DELETE" not in getattr(route, "methods", set())
