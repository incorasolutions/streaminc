"""Pictures and information kept on the box: what is asked of the bridge, what comes from the box, the size limit,
and the library pre-loaded in the background."""
import os
import time

from streaminc_tv.backend import Backend
from streaminc_tv.bridge import BridgeError
from streaminc_tv.cache import Cache


def test_which_information_is_kept():
    assert Cache.kind("/api/meta/movie/603") == "cache" and Cache.kind("/api/person/6384") == "cache"
    assert Cache.kind("/api/library") == "network" and Cache.kind("/api/series/81189") == "network"
    for p in ("/api/movie/603/status", "/api/episode/1/releases", "/api/watch", "/api/health", "/api/episode/1/next"):
        assert Cache.kind(p) is None, p                       # live state: always from the bridge


def test_meta_kept_for_three_days_and_pictures_trimmed(tmp_path):
    c = Cache(str(tmp_path))
    c.meta_put("main /api/meta/movie/1", {"a": 1})
    assert c.meta_get("main /api/meta/movie/1", 3600) == {"a": 1}
    f = os.path.join(c.meta_dir, os.listdir(c.meta_dir)[0])
    old = time.time() - 4 * 24 * 3600
    os.utime(f, (old, old))
    assert c.meta_get("main /api/meta/movie/1", 3 * 24 * 3600) is None and c.meta_get("main /api/meta/movie/1") == {"a": 1}
    for i in range(5):
        c.save_img(f"/img/{i}.png", b"x" * 1000)
        os.utime(c.img_file(f"/img/{i}.png"), (i, i))     # 0 is the oldest
    assert c.prune(limit=2500) == 3 and c.has_img("/img/4.png") and not c.has_img("/img/0.png")


class FakeBridge:
    profile = "main"
    def __init__(self):
        self.calls, self.down = [], False
    def call(self, method, path, json=None, params=None, timeout=None):
        self.calls.append(path)
        if self.down:
            raise BridgeError("The bridge didn't answer")
        if path == "/api/library":
            return {"movies": [{"tmdbId": 1, "poster": "/p1", "fanart": "/f1"}], "series": [{"tmdbId": 2, "type": "series", "poster": "/p2"}]}
        return {"path": path}
    store = type("S", (), {"get": staticmethod(lambda k, d=None: None)})()


def wait(reply_holder):
    for _ in range(100):
        if reply_holder:
            return reply_holder[0]
        from PySide6.QtCore import QCoreApplication
        QCoreApplication.processEvents()
        time.sleep(0.02)
    raise AssertionError("no answer")


def test_backend_uses_the_box_then_the_bridge(tmp_path):
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.instance() or QCoreApplication([])
    br = FakeBridge()
    imgs = []
    br.fetch_image = lambda key: imgs.append(key) or b"img"
    be = Backend(br, "box")
    be.cache = br.cache = Cache(str(tmp_path))
    be.cache.warm_delay = 0

    def get(path):
        got = []
        be.request("GET", path, "").finished.connect(lambda ok, payload: got.append((ok, payload)))
        return wait(got)

    assert get("/api/meta/movie/1")[0] and get("/api/meta/movie/1")[0]
    assert br.calls.count("/api/meta/movie/1") == 1            # the second time: from the box, no bridge call
    assert get("/api/library")[0]
    for _ in range(100):                                        # the library pre-loads in the background
        if be.cache.has_img("/p2") and be.cache.meta_get("main /api/meta/tv/2"):
            break
        time.sleep(0.05)
    assert be.cache.has_img("/p1") and be.cache.has_img("/f1") and be.cache.has_img("/p2")
    assert be.cache.meta_get("main /api/meta/tv/2") == {"path": "/api/meta/tv/2"}
    br.down = True                                              # the bridge away: the box's copy, not an error
    ok, payload = get("/api/library")
    assert ok and '"movies"' in payload
    ok, _ = get("/api/movie/1/status")
    assert not ok                                               # live state isn't faked from the box


def test_internet_pictures_load_directly_and_a_copy_follows(tmp_path):
    """The screen fetches an internet picture itself (fast, as before); the box keeps a copy for next time."""
    from streaminc_tv.bridge import Bridge
    from streaminc_tv.store import Store
    import streaminc_tv.store as st
    os.environ["STREAMINC_HOME"] = str(tmp_path / "home")
    b = Bridge(Store())
    b.cache = Cache(str(tmp_path))
    got = []
    b.fetch_image = lambda key: got.append(key) or b"img"
    url = "https://image.tmdb.org/t/p/w500/x.jpg"
    assert b.asset(url) == url                                  # first time: straight from the internet
    for _ in range(60):
        if b.cache.has_img(url):
            break
        time.sleep(0.05)
    assert b.cache.has_img(url) and got == [url]
    assert b.asset(url).startswith("file://")                   # next time: from the box
    assert b.cache.busy_until > time.time()                     # the screens are busy: pre-loading waits
