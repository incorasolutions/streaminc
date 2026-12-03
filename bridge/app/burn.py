"""Watch & burn: watch a movie or one episode straight from a release, without keeping it — not added to the library,
never seeding, and deleted afterwards:
  - Prowlarr2 (your burning indexers) grabs it with its own download client (the bridge's qBittorrent);
  - the bridge finds it there (by its hash, else the newest in the burn category), downloads it in playback order and
    switches seeding off; it plays while it downloads;
  - deleted (torrent and files) as soon as you've watched it (credits / 95%); something stopped halfway is kept 48 h
    after it was last played (to resume), then deleted. A finished download is stopped: it never seeds.
The list of burns is kept in /config/burn.json, so a bridge restart doesn't forget what to delete."""
from __future__ import annotations

import json
import os
import re
import time

from .config import CONFIG_FILE

FILE = os.environ.get("BURN_FILE") or os.path.join(os.path.dirname(CONFIG_FILE) or ".", "burn.json")
KEEP_UNFINISHED = 48 * 3600
WATCHED = 0.95


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def title_matches(title: str, release: str) -> bool:
    """The release is for this title (indexers answer a text search with look-alikes: "Boston Blue" for "The Rookie")."""
    want = _norm(title).replace(" ", "")
    words = _norm(release).split()
    for i in range(len(words)):          # whole words from some point on spell the title ("Marvels.Agents" too)
        got = ""
        for w in words[i:]:
            got += w
            if len(got) >= len(want):
                break
        if got == want:
            return True
    return not want


def magnet_hash(uri: str) -> str | None:
    m = re.search(r"xt=urn:btih:([0-9a-fA-F]{40}|[A-Z2-7a-z]{32})", uri or "")
    if not m:
        return None
    h = m.group(1)
    if len(h) == 32:
        import base64
        h = base64.b32decode(h.upper()).hex()
    return h.lower()


def torrent_hash(data: bytes) -> str | None:
    """The info-hash of a .torrent file (SHA-1 of its bencoded "info" dictionary)."""
    import hashlib

    def end(i: int) -> int:                     # index just past the bencoded value starting at i
        c = data[i:i + 1]
        if c == b"i":
            return data.index(b"e", i) + 1
        if c in (b"l", b"d"):
            i += 1
            while data[i:i + 1] != b"e":
                i = end(i)
            return i + 1
        colon = data.index(b":", i)
        return colon + 1 + int(data[i:colon])
    try:
        if data[:1] != b"d":
            return None
        i = 1
        while data[i:i + 1] != b"e":
            k_end = end(i)
            key = data[data.index(b":", i) + 1:k_end]
            v_end = end(k_end)
            if key == b"info":
                return hashlib.sha1(data[k_end:v_end]).hexdigest()
            i = v_end
    except (ValueError, IndexError):
        return None
    return None


class Burns:
    def __init__(self, path: str = FILE):
        self.path = path
        self.items: dict[str, dict] = {}
        try:
            with open(path, encoding="utf-8") as f:
                self.items = json.load(f)
        except (OSError, ValueError):
            self.items = {}

    def save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path + ".part", "w", encoding="utf-8") as f:
                json.dump(self.items, f, indent=1)
            os.replace(self.path + ".part", self.path)
        except OSError:
            pass

    def start(self, key: str, *, title: str, release: str, info_hash: str | None, season: int | None,
              episode: int | None) -> dict:
        now = time.time()
        it = {"key": key, "title": title, "release": release, "hash": (info_hash or "").lower() or None,
              "season": season, "episode": episode, "started": now, "lastPlayed": now, "state": "grabbing"}
        self.items[key] = it
        self.save()
        return it

    def get(self, key: str) -> dict | None:
        return self.items.get(key)

    def played(self, key: str) -> None:
        it = self.items.get(key)
        if it:
            it["lastPlayed"] = time.time()
            self.save()

    def forget(self, key: str) -> dict | None:
        it = self.items.pop(key, None)
        self.save()
        return it

    def find_torrent(self, it: dict, torrents: list[dict]) -> str | None:
        """Prowlarr2's download client added it: by its hash, else the newest added after the grab whose name
        looks like the release."""
        if it.get("hash"):
            return it["hash"] if any(t.get("hash", "").lower() == it["hash"] for t in torrents) else None
        want = set(_norm(it.get("release", "")).split())
        best, score = None, 0.0
        for t in torrents:
            if float(t.get("added_on") or 0) < it["started"] - 120:
                continue
            got = set(_norm(t.get("name", "")).split())
            s = len(want & got) / max(1, len(want))
            if s > score:
                best, score = t.get("hash", "").lower(), s
        return best if score >= 0.6 else None

    def due(self, now: float | None = None) -> list[str]:
        """Burns to delete now: unfinished ones not played for 48 h."""
        now = now or time.time()
        return [k for k, it in self.items.items() if now - float(it.get("lastPlayed") or it["started"]) > KEEP_UNFINISHED]


MIN_RATE = 250 * 1024            # an indexer whose burns download slower than this (bytes/s) counts as slow


class IndexerStats:
    """How each burning indexer's downloads did (⚡ Fastest races and single picks): tries, wins (fast enough / won
    the race) and the average speed. Indexers that keep being slow are left out of the list."""

    def __init__(self, path: str):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.data: dict[str, dict] = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def record(self, indexer: str, won: bool, rate: float) -> None:
        if not indexer:
            return
        d = self.data.setdefault(indexer, {"tries": 0, "wins": 0, "rate": 0.0})
        d["tries"] += 1
        d["wins"] += 1 if won else 0
        d["rate"] = rate if d["tries"] == 1 else 0.7 * d["rate"] + 0.3 * rate
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path + ".part", "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1)
            os.replace(self.path + ".part", self.path)
        except OSError:
            pass

    def slow(self, indexer: str) -> bool:
        d = self.data.get(indexer or "")
        return bool(d) and d["tries"] >= 3 and d["wins"] == 0 and d["rate"] < MIN_RATE

    def score(self, indexer: str) -> float:
        d = self.data.get(indexer or "") or {"tries": 0, "wins": 0}
        return (d["wins"] + 1) / (d["tries"] + 2)          # unknown indexers: 0.5


def guess_quality(title: str) -> str:
    t = (title or "").lower()
    res = next((r for r in ("2160p", "1080p", "720p", "576p", "480p") if r in t), "")
    src = next((s for s in ("remux", "bluray", "web-dl", "webdl", "webrip", "hdtv", "dvdrip") if s in t), "")
    return " ".join(x for x in (src.upper().replace("WEBDL", "WEB-DL"), res) if x) or "?"
