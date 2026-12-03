"""Watch & burn: Prowlarr2 searches and grabs (its own download client), the bridge finds the download, plays it with
seeding off, and deletes it after you've watched it (or 48 h after you last played it) — only its own burns: never a
download Radarr/Sonarr handles, never one outside the burn category."""
import asyncio
import time

import httpx
from fastapi.testclient import TestClient

from app import burn as burn_mod
from app import main, streaming
from app.prowlarr import Prowlarr

H = "abcdef0123456789abcdef0123456789abcdef01"


class FakeQbit:
    enabled = True
    def __init__(self, torrents):
        self.torrents, self.deleted, self.no_seed, self.streaming = torrents, [], [], []
    async def all(self, category=None):
        return [t for t in self.torrents if not category or t.get("category") == category]
    async def torrent(self, h):
        return next((t for t in self.torrents if t["hash"] == h), None)
    async def no_seeding(self, h): self.no_seed.append(h)
    async def ensure_streaming_mode(self, h, idx=None): self.streaming.append(h)
    async def delete(self, h, files=True): self.deleted.append((h, files))
    async def stop(self, h): pass


class FakeArr:
    def __init__(self, queue=(), enabled=True):
        self.queue, self.enabled = list(queue), enabled
    async def get(self, path, **kw):
        if path == "/queue":
            return {"records": [{"downloadId": q} for q in self.queue]}
        if path == "/movie":
            return [{"title": "Heat", "year": 1995}]
        return {}


def setup(tmp_path, monkeypatch, torrents, queue=()):
    grabs, searches = [], []
    def handler(req):
        if req.method == "POST":
            grabs.append(req.content)
            return httpx.Response(200, json={})
        searches.append(dict(req.url.params.multi_items()))
        return httpx.Response(200, json=[
            {"guid": "g1", "indexerId": 7, "indexer": "Burner", "title": "Heat.1995.1080p.BluRay.x264", "size": 9_000_000_000,
             "seeders": 50, "protocol": "torrent", "infoHash": H.upper(), "publishDate": "2026-11-01T00:00:00Z"},
            {"guid": "u1", "indexerId": 7, "title": "Heat.1995.1080p.usenet", "protocol": "usenet"}])
    monkeypatch.setattr(main, "prowlarr2", Prowlarr("http://p2", "k", transport=httpx.MockTransport(handler)))
    q = FakeQbit(torrents)
    monkeypatch.setattr(main, "qbit", q)
    monkeypatch.setattr(main, "radarr", FakeArr(queue))
    monkeypatch.setattr(main, "sonarr", FakeArr(enabled=False))
    monkeypatch.setattr(main.tmdb, "key", "")
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "burn_category", "streaminc-burn")
    monkeypatch.setattr(main.settings, "burn_client", "qbittorrent")
    monkeypatch.setattr(main, "burns", burn_mod.Burns(str(tmp_path / "burn.json")))
    async def src(qbit, h, season=None, episode=None):
        return streaming.Source(candidates=[], size=1000, name="Heat.mkv",
                                torrent=streaming.TorrentPart(hash=h, file_index=0, file_offset=0, piece_size=16))
    async def ready(qbit, s): return 1000
    monkeypatch.setattr(streaming, "torrent_source", src)
    monkeypatch.setattr(streaming, "ready_from_start", ready)
    return TestClient(main.app), q, grabs, searches


def test_search_grab_play_and_burn_after_watching(tmp_path, monkeypatch):
    c, q, grabs, searches = setup(tmp_path, monkeypatch, [{"hash": H, "category": "streaminc-burn", "progress": 0.2, "name": "Heat.1995"}])
    r = c.get("/api/burn/movie/949/releases").json()
    assert [x["guid"] for x in r["releases"]] == ["g1"]                          # torrents only
    assert searches[0]["query"] == "Heat 1995" and searches[0]["categories"] == "2000"
    assert r["releases"][0]["quality"] == "BLURAY 1080p"
    assert c.post("/api/burn/movie/949/start", json={"guid": "g1", "indexerId": 7, "title": "Heat.1995.1080p.BluRay.x264",
                                                     "infoHash": H.upper()}).status_code == 200
    assert b'"guid":"g1"' in grabs[0].replace(b" ", b"")                       # Prowlarr2 grabs it (its own client)
    st = c.get("/api/burn/movie/949/status").json()
    assert st["playable"] and st["streamPath"] == "/stream/burn/movie/949" and q.no_seed == [H]   # seeding off
    assert c.post("/api/burn/movie/949/finished", json={"positionMs": 50, "durationMs": 100}).json() == {"burned": False, "keptHours": 48}
    assert q.deleted == []                                                       # halfway: kept (resume)
    assert c.post("/api/burn/movie/949/finished", json={"positionMs": 97, "durationMs": 100}).json() == {"burned": True}
    assert q.deleted == [(H, True)] and main.burns.get("movie:949") is None      # watched: torrent and files gone


def test_never_burns_what_isnt_its_own(tmp_path, monkeypatch):
    # Radarr handles this download: never deleted, the burn is just forgotten
    c, q, _, _ = setup(tmp_path, monkeypatch, [{"hash": H, "category": "streaminc-burn", "progress": 1}], queue=[H.upper()])
    main.burns.start("movie:949", title="Heat", release="Heat", info_hash=H, season=None, episode=None)
    main.burns.items["movie:949"]["state"] = "downloading"
    assert c.post("/api/burn/movie/949/burn").json() == {"burned": False} and q.deleted == []
    # outside the burn category: never deleted
    c, q, _, _ = setup(tmp_path, monkeypatch, [{"hash": H, "category": "movies", "progress": 1}])
    main.burns.start("movie:949", title="Heat", release="Heat", info_hash=H, season=None, episode=None)
    main.burns.items["movie:949"]["state"] = "downloading"
    assert c.post("/api/burn/movie/949/burn").json() == {"burned": False} and q.deleted == []


def test_unfinished_burns_go_after_48_hours(tmp_path):
    b = burn_mod.Burns(str(tmp_path / "burn.json"))
    b.start("episode:5", title="X", release="X", info_hash=None, season=1, episode=2)
    assert b.due() == []
    b.items["episode:5"]["lastPlayed"] = time.time() - 49 * 3600
    assert b.due() == ["episode:5"]
    assert burn_mod.Burns(str(tmp_path / "burn.json")).get("episode:5")       # kept across a bridge restart


def test_finds_the_download_without_a_hash(tmp_path):
    b = burn_mod.Burns(str(tmp_path / "burn.json"))
    it = b.start("movie:1", title="Heat", release="Heat.1995.1080p.BluRay.x264-GRP", info_hash=None, season=None, episode=None)
    old = {"hash": "old", "name": "Heat.1995.1080p.BluRay.x264-GRP", "added_on": it["started"] - 3600}
    new = {"hash": "new", "name": "Heat 1995 1080p BluRay x264-GRP", "added_on": it["started"] + 5}
    other = {"hash": "oth", "name": "Something.Else.2020", "added_on": it["started"] + 6}
    assert b.find_torrent(it, [old, other, new]) == "new"


def test_no_delete_routes_still():
    for route in main.app.routes:
        assert "DELETE" not in getattr(route, "methods", set())


def test_deluge_as_the_burn_client(tmp_path, monkeypatch):
    """Prowlarr2 + Deluge: the bridge logs in to Deluge's Web UI, finds the download, plays it in order with seeding
    off, reads its pieces, and removes it with its data when watched."""
    from app.deluge import Deluge
    calls = []
    status = {H: {"name": "Heat.1995.1080p", "progress": 30.0, "state": "Downloading", "save_path": "/downloads",
                  "label": "", "total_size": 1000, "time_added": time.time(), "piece_length": 16,
                  "files": [{"index": 0, "path": "Heat.1995.1080p/Heat.mkv", "size": 1000, "offset": 0}],
                  "file_priorities": [1], "pieces": [3, 3, 2, 1]}}
    def handler(req):
        import json as _j
        b = _j.loads(req.content)
        calls.append((b["method"], b["params"]))
        m, p = b["method"], b["params"]
        res = {"auth.login": True, "web.connected": True, "core.get_torrents_status": status,
               "core.get_torrent_status": status.get(p[0], {}) if m == "core.get_torrent_status" else None}.get(m)
        if m == "core.remove_torrent":
            status.pop(p[0], None); res = True
        return httpx.Response(200, json={"result": res, "error": None, "id": b["id"]})
    d = Deluge("http://deluge:8112", "pw", transport=httpx.MockTransport(handler))
    assert asyncio.run(d.piece_states(H)) == [2, 2, 1, 0]                       # Deluge 3/2/1 → done/downloading/not yet
    files = asyncio.run(d.files(H))
    assert files == [{"index": 0, "name": "Heat.1995.1080p/Heat.mkv", "size": 1000, "priority": 1}]
    t = asyncio.run(d.torrent(H))
    assert t["progress"] == 0.3 and t["content_path"] == "/downloads/Heat.1995.1080p" and t["category"] == ""

    c, q, grabs, _ = setup(tmp_path, monkeypatch, [])
    monkeypatch.setattr(main.settings, "burn_client", "deluge")
    monkeypatch.setattr(main, "deluge", d)
    assert c.post("/api/burn/movie/949/start", json={"guid": "g1", "indexerId": 7, "title": "Heat.1995.1080p", "infoHash": H}).status_code == 200
    st = c.get("/api/burn/movie/949/status").json()
    assert st["playable"] and st["streamPath"] == "/stream/burn/movie/949"
    opts = [p for m, p in calls if m == "core.set_torrent_options"]
    assert {"stop_at_ratio": True, "stop_ratio": 0.0, "remove_at_ratio": False} in [o[1] for o in opts]       # seeding off
    assert any(o[1].get("sequential_download") for o in opts)                                                 # in order
    assert c.post("/api/burn/movie/949/finished", json={"positionMs": 99, "durationMs": 100}).json() == {"burned": True}
    assert ("core.remove_torrent", [H, True]) in calls and q.deleted == []      # removed in Deluge; qBittorrent untouched


def test_bridge_adds_the_release_to_deluge_itself(tmp_path, monkeypatch):
    """Prowlarr2's own Deluge client failed ("Unknown method": Deluge's Label plugin off): the bridge downloads the
    release from Prowlarr2 and adds it to Deluge itself; the label is skipped when the plugin is off."""
    import base64
    import json as _j
    from app.deluge import Deluge
    torrent = b"d8:announce3:url4:infod6:lengthi1000e4:name8:Heat.mkv12:piece lengthi16e6:pieces0:ee"
    calls = []
    def dh(req):
        b = _j.loads(req.content)
        calls.append((b["method"], b["params"]))
        if b["method"].startswith("label."):
            return httpx.Response(200, json={"result": None, "error": {"message": "Unknown method", "code": 2}, "id": b["id"]})
        res = {"auth.login": True, "web.connected": True, "core.add_torrent_file": H}.get(b["method"])
        return httpx.Response(200, json={"result": res, "error": None, "id": b["id"]})
    c, q, grabs, _ = setup(tmp_path, monkeypatch, [])
    monkeypatch.setattr(main.settings, "burn_client", "deluge")
    monkeypatch.setattr(main, "deluge", Deluge("http://deluge:8112", "pw", transport=httpx.MockTransport(dh)))
    def ph(req):
        if req.url.path.endswith("/download"):
            return httpx.Response(302, headers={"location": "http://p2/api/v1/file"})
        if req.url.path.endswith("/file"):
            return httpx.Response(200, content=torrent)
        return httpx.Response(200, json=[
            {"guid": "g1", "indexerId": 7, "title": "Heat.1995.1080p.WEB", "protocol": "torrent", "seeders": 5,
             "downloadUrl": "http://p2/api/v1/indexer/7/download?link=x"},
            {"guid": "g2", "indexerId": 7, "title": "Heatwave.2022.1080p", "protocol": "torrent"},   # another title
            {"guid": "g3", "indexerId": 7, "title": "Boston.Blue.S02E02.1080p", "protocol": "torrent"}])
    monkeypatch.setattr(main, "prowlarr2", Prowlarr("http://p2", "k", transport=httpx.MockTransport(ph)))
    assert [x["guid"] for x in c.get("/api/burn/movie/949/releases").json()["releases"]] == ["g1"]
    assert c.post("/api/burn/movie/949/start", json={"guid": "g1", "indexerId": 7, "title": "Heat.1995.1080p.WEB"}).status_code == 200
    add = next(p for m, p in calls if m == "core.add_torrent_file")
    assert base64.b64decode(add[1]) == torrent and add[2] == {}               # Deluge's default download folder
    assert ("label.get_labels", []) in calls                                   # tried, plugin off: skipped
    assert main.burns.get("movie:949")["hash"] == H.lower() and grabs == []    # its hash; Prowlarr2 didn't grab


def test_torrent_and_magnet_hashes():
    import hashlib
    info = b"d6:lengthi5e4:name1:ae"
    assert burn_mod.torrent_hash(b"d8:announce1:x4:info" + info + b"e") == hashlib.sha1(info).hexdigest()
    assert burn_mod.magnet_hash(f"magnet:?xt=urn:btih:{H.upper()}&dn=x") == H
    assert burn_mod.title_matches("The Rookie", "The.Rookie.S02E02.1080p") and not burn_mod.title_matches("The Rookie", "Boston.Blue.S02E02")


def test_transmission_as_the_burn_client(tmp_path, monkeypatch):
    """Transmission: session-id handshake, the bridge adds the release, plays it in order with seeding off, reads its
    pieces, and removes it with its data when watched."""
    import base64
    import json as _j
    from app.transmission import Transmission
    torrent = b"d8:announce3:url4:infod6:lengthi1000e4:name8:Heat.mkv12:piece lengthi16e6:pieces0:ee"
    calls, store = [], {}
    def handler(req):
        if req.headers.get("X-Transmission-Session-Id") != "sid":
            return httpx.Response(409, headers={"X-Transmission-Session-Id": "sid"})
        b = _j.loads(req.content)
        m, a = b["method"], b.get("arguments") or {}
        calls.append((m, a))
        res = {}
        if m == "torrent-add":
            assert base64.b64decode(a["metainfo"]) == torrent
            store[H] = {"hashString": H, "name": "Heat.mkv", "percentDone": 0.3, "status": 4, "downloadDir": "/downloads",
                        "labels": [], "totalSize": 1000, "addedDate": time.time(), "pieceSize": 16, "pieceCount": 4,
                        "pieces": base64.b64encode(bytes([0b11000000])).decode(),
                        "files": [{"name": "Heat.mkv", "length": 1000}], "fileStats": [{"wanted": True}]}
            res = {"torrent-added": {"hashString": H}}
        elif m == "torrent-get":
            ts = [t for h, t in store.items() if not a.get("ids") or h in a["ids"]]
            res = {"torrents": [{k: t[k] for k in a["fields"] if k in t} for t in ts]}
        elif m == "torrent-remove":
            for h in a["ids"]:
                store.pop(h, None)
        elif m == "session-get":
            res = {"version": "4.0.6"}
        return httpx.Response(200, json={"result": "success", "arguments": res})
    t = Transmission("http://tr:9091", transport=httpx.MockTransport(handler))
    assert t.base_url == "http://tr:9091/transmission/rpc"
    c, q, grabs, _ = setup(tmp_path, monkeypatch, [])
    monkeypatch.setattr(main.settings, "burn_client", "transmission")
    monkeypatch.setattr(main, "transmission", t)
    def ph(req):
        if req.url.path.endswith("/download"):
            return httpx.Response(200, content=torrent)
        return httpx.Response(200, json=[{"guid": "g1", "indexerId": 7, "title": "Heat.1995.1080p.WEB", "protocol": "torrent",
                                          "downloadUrl": "http://p2/api/v1/indexer/7/download?link=x"}])
    monkeypatch.setattr(main, "prowlarr2", Prowlarr("http://p2", "k", transport=httpx.MockTransport(ph)))
    assert [x["guid"] for x in c.get("/api/burn/movie/949/releases").json()["releases"]] == ["g1"]
    assert c.post("/api/burn/movie/949/start", json={"guid": "g1", "indexerId": 7, "title": "Heat.1995.1080p.WEB"}).status_code == 200
    assert grabs == [] and main.burns.get("movie:949")["hash"] == H
    assert ("torrent-set", {"ids": [H], "labels": ["streaminc-burn"]}) in calls
    st = c.get("/api/burn/movie/949/status").json()
    assert st["playable"] and st["streamPath"] == "/stream/burn/movie/949"
    assert any(m == "torrent-set" and a.get("seedRatioMode") == 1 and a.get("seedRatioLimit") == 0 for m, a in calls)
    assert asyncio.run(t.piece_states(H)) == [2, 2, 0, 0]
    assert asyncio.run(t.files(H)) == [{"index": 0, "name": "Heat.mkv", "size": 1000, "priority": 1}]
    assert asyncio.run(t.torrent(H))["content_path"] == "/downloads/Heat.mkv"
    assert c.post("/api/burn/movie/949/finished", json={"positionMs": 99, "durationMs": 100}).json() == {"burned": True}
    assert ("torrent-remove", {"ids": [H], "delete-local-data": True}) in calls and q.deleted == []


def test_a_downloaded_burn_shows_as_there_and_burns_when_watched(tmp_path, monkeypatch):
    """Not in the library, but burned: the movie's status says ready with Play from the burn (every app shows it);
    progress at the end saved through /api/watch (any app) burns it."""
    c, q, _, _ = setup(tmp_path, monkeypatch, [{"hash": H, "category": "streaminc-burn", "progress": 1.0, "name": "Heat.1995"}])
    monkeypatch.setattr(main.settings, "watch_dir", str(tmp_path / "watch"), raising=False)
    async def nothing(tmdb_id): return None, None, None
    monkeypatch.setattr(main, "_movie_source", nothing)
    assert c.get("/api/movie/949/status").json()["state"] == "none"                 # no burn: nothing
    main.burns.start("movie:949", title="Heat", release="Heat.1995", info_hash=H, season=None, episode=None)
    st = c.get("/api/movie/949/status").json()
    assert st["burn"] and st["playable"] and st["state"] == "ready" and st["streamPath"] == "/stream/burn/movie/949"
    called = []
    async def serve(src, request, dl):
        called.append(src.torrent.hash)
        from fastapi.responses import Response
        return Response(b"ok")
    monkeypatch.setattr(streaming, "serve", serve)
    assert c.get("/stream/movie/949").status_code == 200 and called == [H]     # the usual stream plays the burn
    at = int(time.time() * 1000)
    c.put("/api/watch", json={"progress": {"movie:949": {"p": {"positionMs": 40, "durationMs": 100}, "at": at}}})
    assert q.deleted == []                                                          # halfway: kept
    c.put("/api/watch", json={"marks": {"movie:949": {"w": True, "at": at + 1}}})
    assert q.deleted == [(H, True)] and main.burns.get("movie:949") is None         # watched: burned


def test_fastest_races_the_best_three_and_keeps_the_quickest(tmp_path, monkeypatch):
    """⚡ Fastest: the best 3 releases download at once; the one that got furthest is kept, the others deleted
    (they're the burn's own); the indexers' results are remembered and slow ones leave the list."""
    hashes = {"g1": "1" * 40, "g2": "2" * 40, "g3": "3" * 40, "g4": "4" * 40}
    class Racer(FakeQbit):
        added = []
        async def add(self, kind, payload, category=None):
            h = hashes[payload.decode()]
            self.added.append(h)
            self.torrents.append({"hash": h, "category": category, "progress": {"1": 0.01, "2": 0.30, "3": 0.0}[h[0]],
                                  "size": 1_000_000_000, "name": h})
            return h
    q = Racer([])
    c, _, grabs, _ = setup(tmp_path, monkeypatch, [])
    monkeypatch.setattr(main, "qbit", q)
    monkeypatch.setattr(main, "indexer_stats", burn_mod.IndexerStats(str(tmp_path / "idx.json")))
    def ph(req):
        if req.url.path.endswith("/download"):
            return httpx.Response(200, content=req.url.params["g"].encode())
        return httpx.Response(200, json=[
            {"guid": g, "indexerId": 7, "indexer": f"I{g[1]}", "title": f"Heat.1995.{g}", "protocol": "torrent",
             "seeders": s, "downloadUrl": f"http://p2/api/v1/indexer/7/download?g={g}"}
            for g, s in (("g1", 90), ("g2", 50), ("g3", 40), ("g4", 0))])
    monkeypatch.setattr(main, "prowlarr2", Prowlarr("http://p2", "k", transport=httpx.MockTransport(ph)))
    async def no_wait(key): pass
    monkeypatch.setattr(main, "_burn_measure_later", no_wait)
    # bytes as "torrent files": the fake client's add() reads the guid back
    async def fetch(link): return "file", link.split("g=")[1].encode()
    monkeypatch.setattr(main.prowlarr2, "fetch", fetch)
    rows = c.get("/api/burn/movie/949/releases").json()["releases"]
    assert rows[0]["guid"] == "auto" and [r["guid"] for r in rows[1:]] == ["g1", "g2", "g3"]   # g4: dead, left out
    assert c.post("/api/burn/movie/949/start", json={"guid": "auto", "indexerId": 0}).json()["racing"] == 3
    assert sorted(q.added) == sorted([hashes["g1"], hashes["g2"], hashes["g3"]]) and grabs == []
    it = main.burns.get("movie:949")
    asyncio.run(main._burn_race_step(it, force=True))
    assert it["hash"] == hashes["g2"] and "race" not in it                       # g2 got furthest: kept
    assert sorted(h for h, _ in q.deleted) == sorted([hashes["g1"], hashes["g3"]])  # the others deleted
    st = main.indexer_stats
    assert st.data["I2"]["wins"] == 1 and st.data["I1"]["wins"] == 0
    for _ in range(3):
        st.record("I3", False, 1000.0)
    assert st.slow("I3") and not st.slow("I2")
    rows = c.get("/api/burn/movie/949/releases").json()["releases"]
    assert "g3" not in [r["guid"] for r in rows]                                  # a slow indexer leaves the list
