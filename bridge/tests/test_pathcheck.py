from app import main
from app.config import _parse_mappings, settings


def test_diagnose_wrong_mapping_and_empty_mount(tmp_path, monkeypatch):
    movies = tmp_path / "movies"   # mounted but empty (wrong host folder)
    movies.mkdir()
    tv = tmp_path / "tv"           # mounted, has a different show
    (tv / "Other Show").mkdir(parents=True)
    # Same situation as a real user: mappings written with host paths on the left
    monkeypatch.setattr(settings, "path_mappings",
                        _parse_mappings(f"/mnt/movies=/x;/movies={movies};/tv={tv}"))
    r = main.diagnose_paths([("Radarr library", "/movies/A (2009)/a.mkv"),
                             ("Sonarr library", "/tv/Agatha/S01E01.mkv"),
                             ("qBittorrent download", "/nowhere_xyz/T")])
    whys = [c["why"] for c in r["checks"]]
    assert "EMPTY" in whys[0] and "other content" in whys[1] and "not mounted" in whys[2]
    text = " ".join(r["hints"])
    assert "never used: /mnt/movies = /x" in text
    assert "LEFT side of its volume line" in text


def test_diagnose_all_good(tmp_path, monkeypatch):
    f = tmp_path / "m" / "a.mkv"
    f.parent.mkdir()
    f.write_text("x")
    monkeypatch.setattr(settings, "path_mappings", _parse_mappings(f"/movies={tmp_path}/m"))
    r = main.diagnose_paths([("Radarr library", "/movies/a.mkv")])
    assert r["checks"][0]["exists"] and r["hints"] == []


class _QbitForCheck:
    enabled = True

    def __init__(self, completed, recent):
        self.completed, self.recent, self.calls = completed, recent, []

    async def _json(self, path, **kw):
        self.calls.append((path, kw))
        if path == "/torrents/info":
            return self.completed if kw.get("filter") == "completed" else self.recent
        if path == "/app/preferences":
            return {}
        if path == "/torrents/categories":
            return {}
        raise KeyError(path)


class _Off:
    enabled = False


async def test_pathcheck_ignores_downloads_without_files_yet(monkeypatch, tmp_path):
    import httpx
    from app import main
    done = tmp_path / "Done.Movie" / "Done.Movie.mkv"
    done.parent.mkdir()
    done.write_bytes(b"x")
    q = _QbitForCheck(
        completed=[{"content_path": str(done), "progress": 1}],
        recent=[{"content_path": str(tmp_path / "Steps.2026" / "Steps.2026.mkv"), "progress": 0, "downloaded": 0}],
    )
    monkeypatch.setattr(main, "qbit", q)
    monkeypatch.setattr(main, "radarr", _Off())
    monkeypatch.setattr(main, "sonarr", _Off())
    monkeypatch.setattr(main.settings, "api_key", "")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        r = (await c.get("/api/config/pathcheck")).json()
    downloads = [x for x in r["checks"] if x["source"] == "qBittorrent download"]
    assert [x["remote"] for x in downloads] == [str(done)] and downloads[0]["exists"]
    # Nothing finished yet: a queued torrent with no data is skipped, not reported as a problem.
    q.completed = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        r = (await c.get("/api/config/pathcheck")).json()
    assert not [x for x in r["checks"] if x["source"] == "qBittorrent download"]
