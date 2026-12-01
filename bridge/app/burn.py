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


def guess_quality(title: str) -> str:
    t = (title or "").lower()
    res = next((r for r in ("2160p", "1080p", "720p", "576p", "480p") if r in t), "")
    src = next((s for s in ("remux", "bluray", "web-dl", "webdl", "webrip", "hdtv", "dvdrip") if s in t), "")
    return " ".join(x for x in (src.upper().replace("WEBDL", "WEB-DL"), res) if x) or "?"
