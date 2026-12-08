"""The activity log: what the bridge and the TV boxes did by themselves (renewals, scans, updates, pairings,
connections…), newest first, in the setup page (Control → Activity). Never anything secret.

Kept in /config/activity.jsonl next to settings.json: the newest 5000 entries (older ones are dropped)."""
from __future__ import annotations

import json
import os
import threading
import time

MAX = 5000
_lock = threading.Lock()
_count: dict[str, int] = {}


def path() -> str:
    from .config import CONFIG_FILE
    return os.path.join(os.path.dirname(CONFIG_FILE) or ".", "activity.jsonl")


def log(source: str, kind: str, text: str, level: str = "info", **extra) -> None:
    """source: "bridge" or a device's name; kind: a short word (certificates, detection, updates…). Never raises."""
    entry = {"at": int(time.time()), "source": str(source)[:60], "kind": str(kind)[:30], "level": level,
             "text": str(text)[:400]}
    entry.update({k: v for k, v in extra.items() if isinstance(v, (str, int, float, bool)) and len(str(v)) < 200})
    p = path()
    try:
        with _lock:
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            if p not in _count:
                try:
                    with open(p, encoding="utf-8") as f:
                        _count[p] = sum(1 for _ in f)
                except OSError:
                    _count[p] = 0
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            _count[p] += 1
            if _count[p] > MAX + MAX // 5:
                with open(p, encoding="utf-8") as f:
                    keep = f.readlines()[-MAX:]
                with open(p + ".tmp", "w", encoding="utf-8") as f:
                    f.writelines(keep)
                os.replace(p + ".tmp", p)
                _count[p] = len(keep)
    except OSError:
        pass
    print(f"[{entry['source']}] {entry['kind']}: {entry['text']}", flush=True)


def recent(limit: int = 300, source: str = "", kind: str = "", level: str = "") -> list[dict]:
    try:
        with _lock, open(path(), encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if (source and e.get("source") != source) or (kind and e.get("kind") != kind) or (level and e.get("level") != level):
            continue
        out.append(e)
        if len(out) >= limit:
            break
    return out


def sources() -> list[str]:
    seen: dict[str, None] = {}
    for e in recent(MAX):
        seen.setdefault(e.get("source", ""), None)
    return list(seen)
