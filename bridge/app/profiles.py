"""Profiles ("Who's watching?") for each account: owner or invited user, the same on all their devices.

- Each profile has a name, a colour (0–7) and a Kids switch. Kids profiles see only family titles and the kids
  libraries, and can't download or request anything (like Kids invites).
- Each profile has its own Watched ✓ and Continue watching. The first profile ("main") keeps the account's history
  from before profiles existed.
- A PIN (per account, stored hashed) is needed to leave a Kids profile and to add or change profiles.
- Profiles are never deleted: "remove" hides one; its history stays on disk.
Stored in /config/profiles/<account>.json.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

MAIN = "main"
_lock = threading.Lock()


def _safe(account: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", account)[:64] or "owner"


class Profiles:
    def __init__(self, folder: str):
        self.folder = folder
        self._fails: dict[str, list[float]] = {}

    def _path(self, account: str) -> str:
        return os.path.join(self.folder, _safe(account) + ".json")

    def _load(self, account: str, default_name: str = "") -> dict:
        try:
            with open(self._path(account), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        data.setdefault("profiles", [{"id": MAIN, "name": default_name or "Me", "color": 0, "kids": False}])
        data.setdefault("pin", None)
        return data

    def _save(self, account: str, data: dict) -> None:
        os.makedirs(self.folder, exist_ok=True)
        tmp = self._path(account) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, self._path(account))

    # ------------------------------------------------------------------ reading

    def list(self, account: str, default_name: str = "") -> dict:
        d = self._load(account, default_name)
        return {"profiles": [p for p in d["profiles"] if not p.get("hidden")], "pinSet": bool(d["pin"])}

    def get(self, account: str, profile_id: str | None) -> dict:
        """The profile a request is for (unknown or hidden → the main one)."""
        d = self._load(account)
        for p in d["profiles"]:
            if p["id"] == (profile_id or MAIN) and not p.get("hidden"):
                return p
        return next(p for p in d["profiles"] if p["id"] == MAIN)

    # ------------------------------------------------------------------ PIN

    @staticmethod
    def _hash(pin: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 120_000).hex()

    def has_pin(self, account: str) -> bool:
        return bool(self._load(account)["pin"])

    def check_pin(self, account: str, pin: str | None, client: str = "") -> bool:
        """True when no PIN is set, or [pin] is right. At most 5 wrong PINs per account+address in 10 minutes."""
        d = self._load(account)
        if not d["pin"]:
            return True
        key = f"{account}|{client}"
        now = time.time()
        fails = [t for t in self._fails.get(key, []) if now - t < 600]
        if len(fails) >= 5:
            raise PermissionError("Too many wrong PINs. Wait 10 minutes.")
        ok = bool(pin) and hmac.compare_digest(self._hash(str(pin), d["pin"]["salt"]), d["pin"]["hash"])
        if not ok:
            self._fails[key] = fails + [now]
        return ok

    def set_pin(self, account: str, pin: str | None) -> None:
        """New PIN (4–8 digits), or None to remove it."""
        if pin is not None and not re.fullmatch(r"\d{4,8}", str(pin)):
            raise ValueError("The PIN must be 4 to 8 digits")
        with _lock:
            d = self._load(account)
            if pin is None:
                d["pin"] = None
            else:
                salt = secrets.token_hex(16)
                d["pin"] = {"salt": salt, "hash": self._hash(str(pin), salt)}
            self._save(account, d)

    # ------------------------------------------------------------------ changes

    def add(self, account: str, name: str, kids: bool, color: int = 0) -> dict:
        name = (name or "").strip()[:30]
        if not name:
            raise ValueError("Give the profile a name")
        with _lock:
            d = self._load(account)
            if len([p for p in d["profiles"] if not p.get("hidden")]) >= 8:
                raise ValueError("At most 8 profiles")
            p = {"id": secrets.token_hex(4), "name": name, "color": int(color) % 8, "kids": bool(kids)}
            d["profiles"].append(p)
            self._save(account, d)
            return p

    def update(self, account: str, profile_id: str, changes: dict) -> dict:
        with _lock:
            d = self._load(account)
            p = next((x for x in d["profiles"] if x["id"] == profile_id), None)
            if p is None:
                raise KeyError(profile_id)
            if "name" in changes:
                n = str(changes["name"] or "").strip()[:30]
                if not n:
                    raise ValueError("Give the profile a name")
                p["name"] = n
            if "color" in changes:
                p["color"] = int(changes["color"]) % 8
            if "kids" in changes:
                p["kids"] = bool(changes["kids"])
            if "hidden" in changes:
                if profile_id == MAIN and changes["hidden"]:
                    raise ValueError("The first profile can't be removed")
                p["hidden"] = bool(changes["hidden"])   # removed = hidden; its history stays
            self._save(account, d)
            return p

    def import_from(self, source: str, target: str) -> dict:
        """Merging two users: the source's profiles join the target's (a profile with the same name is the same
        person; beyond 8 they join the first profile). Returns {source profile id: target profile id}.
        The source's own file is left as it was."""
        with _lock:
            src = self._load(source)
            dst = self._load(target)
            mapping = {MAIN: MAIN}
            for p in src["profiles"]:
                if p["id"] == MAIN or p.get("hidden"):
                    continue
                same = next((q for q in dst["profiles"] if not q.get("hidden") and q["name"].strip().lower() == p["name"].strip().lower()), None)
                if same is not None:
                    mapping[p["id"]] = same["id"]
                elif len([q for q in dst["profiles"] if not q.get("hidden")]) < 8:
                    pid = p["id"] if all(q["id"] != p["id"] for q in dst["profiles"]) else secrets.token_hex(4)
                    dst["profiles"].append({**{k: v for k, v in p.items() if k != "id"}, "id": pid})
                    mapping[p["id"]] = pid
                else:
                    mapping[p["id"]] = MAIN
            if not dst.get("pin") and src.get("pin"):
                dst["pin"] = src["pin"]
            self._save(target, dst)
            return mapping
