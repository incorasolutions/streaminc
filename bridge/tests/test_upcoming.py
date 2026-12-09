import datetime as dt

from app import upcoming


def card(x):
    return {"title": x["title"]}


NOW = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
TODAY = NOW.astimezone().date()


def iso(days=0, hours=0):
    return (NOW + dt.timedelta(days=days, hours=hours)).isoformat().replace("+00:00", "Z")


def test_episode_codes():
    assert upcoming.episode_code([(3, 5)]) == "S03E05"
    assert upcoming.episode_code([(3, 5), (3, 4)]) == "S03E04–E05"
    assert upcoming.episode_code([(3, 1), (3, 2), (3, 3), (3, 4)]) == "4 episodes"
    assert upcoming.episode_code([(2, 9), (3, 1)]) == "2 episodes"


def test_day_names():
    assert upcoming.day_name(TODAY, TODAY) == "Today"
    assert upcoming.day_name(TODAY + dt.timedelta(days=1), TODAY) == "Tomorrow"
    assert upcoming.day_name(TODAY - dt.timedelta(days=1), TODAY) == "Yesterday"
    assert upcoming.day_name(dt.date(2026, 12, 17), dt.date(2026, 12, 10)) == "Thu 17 Dec"


def test_just_arrived_groups_per_series_newest_first_and_marks_new():
    series = {1: {"title": "Severance"}, 2: {"title": "Andor"}}
    imports = [
        {"seriesId": 1, "date": iso(hours=-2), "episode": {"seasonNumber": 2, "episodeNumber": 5}},
        {"seriesId": 1, "date": iso(hours=-3), "episode": {"seasonNumber": 2, "episodeNumber": 4}},
        {"seriesId": 2, "date": iso(days=-1, hours=-1), "episode": {"seasonNumber": 1, "episodeNumber": 1}},
        {"seriesId": 2, "date": iso(days=-9), "episode": {"seasonNumber": 1, "episodeNumber": 0}},   # too old
    ]
    movies = [{"title": "Dune", "hasFile": True, "movieFile": {"dateAdded": iso(hours=-1)}},
              {"title": "Old", "hasFile": True, "movieFile": {"dateAdded": iso(days=-30)}},
              {"title": "Wanted", "hasFile": False}]
    out = upcoming.just_arrived(imports, series, movies, card, card, NOW)
    assert [c["title"] for c in out] == ["Dune", "Severance", "Andor"]
    assert all(c["badge"] == "NEW" for c in out)
    assert out[1]["caption"].startswith("S02E04–E05 · ") and out[2]["caption"].startswith("S01E01 · ")


def test_this_week_soonest_first_one_card_per_series():
    s1, s2 = {"id": 1, "title": "Severance"}, {"id": 2, "title": "Andor"}
    eps = [
        {"series": s1, "seasonNumber": 2, "episodeNumber": 6, "airDateUtc": iso(days=3), "hasFile": False},
        {"series": s1, "seasonNumber": 2, "episodeNumber": 7, "airDateUtc": iso(days=10), "hasFile": False},  # after the week
        {"series": s2, "seasonNumber": 1, "episodeNumber": 3, "airDateUtc": iso(hours=2), "hasFile": False},
        {"series": s2, "seasonNumber": 1, "episodeNumber": 2, "airDateUtc": iso(days=-1), "hasFile": True},   # already here
    ]
    movies = [{"title": "Dune 3", "hasFile": False, "digitalRelease": iso(days=2), "inCinemas": iso(days=-60)},
              {"title": "Far", "hasFile": False, "inCinemas": iso(days=40)}]
    out = upcoming.this_week(eps, movies, card, card, TODAY)
    assert [c["title"] for c in out] == ["Andor", "Dune 3", "Severance"]
    assert out[0]["badge"] == "TODAY" and out[0]["caption"] == "Today · S01E03"
    assert out[1]["caption"].endswith("· digital") and "badge" not in out[2]


def test_slow_sonarr_history_is_not_asked_again_on_every_call(monkeypatch):
    """A Sonarr that doesn't answer in time is asked again after a while, not on every Home / library load."""
    import asyncio
    from app import main
    calls = []

    async def slow(path, **params):
        calls.append(path)
        raise asyncio.TimeoutError
    monkeypatch.setattr(main.sonarr, "get", slow)
    monkeypatch.setitem(main._imports_cache, "at", 0.0)
    for _ in range(5):
        asyncio.run(main._recent_imports())
    assert calls == ["/history"]


def test_just_arrived_asks_sonarr_only_for_the_new_series(monkeypatch):
    import asyncio
    import time
    from app import main
    asked = []
    iso = dt.datetime.now(dt.timezone.utc).isoformat()
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).isoformat()

    async def get(path, **params):
        asked.append((path, params.get("includeSeries")))
        if path == "/history":
            return {"records": [{"eventType": "downloadFolderImported", "seriesId": 7, "date": iso, "episode": {"seasonNumber": 1, "episodeNumber": 2}},
                                {"eventType": "downloadFolderImported", "seriesId": 8, "date": old, "episode": {"seasonNumber": 1, "episodeNumber": 1}}]}
        if path == "/series/7":
            return {"id": 7, "title": "Seven", "tvdbId": 1, "images": []}
        return []
    monkeypatch.setattr(main.sonarr, "get", get)
    monkeypatch.setattr(main.sonarr, "enabled", True)
    monkeypatch.setattr(main.radarr, "enabled", False)
    monkeypatch.setitem(main._imports_cache, "at", 0.0)
    monkeypatch.setitem(main._week_cache, "at", 0.0)
    rows = asyncio.run(main._week_rows())
    assert ("/history", None) in asked and "/series/7" in [p for p, _ in asked] and "/series/8" not in [p for p, _ in asked]
    assert rows[0]["key"] == "just_arrived" and rows[0]["items"][0]["badge"] == "NEW"
    assert time.time() - main._week_cache["at"] < 5
