import httpx

from app import main

EPS = [
    {"id": 1, "seriesId": 3, "seasonNumber": 1, "episodeNumber": 1, "hasFile": True, "airDateUtc": "2008-09-23T01:00:00Z"},
    {"id": 2, "seriesId": 3, "seasonNumber": 1, "episodeNumber": 2, "hasFile": False, "airDateUtc": "2008-09-30T01:00:00Z"},
    {"id": 9, "seriesId": 3, "seasonNumber": 0, "episodeNumber": 1, "hasFile": False, "airDateUtc": "2008-01-01T01:00:00Z"},
    {"id": 3, "seriesId": 3, "seasonNumber": 2, "episodeNumber": 1, "hasFile": True, "airDateUtc": "2009-09-30T01:00:00Z"},
    {"id": 4, "seriesId": 3, "seasonNumber": 2, "episodeNumber": 2, "hasFile": False, "airDateUtc": "2999-01-01T01:00:00Z"},
]


class Sonarr:
    enabled = True

    def __init__(self, queue=()):
        self.commands, self.puts, self.queue = [], [], list(queue)

    async def get(self, path, **kw):
        if path.startswith("/episode/"):
            return next(e for e in EPS if e["id"] == int(path.rsplit("/", 1)[1]))
        if path == "/episode":
            return EPS
        if path == "/series/3":
            return {"title": "The Mentalist", "tvdbId": 82459, "images": []}
        raise KeyError(path)

    async def queue_details(self, **kw):
        return [q for q in self.queue if q["episodeId"] == kw.get("episodeIds")]

    async def put(self, path, body):
        self.puts.append((path, body))

    async def command(self, name, **kw):
        self.commands.append((name, kw))


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_next_crosses_seasons_and_skips_specials(monkeypatch):
    monkeypatch.setattr(main, "sonarr", Sonarr())
    monkeypatch.setattr(main.settings, "api_key", "")
    async with client() as c:
        n = (await c.get("/api/episode/2/next")).json()["next"]
        assert (n["seasonNumber"], n["episodeNumber"], n["hasFile"]) == (2, 1, True)
        assert n["seriesTitle"] == "The Mentalist" and n["tvdbId"] == 82459
        assert (await c.get("/api/episode/4/next")).json()["next"] is None


async def test_prefetch_searches_once_and_respects_state(monkeypatch):
    s = Sonarr()
    monkeypatch.setattr(main, "sonarr", s)
    monkeypatch.setattr(main.settings, "api_key", "")
    main._prefetched.clear()
    async with client() as c:
        r = (await c.post("/api/episode/1/prefetch-next")).json()
        assert r["action"] == "searching" and s.commands == [("EpisodeSearch", {"episodeIds": [2]})]
        assert s.puts == [("/episode/monitor", {"episodeIds": [2], "monitored": True})]
        # Asking again soon does not search again.
        assert (await c.post("/api/episode/1/prefetch-next")).json()["action"] == "searching"
        assert len(s.commands) == 1
        # Next already on disk / not aired yet: nothing to do.
        assert (await c.post("/api/episode/2/prefetch-next")).json()["action"] == "ready"
        assert (await c.post("/api/episode/3/prefetch-next")).json()["action"] == "not-aired"
        assert len(s.commands) == 1


async def test_prefetch_skips_when_downloading(monkeypatch):
    s = Sonarr(queue=[{"episodeId": 2}])
    monkeypatch.setattr(main, "sonarr", s)
    monkeypatch.setattr(main.settings, "api_key", "")
    main._prefetched.clear()
    async with client() as c:
        assert (await c.post("/api/episode/1/prefetch-next")).json()["action"] == "downloading"
        assert s.commands == []
