from datetime import date

import httpx

from app import main, music_mixes as X
from app import music as M

# A small library: ar1 is played a lot, ar2 sounds like ar1, ar3 was never played, al9 just arrived.
SONGS = {
    "al1": [{"id": f"a{i}", "title": f"A song {i}", "artist": "Ann", "artistId": "ar1", "albumId": "al1",
             "playCount": 10 - i, "coverArt": "c1"} for i in range(6)],
    "al2": [{"id": f"b{i}", "title": f"B song {i}", "artist": "Bo", "artistId": "ar2", "albumId": "al2",
             "playCount": 1 if i == 0 else 0} for i in range(6)],
    "al3": [{"id": f"c{i}", "title": f"C song {i}", "artist": "Cy", "artistId": "ar3", "albumId": "al3"} for i in range(6)],
    "al9": [{"id": f"n{i}", "title": f"New {i}", "artist": "Ann", "artistId": "ar1", "albumId": "al9"} for i in range(4)],
}
ALBUM = {"al1": ("Ann", "ar1", 40), "al2": ("Bo", "ar2", 2), "al3": ("Cy", "ar3", 0), "al9": ("Ann", "ar1", 0)}


def fake(log):
    def ok(**body):
        return httpx.Response(200, json={"subsonic-response": {"status": "ok", "version": "1.16.1", **body}})

    def card(i):
        a, aid, pc = ALBUM[i]
        return {"id": i, "name": i.upper(), "artist": a, "artistId": aid, "coverArt": "c-" + i, "playCount": pc, "genre": "Pop"}

    def handler(req: httpx.Request):
        q, m = req.url.params, req.url.path.split("/")[-1].removesuffix(".view")
        log.append(m)
        if m == "getAlbumList2":
            return ok(albumList2={"album": [card(i) for i in {"frequent": ["al1", "al2"], "recent": ["al2", "al1"],
                                                               "newest": ["al3", "al9"]}.get(q["type"], [])]})
        if m == "getArtist":
            return ok(artist={"id": q["id"], "album": [{"id": i} for i, v in ALBUM.items() if v[1] == q["id"]]})
        if m == "getAlbum":
            return ok(album={"id": q["id"], "song": SONGS[q["id"]]})
        if m == "getSimilarSongs2":
            return ok(similarSongs2={"song": SONGS["al2"] + SONGS["al3"]})
        if m == "getRandomSongs":
            return ok(randomSongs={"song": [s for v in SONGS.values() for s in v]})
        return ok()
    return httpx.MockTransport(handler)


def setup(monkeypatch, log):
    X.forget()
    monkeypatch.setattr(main, "music", M.Subsonic("http://music:3001", "me", "pw", transport=fake(log)))
    monkeypatch.setattr(main.settings, "api_key", "")
    monkeypatch.setattr(main.settings, "music_mixes", "on")


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t")


async def test_made_for_you_from_the_library(monkeypatch):
    log = []
    setup(monkeypatch, log)
    async with client() as c:
        made = (await c.get("/api/music/home")).json()["mixes"]
        assert [m["name"] for m in made] == ["Daily Mix 1", "Daily Mix 2", "Discover Weekly", "Release Radar", "On Repeat"]
        assert made[0]["subtitle"] == "Ann and more" and made[0]["id"] == "streaminc-mix-daily-1"

        daily = (await c.get("/api/music/playlist/streaminc-mix-daily-1")).json()
        artists = [s["artist"] for s in daily["songs"]]
        assert artists[0] == "Ann" and "Ann" in artists and {"Bo", "Cy"} & set(artists)  # Ann, then artists like her
        assert len({s["id"] for s in daily["songs"]}) == len(daily["songs"])            # no repeats
        again = (await c.get("/api/music/playlist/streaminc-mix-daily-1")).json()
        assert again == daily                                                             # the same all day

        disc = (await c.get("/api/music/playlist/streaminc-mix-discover")).json()["songs"]
        assert disc and all(s["artist"] == "Cy" for s in disc)  # never played, from artists you don't play

        radar = (await c.get("/api/music/playlist/streaminc-mix-radar")).json()["songs"]
        assert radar[0]["albumId"] == "al9"  # new albums by artists you play come first

        rep = (await c.get("/api/music/playlist/streaminc-mix-repeat")).json()["songs"]
        assert [s["id"] for s in rep[:3]] == ["a0", "a1", "a2"] and all(s["id"] != "b1" for s in rep)

        assert (await c.get("/api/music/playlist/streaminc-mix-daily-9")).status_code == 502
    assert "scrobble" not in log and not any(m.startswith(("create", "update", "delete")) for m in log)


async def test_off_in_control(monkeypatch):
    log = []
    setup(monkeypatch, log)
    monkeypatch.setattr(main.settings, "music_mixes", "off")
    async with client() as c:
        assert (await c.get("/api/music/home")).json()["mixes"] == []


def test_new_picks_daily_monday_friday():
    wed = date(2026, 12, 9)
    assert X._period("daily", wed) == "2026-12-09"
    assert X._period("discover", wed) == "2026-12-07"   # Monday
    assert X._period("radar", wed) == "2026-12-04"      # last Friday
    assert X._period("radar", date(2026, 12, 11)) == "2026-12-11"
