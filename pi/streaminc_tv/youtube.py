"""The YouTube page: search YouTube with yt-dlp (no account, no API key) and play a video with mpv (extplayer's
playYoutube). The same up-to-date yt-dlp as the trailers; nothing of the trailers is changed."""
from __future__ import annotations

import json
import shutil
import subprocess

from . import ytdlp


def command(folder: str) -> list[str] | None:
    own = ytdlp.usable(folder)
    if own:
        return [own]
    system = shutil.which("yt-dlp")
    return [system] if system else None


def duration(seconds) -> str:
    try:
        s = int(float(seconds))
    except (TypeError, ValueError):
        return ""
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def views(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    for div, unit in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= div:
            v = n / div
            return f"{v:.1f}".rstrip("0").rstrip(".") + unit + " views"
    return f"{n} views"


def parse(data: dict) -> list[dict]:
    """yt-dlp's flat search answer → videos (channels, playlists and live streams' leftovers left out)."""
    out = []
    for e in (data or {}).get("entries") or []:
        vid = e.get("id") or ""
        if len(vid) != 11 or (e.get("ie_key") not in (None, "Youtube")):
            continue
        live = e.get("live_status") in ("is_live", "is_upcoming")
        if e.get("live_status") == "is_upcoming":
            continue
        out.append({"id": vid, "title": e.get("title") or "", "channel": e.get("channel") or e.get("uploader") or "",
                    "duration": "LIVE" if live else duration(e.get("duration")), "views": views(e.get("view_count")),
                    "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                    "url": f"https://www.youtube.com/watch?v={vid}"})
    return out


def search(query: str, folder: str, limit: int = 30, run=subprocess.run) -> list[dict]:
    query = (query or "").strip()
    if not query:
        return []
    cmd = command(folder)
    if not cmd:
        raise RuntimeError("yt-dlp isn't installed on the box")
    r = run(cmd + ["--flat-playlist", "-J", "--no-warnings", "--ignore-config", f"ytsearch{limit}:{query}"],
            capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        msg = (r.stderr or "").strip().splitlines()
        raise RuntimeError("YouTube search failed" + (f": {msg[-1][:160]}" if msg else ""))
    return parse(json.loads(r.stdout or "{}"))
