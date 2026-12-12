"""Drives the box's screens with remote keys against the fake bridge (run under a virtual display):
python ui_driver.py <bridge url> <out dir>. Prints a JSON report; exit 0 = every check passed."""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QSG_RENDER_LOOP", "basic")

from PySide6.QtCore import QMetaObject, QObject, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
import PySide6.QtQuick  # noqa: E402,F401  (the tests read Qt Quick items from Python)
from PySide6.QtTest import QTest  # noqa: E402

URL, OUT = sys.argv[1], sys.argv[2]
sys.stderr = open(os.path.join(OUT, "log.txt"), "w", buffering=1)
app = QGuiApplication(sys.argv[:1])

from streaminc_tv.backend import Backend  # noqa: E402
from streaminc_tv.extplayer import Player  # noqa: E402
from streaminc_tv.bridge import Bridge  # noqa: E402
from streaminc_tv.relay import Relay  # noqa: E402
from streaminc_tv.store import Store  # noqa: E402

store = Store()
store.set(bridgeUrl=URL, apiKey="k")
bridge = Bridge(store)
relay = Relay(bridge)
backend = Backend(bridge, "Test box")
from streaminc_tv.cache import Cache  # noqa: E402
box_cache = Cache(OUT)                     # as on the box: pictures and information kept, the library pre-loaded
bridge.cache = backend.cache = box_cache
player = Player(OUT)
engine = QQmlApplicationEngine()
errors = []
engine.warnings.connect(lambda ws: errors.extend(w.toString() for w in ws))
from streaminc_tv.app import load  # noqa: E402
from streaminc_tv import keys  # noqa: E402
remote = keys.install(app)                 # as on the box: the remote's keys and the screensaver's idle clock
win = load(engine, backend, player, remote)
nav = win.findChild(QObject, "nav")
checks = []
OS_STATUS = os.path.join(OUT, "os-update.json")
os.environ["STREAMINC_OS_STATUS"] = OS_STATUS


def os_status(state, message, restart):
    with open(OS_STATUS, "w") as f:
        json.dump({"state": state, "message": message, "installed": 12, "restart": restart, "at": 1765200000}, f)


def qml(expr):
    from PySide6.QtQml import QQmlExpression
    return QQmlExpression(engine.contextForObject(nav), nav, expr).evaluate()


def cur(prop):
    return nav.property("currentItem").property(prop)
marks = {}


def page():
    item = nav.property("currentItem")
    return item.metaObject().className().split("_")[0] if item else ""


def state():
    return json.load(urllib.request.urlopen(URL + "/_state"))


def check(name, ok, info=""):
    checks.append({"check": name, "ok": bool(ok), "info": str(info)})


def shot(name):
    win.grabWindow().save(os.path.join(OUT, name + ".png"))


def key(k, n=1):
    for _ in range(n):
        QTest.keyClick(win, k)


def page_rows():
    v = nav.property("currentItem").property("rows")
    return [r["title"] for r in var(v)]


def focus_in_top_bar():
    f = win.activeFocusItem()
    while f is not None:
        if f.metaObject().className().startswith("TopBar"):
            return True
        f = f.parentItem()
    return False


def explore_columns():
    pg = nav.property("currentItem")
    for f in pg.findChildren(QObject):
        if f.metaObject().className().startswith("QQuickGridView"):
            return max(1, int(f.property("width") // f.property("cellWidth")))
    return 1


def explore_index():
    pg = nav.property("currentItem")
    for f in pg.findChildren(QObject):
        if f.metaObject().className().startswith("QQuickGridView"):
            return f.property("currentIndex")
    return -1


def focus_in_page_row():
    """The remote's focus is on something in a title page's rows (not lost)."""
    f = win.activeFocusItem()
    pg = nav.property("currentItem")
    while f is not None:
        if f.metaObject().className().startswith("MediaRow") or f.objectName() == "rowList":
            return True
        if f == pg:
            return False
        f = f.parentItem()
    return False


def page_scroll():
    pg = nav.property("currentItem")
    for f in pg.findChildren(QObject):
        if f.metaObject().className().startswith("QQuickFlickable"):
            return f.property("contentY")
    return -1


def details_end_y():
    """Where the last line of a title page's Details ends on the screen."""
    pg = nav.property("currentItem")
    end = pg.findChild(QObject, "detailsEnd")
    return end.mapToItem(pg, 0, 0).y() if end is not None else 99999


def var(v):
    return v.toVariant() if hasattr(v, "toVariant") else v


def rows():
    return var(nav.property("currentItem").property("rows")) or []


def video():
    return player


steps = [
    (2500, lambda: (check("profiles first", page() == "ProfilesPage", page()), shot("01-profiles"))),
    (0, lambda: (key(Qt.Key_Right), key(Qt.Key_Return))),                                  # Ana (Kids)
    (1500, lambda: (check("kids home", page() == "HomePage" and backend.profileKids, page()), shot("02-home-kids"))),
    (0, lambda: (key(Qt.Key_Up, 8), key(Qt.Key_Right, 6), key(Qt.Key_Return))),               # → past Settings: the box menu
    (800, lambda: (shot("02b-box-menu"), key(Qt.Key_Down), key(Qt.Key_Down), key(Qt.Key_Up), key(Qt.Key_Up), key(Qt.Key_Return))),  # ↓↓↑↑ in the menu: Switch profile
    (1200, lambda: (check("↑/↓ stay in the box menu", page() == "ProfilesPage", page()), key(Qt.Key_Escape))),
    (800, lambda: (key(Qt.Key_Up, 8), key(Qt.Key_Right, 5), key(Qt.Key_Return))),               # Settings
    (800, lambda: (check("settings", page() == "SettingsPage", page()), shot("03-settings"), key(Qt.Key_Down, 3), key(Qt.Key_Return))),   # Intros, credits & next episode
    (1200, lambda: (check("intros page", page() == "IntrosPage", page()),
                    check("detection status from the bridge", "412 files known" in json.dumps(var(nav.property("currentItem").property("status")) or {}) or
                          (var(nav.property("currentItem").property("status")) or {}).get("known") == 412, var(nav.property("currentItem").property("status"))),
                    shot("03b-intros"), key(Qt.Key_Escape))),
    (800, lambda: (check("back in settings", page() == "SettingsPage", page()), os_status("done", "12 updates installed. One of them needs a restart.", True),
                   qml("void app.push('SystemUpdatePage.qml')"))),
    (1200, lambda: (check("system update page", page() == "SystemUpdatePage", page()),
                    check("restart offered when an update needs it", bool(cur("restartOffered")), ""),
                    check("its result shown", "12 updates installed" in cur("messageText"), cur("messageText")),
                    shot("03c-system-update"), os_status("running", "Installing 3 updates… the box keeps working meanwhile", False))),
    (2500, lambda: (check("progress followed", "Installing 3 updates" in cur("messageText") and not cur("restartOffered"), cur("messageText")),
                    key(Qt.Key_Escape))),
    (800, lambda: (check("back in settings again", page() == "SettingsPage", page()), key(Qt.Key_Up, 3))),
    (0, lambda: key(Qt.Key_Return)),                                                         # Profile: switch
    (800, lambda: (check("switch profile", page() == "ProfilesPage", page()), key(Qt.Key_Left), key(Qt.Key_Return))),
    (600, lambda: (shot("04-pin"), key(Qt.Key_1), key(Qt.Key_2), key(Qt.Key_3), key(Qt.Key_4))),   # PIN for Main
    (1500, lambda: (check("main after PIN", page() == "HomePage" and not backend.profileKids, backend.profileName), shot("05-home"))),
    (0, lambda: (key(Qt.Key_Up, 8), key(Qt.Key_Right, 5), key(Qt.Key_Return))),               # YouTube (not on Kids profiles)
    (1000, lambda: (check("youtube page", page() == "YouTubePage", page()), shot("05c-youtube"), key(Qt.Key_Escape))),
    (800, lambda: (check("back home from YouTube", page() == "HomePage", page()), key(Qt.Key_Up, 8))),
    (0, lambda: (check("home banner", (nav.property("currentItem").property("heroCount") or 0) > 0, nav.property("currentItem").property("heroCount")), shot("05a-home-banner"), key(Qt.Key_Down, 3))),   # ↓ banner, ↓ rows: onto Recently added
    (1500, lambda: (check("ratings on the home page (IMDb, Rotten Tomatoes, TMDB)", "Rotten Tomatoes" in json.dumps(var(nav.property("currentItem").property("ratingsFor")) or {}), ""),
                    shot("05b-home-ratings"), key(Qt.Key_Up, 3))),
    (0, lambda: (key(Qt.Key_Down, 3), key(Qt.Key_Return))),                                  # the top bar keeps the remote: ↓ banner, ↓ Continue watching, ↓ Recently added, OK
    (1500, lambda: (check("details", page() == "DetailsPage", page()), shot("06-details"))),
    (0, lambda: (key(Qt.Key_Right), key(Qt.Key_Return))),                                    # Subtitles
    (1500, lambda: (check("subtitles page", page() == "SubtitlesPage", page()), shot("08-subtitles"), key(Qt.Key_Down), key(Qt.Key_Return))),
    (1200, lambda: (check("subtitle saved", (state()["saved_sub"] or {}).get("id") == "os:1", state()["saved_sub"]),
                    check("back on details", page() == "DetailsPage", page()), key(Qt.Key_Left), key(Qt.Key_Return))),   # Play
    (4000, lambda: (check("player", page() == "PlayerPage", page()), check("plays", player.property("position") > 0.5, player.property("position")),
                    check("the intro (1 s – 20 s) skipped by itself", player.property("position") >= 19, player.property("position")),
                    check("russian audio picked", '"lang": "rus", "title": "", "selected": true' in player.property("tracks"), player.property("tracks")),
                    check("subtitle track added", '"type": "sub"' in player.property("tracks"), player.property("tracks")),
                    shot("09-playing"))),
    # Find more subtitles inside the player: the bridge's results as a menu over the playing movie
    (0, lambda: player.command(["script-message", "streaminc", "subtitles"])),
    (2500, lambda: (player.command(["keypress", "DOWN"]), player.command(["keypress", "ENTER"]))),   # 2nd result: Română
    (2500, lambda: (check("subtitle chosen in the player", (state()["saved_sub"] or {}).get("id") == "rl:2", state()["saved_sub"]),
                    check("movie kept playing", page() == "PlayerPage" and player.property("running"), page()),
                    check("its track is on", '"lang": "ro"' in player.property("tracks"), player.property("tracks")))),
    (0, lambda: key(Qt.Key_Escape)),
    (1500, lambda: (check("back to details", page() == "DetailsPage", page()),
                    check("progress saved", (state()["watch"]["progress"].get("movie:604") or {}).get("p", {}).get("positionMs", 0) > 1000, state()["watch"]["progress"]),
                    shot("11-details-resume"))),
    # Settings → Subtitles: ro. Without a chosen subtitle, the Romanian one is loaded by itself.
    (0, lambda: (backend.setSetting("subtitleLanguages", "ro"), urllib.request.urlopen(urllib.request.Request(URL + "/api/subtitles/saved/movie/604", method="DELETE")),
                 key(Qt.Key_Return))),                                                       # Resume
    (5000, lambda: (check("romanian subtitle by itself", '"lang": "ro"' in player.property("tracks") and '"selected": true, "external": true' in player.property("tracks"), player.property("tracks")),
                    check("the automatic subtitle is remembered", (state()["saved_sub"] or {}).get("id") == "rl:2", state()["saved_sub"]),
                    shot("11b-auto-romanian"), key(Qt.Key_Escape))),
    (1500, lambda: check("back again", page() == "DetailsPage", page())),
    (0, lambda: key(Qt.Key_Escape)),                                                         # Home
    (1500, lambda: (check("continue watching row", [r["title"] for r in rows()][:1] == ["Continue watching"], [r["title"] for r in rows()]), shot("12-home-continue"))),
    # an episode in Continue watching opens like a movie: Resume / Play from start (it doesn't just start playing)
    (0, lambda: (key(Qt.Key_Up, 8), key(Qt.Key_Down, 2))),                                  # top bar, ↓ banner, ↓ Continue watching
    (600, lambda: (key(Qt.Key_Right), key(Qt.Key_Return))),                                  # its 2nd: the episode
    (1500, lambda: (check("episode opens like a movie", page() == "EpisodeInfoPage" and not player.property("running"), page()),
                    check("resume offered at 9:55", abs((nav.property("currentItem").property("resumeAt") or 0) - 595) < 1, nav.property("currentItem").property("resumeAt")),
                    shot("12b-continue-episode"))),
    (1200, lambda: check("episode page rows: the season, cast & crew, more like this", page_rows() == ["Season 1", "Cast & crew", "More like this"], page_rows())),
    (0, lambda: key(Qt.Key_Down, 3)),                                                        # down to More like this, the last row
    (1200, lambda: (check("episode page: the last row and the details fully visible", details_end_y() + 40 <= 1080, details_end_y()),
                    shot("12d-episode-bottom"), key(Qt.Key_Up, 3))),
    (800, lambda: (key(Qt.Key_Right, 3), key(Qt.Key_Return))),                              # All episodes
    (2500, lambda: (check("all episodes: the series' page, its season selected", page() == "DetailsPage", page()),
                    shot("12c-all-episodes"), key(Qt.Key_Return))),                           # OK on the season
    (1500, lambda: (check("its episodes, on the one from Continue watching", page() == "EpisodesPage" and nav.property("currentItem").property("at") == 1,
                          nav.property("currentItem").property("at")), key(Qt.Key_Escape))),
    (1000, lambda: key(Qt.Key_Escape)),                                                      # the series page
    (1000, lambda: key(Qt.Key_Escape)),                                                      # the episode page → Home
    (0, lambda: (key(Qt.Key_Up, 8), key(Qt.Key_Right), key(Qt.Key_Return))),                    # Search
    (800, lambda: (check("search", page() == "SearchPage", page()), [key(k) for k in (Qt.Key_B, Qt.Key_R, Qt.Key_E, Qt.Key_A, Qt.Key_K)])),
    (1500, lambda: (shot("13-search"), check("search results", "Breaking Bad" in json.dumps(var(nav.property("currentItem").property("results"))), ""), key(Qt.Key_Down, 6), key(Qt.Key_Right, 5))),
    # the keyboard keeps ↓ on its bottom row and moves with →: "Search" (bottom right) is reachable; OK on it → results
    (300, lambda: (check("keyboard → reaches Search", nav.property("currentItem").property("kbAt") == 45,
                         nav.property("currentItem").property("kbAt")), key(Qt.Key_Return))),
    (600, lambda: (key(Qt.Key_Right, 4), key(Qt.Key_Return))),
    (800, lambda: key(Qt.Key_Return)),                                                       # Breaking Bad
    (1500, lambda: (check("series", page() in ("DetailsPage", "EpisodesPage"), page()), shot("14-series"),
                    page() == "DetailsPage" and key(Qt.Key_Return))),                                        # OK on Season 1: its episodes
    (1200, lambda: (check("episodes page", page() == "EpisodesPage", page()), shot("14a-episodes"))),
    (0, lambda: (key(Qt.Key_Up, 5), key(Qt.Key_Down, 2), key(Qt.Key_Right))),                # Episode 3, →: choose a release
    (1500, lambda: (check("releases page", page() == "ReleasesPage", page()), shot("14b-releases"), key(Qt.Key_Right), key(Qt.Key_Return))),  # Whole season
    (1500, lambda: (shot("14c-season-packs"), key(Qt.Key_Down), key(Qt.Key_Return))),
    (1500, lambda: (check("season pack grabbed", "episode:1003:season:S01.pack" in state()["grabs"], state()["grabs"]),
                    check("back on the episodes", page() == "EpisodesPage", page()))),
    # 🔥 Watch & burn episode 3: → (choose a release), the Watch & burn tab, a release, it plays, back: the bridge is told
    (0, lambda: key(Qt.Key_Right)),
    (1500, lambda: (key(Qt.Key_Right, 2), key(Qt.Key_Return))),                              # This episode → Whole season → 🔥 Watch & burn
    (1500, lambda: (check("watch & burn releases", "Watch & burn" in str(nav.property("currentItem").property("scope") == "burn" and "Watch & burn"), nav.property("currentItem").property("scope")),
                    shot("14d-watch-and-burn"), key(Qt.Key_Down), key(Qt.Key_Return))),
    (5000, lambda: (check("burn started through the bridge", any(b.get("start") == "episode:1003" and b.get("guid") == "b1" for b in state()["burn"]), state()["burn"]),
                    check("burn plays its own stream", page() == "PlayerPage" and any(b.get("streamed") == "episode:1003" for b in state()["burn"]), page()),
                    key(Qt.Key_Escape))),
    (2000, lambda: check("the bridge is told when it stops", any(b.get("finished") == "episode:1003" and b.get("durationMs", 0) > 0 for b in state()["burn"]), state()["burn"])),
    (0, lambda: key(Qt.Key_Return)),                                                         # Episode 3: not on the server → Download & play
    (2500, lambda: (check("episode download started", "episode:1003" in state()["auto"], state()["auto"]),
                    check("waiting on the series page", page() == "DetailsPage", page()), shot("15-waiting"),
                    key(Qt.Key_Down))),                                                      # ↓ from the seasons: straight to Cast & crew
    (800, lambda: (check("↓ from the seasons goes past the episodes", page() == "DetailsPage" and page_scroll() > 0, page_scroll()),
                   key(Qt.Key_Up, 4))),
    (800, lambda: check("back up: the series' title in view", page_scroll() == 0, page_scroll())),
    (0, lambda: (key(Qt.Key_Escape), key(Qt.Key_Escape))),
    (1000, lambda: (key(Qt.Key_Up, 8), key(Qt.Key_Right, 3), key(Qt.Key_Return))),               # Live TV
    (1500, lambda: (check("live", page() == "LivePage", page()), check("the top bar keeps the remote", focus_in_top_bar(), ""), shot("16-live"), key(Qt.Key_Down, 2), key(Qt.Key_Return))),   # ↓ the groups, ↓ the channels
    (3500, lambda: (check("live player", page() == "LivePlayerPage", page()), check("live plays", player.property("position") > 0.3, player.property("position")),
                    shot("17-live-player"), player.command(["playlist-next"]))),
    (3000, lambda: (check("channel down", backend.setting("liveChannel") == "c2", backend.setting("liveChannel")), key(Qt.Key_Escape))),
    (1500, lambda: (check("back from live", page() == "LivePage" and not player.property("running"), page()), key(Qt.Key_Escape))),
    # Music: Shuffle all plays (sound only), Made for you → Get playlist, an album → Play, a new release → get it
    (0, lambda: (key(Qt.Key_Up), key(Qt.Key_Left, 7), key(Qt.Key_Right, 4), key(Qt.Key_Return))),          # top bar: Home, →→→→ Music
    (2500, lambda: (check("music page", page() == "MusicPage", page()), shot("18-music"), key(Qt.Key_Down), key(Qt.Key_Return))),          # ↓ Shuffle all
    (3500, lambda: (check("now playing", page() == "NowPlayingPage", page()),
                    check("music plays", player.property("music") and player.property("running") and player.property("position") > 0.3, player.property("position")),
                    check("play counted", len(state()["music_played"]) >= 1, state()["music_played"]),
                    shot("19-now-playing"), key(Qt.Key_Escape))),
    (1200, lambda: (check("music keeps playing while browsing", page() == "MusicPage" and player.property("running"), page()), key(Qt.Key_Down), key(Qt.Key_Right, 2), key(Qt.Key_Return))),  # Made for you: past the 2 mixes
    (2000, lambda: (check("aurral playlist", page() == "MusicTracksPage", page()), shot("20-made-for-you"), key(Qt.Key_Right, 2), key(Qt.Key_Return))),   # Get playlist
    (1500, lambda: (check("playlist got", "mfy:1" in state()["music_got"], state()["music_got"]), key(Qt.Key_Escape))),
    (1000, lambda: (key(Qt.Key_Down), key(Qt.Key_Return))),                                 # Recently added: Album One
    (2000, lambda: (check("album", page() == "MusicTracksPage", page()), shot("21-album"), key(Qt.Key_Return))),            # Play
    (3000, lambda: (check("album plays", page() == "NowPlayingPage" and player.property("playlistPos") == 0 and player.property("running"), player.property("playlistPos")),
                    key(Qt.Key_Escape))),
    (1000, lambda: key(Qt.Key_Escape)),
    (1000, lambda: (check("back on music", page() == "MusicPage", page()), key(Qt.Key_Down), key(Qt.Key_Return))),          # a new release: get it
    (1500, lambda: (check("release requested", [r.get("id") for r in state()["music_requests"]] == ["r1"], state()["music_requests"]), shot("22-music-rows"))),
    (0, lambda: player.stop()),
    # What to watch: browse everything with filters; a title's page has the rows after Cast & crew
    (800, lambda: (key(Qt.Key_Up, 8), key(Qt.Key_Left, 7), key(Qt.Key_Right, 2), key(Qt.Key_Return))),
    (2500, lambda: (check("what to watch", page() == "ExplorePage" and len(var(nav.property("currentItem").property("items"))) > 0, page()),
                    check("what to watch: the top bar keeps the remote", focus_in_top_bar(), ""),
                    shot("23-what-to-watch"), key(Qt.Key_Down), key(Qt.Key_Right), key(Qt.Key_Return))),      # ↓ Series
    (1500, lambda: (check("series explored", (state().get("explore") or [{}])[-1].get("kind") == "tv", state().get("explore")),
                    key(Qt.Key_Left), key(Qt.Key_Return))),                                                   # Movies
    # down the grid: more titles load as you go, and you stay where you are
    (1500, lambda: (key(Qt.Key_Down, 2), key(Qt.Key_Down, 2))),
    (1500, lambda: (check("more titles loaded", len(var(nav.property("currentItem").property("items"))) > 23,
                          len(var(nav.property("currentItem").property("items")))),
                    check("still down the page, not back at the top", explore_index() >= 14, explore_index()),
                    key(Qt.Key_Up, explore_index() // explore_columns()))),                                      # up to the first row
    (800, lambda: key(Qt.Key_Return)),                                                                          # back on the first row: OK
    # down onto the rows while the cast & crew rows are still on their way (they rebuild the rows when they come)
    (900, lambda: key(Qt.Key_Down, 3)),
    (2500, lambda: (key(Qt.Key_Down),
                    check("the remote still works after the rows came in", focus_in_page_row(), str(win.activeFocusItem())))),
    (0, lambda: key(Qt.Key_Up, 12)),
    (900, lambda: (check("title from what to watch", page() == "DetailsPage", page()),
                    check("rows after cast & crew", [r.toVariant()["title"] if hasattr(r, "toVariant") else r["title"] for r in var(nav.property("currentItem").property("rows"))][:4]
                          == ["Trailers & extras  ·  YouTube", "Extras on your server", "The Matrix Collection", "More like this"],
                          [r["title"] for r in var(nav.property("currentItem").property("rows"))]),
                    check("reviews", len(var(nav.property("currentItem").property("reviewList"))) == 1, ""),
                    key(Qt.Key_Down, 2))),
    (800, lambda: (shot("24-cast-and-crew"), key(Qt.Key_Down, 3))),
    (800, lambda: (shot("25-more-rows"), key(Qt.Key_Down, 6))),                               # down to Reviews: the page's end
    (900, lambda: (shot("26-details-end"), check("details at the bottom fully visible", details_end_y() + 40 <= 1080, details_end_y()))),
    (0, lambda: key(Qt.Key_Up, 12)),                                                                      # all the way back up
    (900, lambda: (shot("27-details-top"), check("back at the top: the title is in view", page_scroll() == 0, page_scroll()))),
    (0, lambda: check("pictures kept on the box", len(os.listdir(box_cache.img_dir)) >= 5, len(os.listdir(box_cache.img_dir)))),
    # Collections: the page, its films, and Get the missing ones (the Main profile may download)
    (0, lambda: qml("void app.push('CollectionPage.qml', {collectionId: 2344})")),
    (1500, lambda: (check("collection page", page() == "CollectionPage" and len(var(cur("c"))["items"]) == 3, page()),
                    shot("28-collection"), key(Qt.Key_Return))),
    (1500, lambda: (check("missing film asked for", state().get("collection_got") is True, state().get("collection_got")),
                    check("nothing missing any more", var(cur("c"))["missing"] == [], var(cur("c"))["missing"]),
                    key(Qt.Key_Escape))),
    # a slow connection: Control's streaming quality → the bridge's smaller copy (HLS), with the preferred audio
    (0, lambda: (qml("app.health = Object.assign({}, app.health, {transcode: {home: 1000, away: 1000}})"),
                 qml("app.play({kind: 'movie', id: 603, title: 'The Matrix'}, 60)"))),
    (7000, lambda: (check("the smaller copy plays", page() == "PlayerPage" and player.property("position") > 60.5, player.property("position")),
                    check("asked for it at 1 Mbit/s, russian audio", "movie:603:1000.ru:playlist" in state().get("hls", []), state().get("hls")),
                    check("from where you were (60 s: piece 10)", "movie:603:1000.ru:10" in state().get("hls", []), state().get("hls")),
                    shot("29-transcoded"), qml("app.health = Object.assign({}, app.health, {transcode: {}})"), key(Qt.Key_Escape))),
    (1500, lambda: check("back from the smaller copy", page() != "PlayerPage", page())),
    # the screensaver: after the idle time (Control's minutes; 1 s here) your pictures; the first key only closes it
    (800, lambda: (marks.__setitem__("page", page()), qml("app.saverAfter = 1"))),
    (7000, lambda: (check("screensaver after the idle time", remote.property("saver") is True, remote.property("saver")),
                    check("screensaver shows a picture's name", win.findChild(QObject, "screensaver").property("title") in ("The Matrix", "Wanted", "Heat", "Breaking Bad"),
                          win.findChild(QObject, "screensaver").property("title")))),
    (1500, lambda: (shot("30-screensaver"), qml("app.saverAfter = 0"), key(Qt.Key_Escape))),
    (900, lambda: check("a key closes the screensaver and does nothing else",
                        remote.property("saver") is False and page() == marks["page"], (remote.property("saver"), page()))),
    # ---------------------------------------------------------------- v2.0
    (0, lambda: qml("app.home()")),
    (2500, lambda: (check("v2 home: Start now, see when it ends", "Start now, see when it ends" in [r["title"] for r in rows()], [r["title"] for r in rows()]),
                    check("v2 home: New episodes for you", "New episodes for you" in [r["title"] for r in rows()], [r["title"] for r in rows()]),
                    check("v2 home: news line", "downloading" in (win.findChild(QObject, "homeNews").property("text") or ""), win.findChild(QObject, "homeNews").property("text")),
                    shot("40-v2-home"), qml("nav.currentItem.editRow('hide')"))),
    (1200, lambda: (check("v2 edit home: a row hidden, kept on the bridge", len(state()["watch"].get("layout", {}).get("hidden", [])) == 1, state()["watch"].get("layout")),
                    qml("nav.currentItem.editRow('all')"))),
    (1200, lambda: (check("v2 edit home: all rows back", state()["watch"]["layout"]["hidden"] == [], state()["watch"].get("layout")),
                    qml("void app.push('DetailsPage.qml', {kind: 'movie', tmdbId: 603})"))),
    (2500, lambda: (check("v2 details: who at home", "Sam has seen it" in (win.findChild(QObject, "detailsWho").property("text") or ""), win.findChild(QObject, "detailsWho").property("text")),
                    check("v2 details: extras row", "Extras on your server" in page_rows(), page_rows()),
                    shot("41-v2-details"), qml("nav.currentItem.rate()"))),
    (1200, lambda: (check("v2 details: your rating kept", state()["watch"].get("rates", {}).get("movie:603", {}).get("r") == 1, state()["watch"].get("rates")),
                    qml("nav.currentItem.children.length >= 0"), win.findChild(QObject, "detailsMore").setProperty("visible", True), shot("42-v2-more"),
                    win.findChild(QObject, "detailsMore").setProperty("visible", False), qml("void app.push('LivePage.qml')"))),
    (2000, lambda: (check("v2 live: channel groups", win.findChild(QObject, "liveGroups").property("visible") is True, ""),
                    key(Qt.Key_Down, 2), key(Qt.Key_Right))),
    (800, lambda: (check("v2 live: programme card", win.findChild(QObject, "liveCard").property("visible") is True, ""),
                   shot("43-v2-live-card"), key(Qt.Key_Down), key(Qt.Key_Return))),
    (1200, lambda: (check("v2 live: recorded to the server", [r.get("eventId") for r in state().get("recordings", [])] in ([11], [21]), state().get("recordings")),
                    shot("44-v2-live-groups"), qml("void app.push('DownloadsPage.qml')"))),
    (2000, lambda: (check("v2 downloads page", page() == "DownloadsPage" and len(var(cur("downloading")) or []) == 1, var(cur("downloading"))),
                    shot("45-v2-downloads"))),
    (800, lambda: app.quit()),
]


def run(i=0):
    if i >= len(steps):
        return
    delay, fn = steps[i]

    def go():
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            check(f"step {i}", False, repr(e))
        run(i + 1)
    QTimer.singleShot(delay, go)


run()
QTimer.singleShot(200000, app.quit)   # the whole run, every step (was cut short at 90 s)
app.exec()
player.stop()
relay.stop()
report = {"checks": checks, "qmlWarnings": errors}
print(json.dumps(report, indent=1))
sys.exit(0 if checks and all(c["ok"] for c in checks) and len(checks) >= 20 else 1)
