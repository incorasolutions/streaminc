import httpx

from app import main


class Radarr:
    enabled = True
    name = "Radarr"

    def __init__(self):
        self.movie = {"id": 1, "tmdbId": 9, "hasFile": True, "path": "/movies/Cinderella (2026)",
                      "movieFile": {"path": "/movies/Cinderella (2026)/Cinderella.mkv"}}
        self.commands, self.puts = [], []

    async def get(self, path, **kw):
        if path == "/movie":
            return [self.movie]
        if path == "/command":
            return self.commands
        if path == "/rootfolder":
            return [{"path": "/movies"}, {"path": "/kids_movies"}]
        raise KeyError(path)

    async def put(self, path, body):
        self.puts.append((path, body))
        self.movie["path"] = "/kids_movies/Cinderella (2026)"  # Radarr updates the folder first, files follow


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_move_reports_progress_then_done(monkeypatch):
    r = Radarr()
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main.settings, "api_key", "")
    main.libs.clear_cache()
    async with client() as c:
        assert (await c.post("/api/movie/9/move", json={"root": "/kids_movies"})).status_code == 200
        st = (await c.get("/api/movie/9/location", params={"root": "/kids_movies"})).json()
        assert st == {"done": False, "failed": None}  # still copying / renaming
        r.movie["movieFile"]["path"] = "/kids_movies/Cinderella (2026)/Cinderella.mkv"
        assert (await c.get("/api/movie/9/location", params={"root": "/kids_movies"})).json()["done"] is True


async def test_move_failure_is_reported(monkeypatch):
    r = Radarr()
    r.movie["path"] = "/kids_movies/Cinderella (2026)"
    r.commands = [{"name": "MoveMovie", "status": "failed", "message": "Access to the path is denied",
                   "queued": "2026-11-22T10:00:00Z"}]
    monkeypatch.setattr(main, "radarr", r)
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        st = (await c.get("/api/movie/9/location", params={"root": "/kids_movies"})).json()
    assert st["done"] is False and "denied" in st["failed"]
