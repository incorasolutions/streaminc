"""Watched ✓ and Continue watching, kept per account on the bridge, so the TV, phone and Windows apps agree.

Each app sends what changed (a title marked watched/unwatched, a position saved or removed) with the time it
happened; the newest change wins. Stored in /config/watch/<account>.json (owner = "owner", invited users by id).
Nothing is ever deleted from your media; this is only who-watched-what.

Since v2.0 the same file also keeps, per profile: your own rating (rates: 0 not for me, 1 I like it, 2 love it),
saved moments (moments: seconds you starred in the player) and your Home layout (layout: hidden rows + order).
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
        out = {"marks": dict(d.get("marks") or {}), "progress": dict(d.get("progress") or {})}
        for extra in ("rates", "moments"):
            if d.get(extra):
                out[extra] = dict(d[extra])
        if isinstance(d.get("layout"), dict):
            out["layout"] = d["layout"]
        return out

    def accounts(self, account: str) -> list[str]:
        """This account's profiles that have a file (the main one is the account itself, others are account.pid)."""
        base = re.sub(r"[^A-Za-z0-9_-]", "_", (account or "owner").split(".")[0])[:64]
        try:
            names = os.listdir(self.folder)
        except OSError:
            return []
        return [n[:-5] for n in names if n.endswith(".json") and (n[:-5] == base or n.startswith(base + "_"))]

    def merge(self, account: str, incoming: dict) -> dict:
        """Newest change wins, per title. Returns everything for this account."""
        with self._lock:
            doc = self.get(account)
            for section in ("marks", "progress", "rates", "moments"):
                doc.setdefault(section, {})
                for key, entry in (incoming.get(section) or {}).items():
                    if not isinstance(entry, dict) or not isinstance(key, str) or len(key) > 80:
                        continue
                    at = int(entry.get("at") or 0)
                    if at > int((doc[section].get(key) or {}).get("at") or 0):
                        doc[section][key] = ({"w": bool(entry.get("w")), "at": at} if section == "marks"
                                             else {"r": entry.get("r") if entry.get("r") in (0, 1, 2) else None, "at": at}
                                             if section == "rates"
                                             else {"t": [int(x) for x in (entry.get("t") or []) if isinstance(x, (int, float)) and x >= 0][:50],
                                                   "at": at} if section == "moments"
                                             else {"p": entry.get("p"), "at": at})
            lay = incoming.get("layout")
            if isinstance(lay, dict) and int(lay.get("at") or 0) > int((doc.get("layout") or {}).get("at") or 0):
                clean = lambda v: [str(x)[:40] for x in (v or []) if isinstance(x, str)][:40]
                doc["layout"] = {"hidden": clean(lay.get("hidden")), "order": clean(lay.get("order")), "at": int(lay["at"])}
            for extra in ("rates", "moments"):
                if not doc.get(extra):
                    doc.pop(extra, None)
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
