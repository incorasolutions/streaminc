"""Everything the screens show, kept on the box (the data partition on streamincOS), so it loads instantly:
  - pictures (posters, backgrounds, photos, covers — the bridge's and the internet's): saved the first time they
    are shown, then loaded from the file; up to 3 GB, the oldest go first;
  - information from the bridge: what rarely changes (cast, ratings, More like this, reviews, people, albums…) is
    used from the box for 3 days; the library, Home's rows and title pages ask the bridge first and fall back to
    the box's copy when the bridge is slow or away;
  - and the whole library is pre-loaded quietly in the background (pictures + details), a little at a time."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time

IMG_LIMIT = 3 * 1024 ** 3
META_MAX_AGE = 3 * 24 * 3600
CACHE_FIRST = ("/api/meta/", "/api/person/", "/api/similar/", "/api/reviews/", "/api/more/company/",
               "/api/music/album/", "/api/music/artist/", "/api/explore/options")
NETWORK_FIRST = ("/api/library", "/api/discover", "/api/series/", "/api/movie/", "/api/music/home",
                 "/api/music/playlist/", "/api/live/channels", "/api/music/discover")
NEVER = ("/status", "/releases", "/existing", "/location", "/next", "/auto", "/grab", "/refresh")


def _name(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()


class Cache:
    def __init__(self, folder: str):
        self.img_dir = os.path.join(folder, "cache", "img")
        self.meta_dir = os.path.join(folder, "cache", "meta")
        os.makedirs(self.img_dir, exist_ok=True)
        os.makedirs(self.meta_dir, exist_ok=True)
        self._warming = False
        self.busy_until = 0.0                 # the screens are loading pictures: background work waits
        self.warm_delay = 60.0                # pre-loading starts a minute after the box starts
        self._queue: list[str] = []
        self._queued: set[str] = set()
        self._qlock = threading.Condition()
        self._fetch = None

    def busy(self, seconds: float = 8.0) -> None:
        self.busy_until = max(self.busy_until, time.time() + seconds)

    def _wait_idle(self) -> None:
        while time.time() < self.busy_until:
            time.sleep(0.5)

    # ---------------------------------------------------------------- copies of pictures the screens fetched directly
    def keep_later(self, key: str, fetch) -> None:
        """An internet picture the screen loads itself (fast, in parallel): a copy is saved in the background, so
        next time it comes from the box. Two workers, kept-open connections, each picture once."""
        with self._qlock:
            if key in self._queued or self.has_img(key):
                return
            self._queued.add(key)
            self._queue.append(key)
            if self._fetch is None:
                self._fetch = fetch
                for _ in range(2):
                    threading.Thread(target=self._keeper, daemon=True).start()
            self._qlock.notify()

    def _keeper(self) -> None:
        while True:
            with self._qlock:
                while not self._queue:
                    self._qlock.wait()
                key = self._queue.pop(0)
            time.sleep(1.0)                   # after the screen got it (from the same server, now kept open)
            try:
                if not self.has_img(key):
                    self.save_img(key, self._fetch(key))
            except Exception:  # noqa: BLE001
                pass

    # ---------------------------------------------------------------- pictures
    def img_file(self, key: str) -> str:
        return os.path.join(self.img_dir, _name(key))

    def has_img(self, key: str) -> bool:
        return os.path.isfile(self.img_file(key))

    def save_img(self, key: str, data: bytes) -> None:
        if not data:
            return
        f = self.img_file(key)
        tmp = f + ".part"
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, f)
        except OSError:
            pass

    def prune(self, limit: int | None = None) -> int:
        """Keep the pictures under the limit (the bridge's Control: TV box picture cache): the oldest (least
        recently saved) go first. Returns how many went."""
        limit = IMG_LIMIT if limit is None else limit
        try:
            files = [os.path.join(self.img_dir, n) for n in os.listdir(self.img_dir) if not n.endswith(".part")]
            stats = sorted(((os.stat(f).st_mtime, os.stat(f).st_size, f) for f in files))
        except OSError:
            return 0
        total, gone = sum(s for _, s, _ in stats), 0
        for _, size, f in stats:
            if total <= limit:
                break
            try:
                os.remove(f)
                total -= size
                gone += 1
            except OSError:
                pass
        return gone

    # ---------------------------------------------------------------- information
    @staticmethod
    def kind(path: str) -> str | None:
        p = path.split("?")[0]
        if any(n in p for n in NEVER):
            return None
        if p.startswith(CACHE_FIRST):
            return "cache"
        if p.startswith(NETWORK_FIRST):
            return "network"
        return None

    def meta_get(self, key: str, max_age: float | None = None):
        f = os.path.join(self.meta_dir, _name(key))
        try:
            if max_age is not None and time.time() - os.path.getmtime(f) > max_age:
                return None
            with open(f, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def meta_put(self, key: str, data) -> None:
        f = os.path.join(self.meta_dir, _name(key))
        try:
            with open(f + ".part", "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(f + ".part", f)
        except (OSError, TypeError, ValueError):
            pass

    # ---------------------------------------------------------------- the library, pre-loaded
    def warm(self, library: dict, fetch_img, fetch_meta, pause: float = 0.15) -> None:
        """In the background, once: every title's poster and background, and its details. fetch_img(key) -> bytes,
        fetch_meta(path) -> saves it. Only what isn't on the box yet; slowly, so the box stays responsive."""
        if self._warming:
            return
        self._warming = True

        def go():
            try:
                time.sleep(self.warm_delay)       # not while Home is loading its own pictures
                items = list(library.get("movies") or []) + list(library.get("series") or [])
                for it in items:
                    for k in ("poster", "fanart"):
                        key = it.get(k)
                        if key and not self.has_img(key):
                            self._wait_idle()      # only while you aren't browsing
                            try:
                                self.save_img(key, fetch_img(key))
                            except Exception:  # noqa: BLE001
                                pass
                            time.sleep(pause)
                    tmdb = it.get("tmdbId")
                    if tmdb:
                        self._wait_idle()
                        path = f"/api/meta/{'tv' if it.get('type') == 'series' else 'movie'}/{tmdb}"
                        try:
                            fetch_meta(path)
                        except Exception:  # noqa: BLE001
                            pass
                        time.sleep(pause)
                self.prune()
            finally:
                self._warming = False
        threading.Thread(target=go, daemon=True).start()
