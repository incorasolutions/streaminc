"""Watched ✓ and Continue watching, kept per account on the bridge, so the TV, phone and Windows apps agree.

Each app sends what changed (a title marked watched/unwatched, a position saved or removed) with the time it
happened; the newest change wins. Stored in /config/watch/<account>.json (owner = "owner", invited users by id).
Nothing is ever deleted from your media; this is only who-watched-what.
"""
from __future__ import annotations

import json
import os
import re
import threading


class WatchStore:
    def __init__(self, folder: str):
        self.folder = folder
        self._lock = threading.Lock()

    def _file(self, account: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", account or "owner")[:64]
        return os.path.join(self.folder, f"{safe}.json")

    def get(self, account: str) -> dict:
        try:
            with open(self._file(account), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        return {"marks": dict(d.get("marks") or {}), "progress": dict(d.get("progress") or {})}

    def merge(self, account: str, incoming: dict) -> dict:
        """Newest change wins, per title. Returns everything for this account."""
        with self._lock:
            doc = self.get(account)
            for section in ("marks", "progress"):
                for key, entry in (incoming.get(section) or {}).items():
                    if not isinstance(entry, dict) or not isinstance(key, str) or len(key) > 80:
                        continue
                    at = int(entry.get("at") or 0)
                    if at > int((doc[section].get(key) or {}).get("at") or 0):
                        doc[section][key] = ({"w": bool(entry.get("w")), "at": at} if section == "marks"
                                             else {"p": entry.get("p"), "at": at})
            # Keep the file small: Continue watching never needs more than the newest 200 titles.
            if len(doc["progress"]) > 200:
                newest = sorted(doc["progress"].items(), key=lambda kv: -int(kv[1].get("at") or 0))[:200]
                doc["progress"] = dict(newest)
            os.makedirs(self.folder, exist_ok=True)
            tmp = self._file(account) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f)
            os.replace(tmp, self._file(account))
            return doc
