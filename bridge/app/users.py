"""Users & invites (optional add-on).

Without any users the bridge works exactly as before: one bridge key (or none) with full access.
The owner can invite people from the setup page. An invite is a short code (and a link for phones). Whoever
redeems it gets their own key, with the access the invite gave:

- kind "standard" or "kids". Kids see only the kids libraries, and family titles in search and discover.
- canRequest: may download or request movies, series and music.
- liveTv / music: may use those add-ons, when they are set up.
- expires: access ends on that date (optional).

One person = one user, with one invite code of their own (v0.39+): every device that uses the code joins that same
user, so profiles, Continue watching and Watched are shared on all their devices. The code keeps working for new
devices until the owner makes a new one (the old one then stops). Each device gets its own key.
Users created twice by mistake can be merged: devices and history move to the user that stays.

Nobody is ever deleted. A user can be revoked (their keys stop working) and restored later; a merged user is only
hidden. Kept in /config/users.json, next to settings.json.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time

# No 0/O, 1/I/L: easy to read on a TV and to type with a remote.
_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
KINDS = ("standard", "kids")


def _code() -> str:
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    return raw[:4] + "-" + raw[4:]


def normalize_code(code: str) -> str:
    c = "".join(ch for ch in (code or "").upper() if ch.isalnum())
    return c[:4] + "-" + c[4:] if len(c) == 8 else c


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Users:
    """users.json: {"users": [...], "invites": [...]}. Keys are stored only as hashes."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._data = {"users": [], "invites": []}
        self._seen_dirty = False
        self._seen_saved = 0.0
        self.load()

    # ----------------------------------------------------------------- storage

    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                self._data = {"users": list(d.get("users") or []), "invites": list(d.get("invites") or [])}
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)
        os.replace(tmp, self.path)

    @property
    def enabled(self) -> bool:
        return bool(self._data["users"] or self._data["invites"])

    # ----------------------------------------------------------------- users

    @staticmethod
    def public(u: dict) -> dict:
        out = {k: v for k, v in u.items() if k not in ("keyHash", "keys")}
        devs = [{"device": k.get("device") or "", "added": k.get("added")} for k in u.get("keys") or []]
        if u.get("keyHash"):
            devs.insert(0, {"device": u.get("firstDevice") or u.get("device") or "", "added": u.get("created")})
        out["devices"] = devs
        return out

    @staticmethod
    def _hashes(u: dict) -> list[str]:
        return [h for h in [u.get("keyHash", "")] + [k.get("hash", "") for k in u.get("keys") or []] if h]

    def get(self, user_id: str) -> dict | None:
        return next((u for u in self._data["users"] if u["id"] == user_id), None)

    def list(self) -> list[dict]:
        now = time.time()
        out = []
        for u in self._data["users"]:
            code = next((i["code"] for i in self._data["invites"] if i.get("user") == u["id"] and self._usable(i, now)), None)
            out.append({**self.public(u), "expired": bool(u.get("expires") and u["expires"] < now), "code": code})
        return out

    def by_key(self, key: str) -> dict | None:
        """The active user with this key (None: unknown, revoked or expired)."""
        if not key:
            return None
        h = _hash(key)
        for u in self._data["users"]:
            if any(hmac.compare_digest(x, h) for x in self._hashes(u)):
                if u.get("revoked") or u.get("mergedInto") or (u.get("expires") and u["expires"] < time.time()):
                    return None
                return u
        return None

    def touch(self, u: dict, device: str = "") -> None:
        """Remember when a user was last seen (written at most every 5 minutes)."""
        now = time.time()
        if now - (u.get("lastSeen") or 0) < 60:
            return
        u["lastSeen"] = int(now)
        if device:
            u["agent"] = device[:60]          # the app's user agent; the device names come from joining
        self._seen_dirty = True
        if now - self._seen_saved > 300:
            with self._lock:
                try:
                    self._save()
                    self._seen_dirty, self._seen_saved = False, now
                except OSError:
                    pass

    def update(self, user_id: str, changes: dict) -> dict:
        """Change access (kind, canRequest, liveTv, music, expires, name) or revoke / restore. Never deletes."""
        with self._lock:
            u = next((x for x in self._data["users"] if x["id"] == user_id), None)
            if u is None:
                raise KeyError(user_id)
            for k in ("name", "kind", "canRequest", "liveTv", "music", "expires", "revoked"):
                if k in changes:
                    v = changes[k]
                    if k == "kind" and v not in KINDS:
                        raise ValueError("kind must be standard or kids")
                    if k == "name":
                        v = str(v or "").strip()[:40] or u["name"]
                    if k == "expires":
                        v = int(v) if v else None
                    if k in ("canRequest", "liveTv", "music", "revoked"):
                        v = bool(v)
                    u[k] = v
            self._save()
            return self.public(u)

    # ----------------------------------------------------------------- invites

    def invites(self) -> list[dict]:
        now = time.time()
        return [{**i, "active": self._usable(i, now)} for i in self._data["invites"]]

    def _usable(self, i: dict, now: float) -> bool:
        if i.get("cancelled"):
            return False
        if i.get("user"):        # a user's own code: as long as the user is active
            u = self.get(i["user"])
            return bool(u) and not u.get("revoked") and not u.get("mergedInto") and not (u.get("expires") and u["expires"] < now)
        return i.get("validUntil", 0) > now and i.get("usesLeft", 0) > 0

    def create_invite(self, name: str = "", kind: str = "standard", can_request: bool | None = None,
                      live_tv: bool = True, music: bool = True, valid_days: float = 7, uses: int = 1,
                      access_days: float | None = None) -> dict:
        if kind not in KINDS:
            raise ValueError("kind must be standard or kids")
        inv = {
            "code": _code(),
            "name": str(name or "").strip()[:40],
            "kind": kind,
            "canRequest": (kind != "kids") if can_request is None else bool(can_request),
            "liveTv": bool(live_tv),
            "music": bool(music),
            "created": int(time.time()),
            "validUntil": int(time.time() + max(0.04, min(float(valid_days or 7), 365)) * 86400),
            "usesLeft": max(1, min(int(uses or 1), 50)),
            "accessDays": float(access_days) if access_days else None,
            "usedBy": [],
        }
        with self._lock:
            codes = {i["code"] for i in self._data["invites"]}
            while inv["code"] in codes:
                inv["code"] = _code()
            self._data["invites"].append(inv)
            self._save()
        return inv

    def cancel_invite(self, code: str) -> dict:
        with self._lock:
            inv = next((i for i in self._data["invites"] if i["code"] == normalize_code(code)), None)
            if inv is None:
                raise KeyError(code)
            inv["cancelled"] = True
            self._save()
            return inv

    def peek(self, code: str) -> dict | None:
        inv = next((i for i in self._data["invites"] if i["code"] == normalize_code(code)), None)
        return inv if inv and self._usable(inv, time.time()) else None

    def redeem(self, code: str, name: str = "", device: str = "") -> tuple[dict, str] | None:
        """Use an invite: a new user with their own key. (user, key) or None when the code isn't valid."""
        now = time.time()
        with self._lock:
            inv = next((i for i in self._data["invites"] if i["code"] == normalize_code(code)), None)
            if inv is None or not self._usable(inv, now):
                return None
            key = secrets.token_urlsafe(24)
            if inv.get("user"):      # one more device for this person: same user, same profiles and history
                u = self.get(inv["user"])
                if u.get("keyHash") and not u.get("firstDevice"):
                    u["firstDevice"] = u.get("device") or ""
                u.setdefault("keys", []).append({"hash": _hash(key), "device": device[:60], "added": int(now)})
                u["lastSeen"] = int(now)
                u["device"] = device[:60]
                inv.setdefault("usedBy", []).append(u["id"])
                inv["usedBy"] = inv["usedBy"][-200:]
                self._save()
                return self.public(u), key
            uid = secrets.token_hex(6)
            label = str(name or "").strip()[:40] or inv.get("name") or f"Guest {len(self._data['users']) + 1}"
            u = {
                "id": uid, "name": label, "kind": inv["kind"], "canRequest": inv["canRequest"],
                "liveTv": inv["liveTv"], "music": inv["music"],
                "expires": int(now + inv["accessDays"] * 86400) if inv.get("accessDays") else None,
                "created": int(now), "lastSeen": int(now), "device": device[:60], "invite": inv["code"],
                "revoked": False, "keyHash": _hash(key),
            }
            self._data["users"].append(u)
            inv["usesLeft"] -= 1
            inv["usedBy"].append(uid)
            self._save()
            return self.public(u), key

    # ----------------------------------------------------------------- one user, one code, many devices

    def _new_code(self) -> str:
        codes = {i["code"] for i in self._data["invites"]}
        c = _code()
        while c in codes:
            c = _code()
        return c

    def create_user(self, name: str, kind: str = "standard", can_request: bool | None = None, live_tv: bool = True,
                    music: bool = True, access_days: float | None = None) -> tuple[dict, str]:
        """A person, and their invite code (for all their devices). (user, code)."""
        name = str(name or "").strip()[:40]
        if not name:
            raise ValueError("Give the user a name (e.g. Ana)")
        if kind not in KINDS:
            raise ValueError("kind must be standard or kids")
        now = time.time()
        with self._lock:
            same = next((u for u in self._data["users"] if not u.get("mergedInto") and u["name"].strip().lower() == name.lower()), None)
            if same is not None:
                raise ValueError(f"There is already a user called {same['name']}: use their invite code to add a device")
            u = {"id": secrets.token_hex(6), "name": name, "kind": kind,
                 "canRequest": (kind != "kids") if can_request is None else bool(can_request),
                 "liveTv": bool(live_tv), "music": bool(music),
                 "expires": int(now + float(access_days) * 86400) if access_days else None,
                 "created": int(now), "lastSeen": None, "device": "", "revoked": False, "keys": []}
            self._data["users"].append(u)
            code = self._new_code()
            self._data["invites"].append({"code": code, "user": u["id"], "name": name, "kind": kind, "created": int(now), "usedBy": []})
            u["invite"] = code
            self._save()
            return self.public(u), code

    def new_code(self, user_id: str) -> str:
        """A fresh invite code for this user (for their next devices); the old code stops working.
        Devices already in keep working."""
        with self._lock:
            u = self.get(user_id)
            if u is None or u.get("mergedInto"):
                raise KeyError(user_id)
            for i in self._data["invites"]:
                if i.get("user") == user_id and not i.get("cancelled"):
                    i["cancelled"] = True
            code = self._new_code()
            self._data["invites"].append({"code": code, "user": user_id, "name": u["name"], "kind": u["kind"],
                                          "created": int(time.time()), "usedBy": []})
            u["invite"] = code
            self._save()
            return code

    def merge(self, source_id: str, target_id: str) -> dict:
        """The same person twice: the source's devices (keys) move to the target, the source is hidden (kept, with
        mergedInto) and its code stops. The data (history, profiles) is merged by the bridge."""
        if source_id == target_id:
            raise ValueError("Choose another user")
        with self._lock:
            src, dst = self.get(source_id), self.get(target_id)
            if src is None or dst is None or src.get("mergedInto") or dst.get("mergedInto"):
                raise KeyError(source_id if src is None else target_id)
            moved = []
            if src.get("keyHash"):
                moved.append({"hash": src["keyHash"], "device": src.get("firstDevice") or src.get("device") or "",
                              "added": src.get("created")})
            moved += src.get("keys") or []
            dst.setdefault("keys", []).extend(moved)
            src["movedKeys"] = len(moved)
            src["keyHash"] = ""
            src["keys"] = []
            src["mergedInto"] = target_id
            src["mergedAt"] = int(time.time())
            dst["lastSeen"] = max(dst.get("lastSeen") or 0, src.get("lastSeen") or 0) or None
            for i in self._data["invites"]:
                if i.get("user") == source_id and not i.get("cancelled"):
                    i["cancelled"] = True
            self._save()
            return self.public(dst)
