"""Settings of this box: ~/.config/streaminc/settings.json (on streamincOS: the storage partition). Only this user can read it."""
from __future__ import annotations

import json
import os
import threading

_lock = threading.Lock()


def folder() -> str:
    base = os.environ.get("STREAMINC_HOME") or os.path.join(
        os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "streaminc")
    os.makedirs(base, mode=0o700, exist_ok=True)
    return base


class Store:
    """A small JSON dictionary, written atomically (a power cut never leaves a half-written file)."""

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(folder(), "settings.json")
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data: dict = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, **values) -> None:
        with _lock:
            self.data.update(values)
            tmp = self.path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1)
            os.replace(tmp, self.path)

    def file(self, name: str, content: str) -> str:
        """A private file next to the settings (the device key and certificates)."""
        p = os.path.join(os.path.dirname(self.path), name)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        return p
