import httpx

from app import main


class Sonarr:
    enabled = True
    base_url = "http://sonarr-test"

    def __init__(self):
        self.puts, self.commands, self.release_calls = [], [], []

    async def get(self, path, **kw):
        if path == "/episode/7":
            return {"id": 7, "seriesId": 3, "seasonNumber": 2, "episodeNumber": 5}
        if path == "/episode":
            return [{"id": 6}, {"id": 7}, {"id": 8}]
        raise KeyError(path)

    async def releases(self, **kw):
        self.release_calls.append(kw)
        return [
            {"guid": "ep", "indexerId": 1, "title": "Show.S02E05.1080p", "seeders": 90, "approved": True,
             "protocol": "torrent", "fullSeason": False},
            {"guid": "pack", "indexerId": 1, "title": "Show.S02.1080p", "seeders": 10, "approved": True,
             "protocol": "torrent", "fullSeason": True},
        ]

    async def queue_details(self, **kw):
        return []

    async def put(self, path, body):
        self.puts.append((path, body))

    async def grab(self, guid, idx):
        pass

    async def command(self, name, **kw):
        self.commands.append((name, kw))


async def test_whole_season_scope(monkeypatch):
    s = Sonarr()
    monkeypatch.setattr(main, "sonarr", s)
    monkeypatch.setattr(main.settings, "api_key", "")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        r = (await c.get("/api/episode/7/releases", params={"scope": "season"})).json()["releases"]
        assert s.release_calls[-1] == {"seriesId": 3, "seasonNumber": 2}
        assert r[0]["guid"] == "pack" and r[0]["fullSeason"]  # season packs first
        await c.post("/api/episode/7/grab", params={"scope": "season"}, json={"guid": "pack", "indexerId": 1})
        assert s.puts[-1] == ("/episode/monitor", {"episodeIds": [6, 7, 8], "monitored": True})
        await c.post("/api/episode/7/auto", params={"scope": "season"})
        assert s.commands[-1] == ("SeasonSearch", {"seriesId": 3, "seasonNumber": 2})
