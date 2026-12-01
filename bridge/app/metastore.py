"""The library's metadata kept on the bridge, the way Emby does it: in a metadata folder on the server, filled once by
a library scan and refreshed every night, so devices get it from the bridge instead of the internet.

  /config/metadata/tmdb/   every TMDB answer (details, cast, ratings, More like this, reviews, people…): used while
                           fresh, and still used when TMDB is slow or away
  /config/metadata/images/ every picture (posters, backgrounds, cast photos, episode stills) from TMDB / TheTVDB:
                           fetched once, then served from the bridge (/img/…) to every device

Devices that ask for it (the header X-Streaminc-Images: bridge, sent by the TV box) get picture addresses on the
bridge; the others keep the internet addresses, as before."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import time

import httpx

from .config import CONFIG_FILE

ROOT = os.environ.get("METADATA_DIR") or os.path.join(os.path.dirname(CONFIG_FILE) or ".", "metadata")
# picture servers whose pictures the bridge keeps: (prefix in the internet address, name on the bridge)
SOURCES = (("https://image.tmdb.org/t/p/", "tmdb"), ("https://artworks.thetvdb.com/", "tvdb"))
_REWRITE = re.compile("|".join(re.escape(p) for p, _ in SOURCES))
_SAFE = re.compile(r"^[A-Za-z0-9_./-]+$")


def to_bridge(text: str) -> str:
    """Picture addresses in a JSON answer → the bridge's own (/img/tmdb/w342/abc.jpg)."""
    return _REWRITE.sub(lambda m: "/img/" + dict(SOURCES)[m.group(0)] + "/", text)


def internet(source: str, rest: str) -> str | None:
    for prefix, name in SOURCES:
        if name == source:
            return prefix + rest
    return None


class Store:
    def __init__(self, root: str = ROOT):
        self.root = root
        self.img = os.path.join(root, "images")
        self.tmdb = os.path.join(root, "tmdb")
        os.makedirs(self.img, exist_ok=True)
        os.makedirs(self.tmdb, exist_ok=True)
        self._client: httpx.AsyncClient | None = None
        self._sem = asyncio.Semaphore(6)
        self._inflight: dict[str, asyncio.Future] = {}
        self.scan = {"running": False, "done": 0, "total": 0, "pictures": 0, "at": 0.0, "error": ""}

    # ---------------------------------------------------------------- TMDB answers
    def _tmdb_file(self, key: str) -> str:
        return os.path.join(self.tmdb, hashlib.sha1(key.encode()).hexdigest() + ".json")

    def tmdb_get(self, key: str) -> tuple[float, object] | None:
        try:
            with open(self._tmdb_file(key), encoding="utf-8") as f:
                d = json.load(f)
            return d["expires"], d["data"]
        except (OSError, ValueError, KeyError):
            return None

    def tmdb_put(self, key: str, expires: float, data) -> None:
        f = self._tmdb_file(key)
        try:
            with open(f + ".part", "w", encoding="utf-8") as fh:
                json.dump({"key": key, "expires": expires, "data": data}, fh)
            os.replace(f + ".part", f)
        except (OSError, TypeError, ValueError):
            pass

    # ---------------------------------------------------------------- pictures
    def image_path(self, source: str, rest: str) -> str | None:
        if internet(source, rest) is None or not _SAFE.match(rest) or ".." in rest:
            return None
        return os.path.join(self.img, source, rest)

    async def image(self, source: str, rest: str) -> str | None:
        """The picture's file on the bridge: fetched once from the internet (the same picture asked twice at once
        is fetched once)."""
        path = self.image_path(source, rest)
        if path is None:
            return None
        if os.path.isfile(path):
            return path
        if path in self._inflight:
            return await self._inflight[path]
        fut = asyncio.get_running_loop().create_future()
        self._inflight[path] = fut
        try:
            if self._client is None:
                self._client = httpx.AsyncClient(timeout=30, follow_redirects=True)
            async with self._sem:
                r = await self._client.get(internet(source, rest))
            if r.status_code != 200 or not r.headers.get("content-type", "image/").startswith("image/"):
                fut.set_result(None)
                return None
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".part", "wb") as fh:
                fh.write(r.content)
            os.replace(path + ".part", path)
            self.scan["pictures"] += 1
            fut.set_result(path)
            return path
        except Exception:  # noqa: BLE001
            if not fut.done():
                fut.set_result(None)
            return None
        finally:
            self._inflight.pop(path, None)

    async def keep_pictures(self, obj) -> int:
        """Every picture address found in an answer (posters, backgrounds, photos, stills): kept on the bridge."""
        text = json.dumps(obj)
        found = set()
        for prefix, name in SOURCES:
            for m in re.finditer(re.escape(prefix) + r'([A-Za-z0-9_./-]+)', text):
                found.add((name, m.group(1)))
        got = await asyncio.gather(*(self.image(n, r) for n, r in found))
        return sum(1 for g in got if g)

    def size(self) -> int:
        total = 0
        for d, _, files in os.walk(self.root):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(d, f))
                except OSError:
                    pass
        return total


store: Store | None = None


def get() -> Store:
    global store
    if store is None:
        store = Store()
    return store
