import os

from fastapi.testclient import TestClient

from app import main, streaming


class _Radarr:
    enabled = True

    def __init__(self, path, size):
        self.path, self.size = path, size

    async def get(self, path, **kw):
        if path == "/movie":
            return [{"id": 5, "tmdbId": 603, "title": "M", "hasFile": True,
                     "movieFile": {"path": self.path, "size": self.size}}]
        raise KeyError(path)

    async def queue_details(self, **kw):
        return []


def test_stale_size_uses_disk_and_log(tmp_path, monkeypatch):
    f = tmp_path / "movie.mkv"
    f.write_bytes(os.urandom(300_000))
    # Radarr says the file is much smaller than it is: the whole file must still be served.
    monkeypatch.setattr(main, "radarr", _Radarr(str(f), 1_000))
    monkeypatch.setattr(main.settings, "path_mappings", [])
    streaming.LOG.clear()
    c = TestClient(main.app)
    r = c.get("/stream/movie/603", headers={"Range": "bytes=0-"})
    assert r.status_code == 206
    assert len(r.content) == 300_000
    assert r.headers["content-range"] == "bytes 0-299999/300000"
    c.post("/api/diag/player", json={"device": "TV", "title": "M", "positionMs": 61000, "durationMs": 7_500_000,
                                     "reason": "the stream ended early"})
    log = c.get("/api/diag/playback").json()["entries"]
    assert log[0]["type"] == "player" and log[0]["positionMs"] == 61000
    s = log[1]
    assert s["type"] == "stream" and s["end"] == "complete" and s["sent"] == 300_000
    assert s["reportedSize"] == 1_000 and s["diskSize"] == 300_000
