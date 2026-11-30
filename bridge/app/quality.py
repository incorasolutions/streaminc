"""Download quality limit (setup page): e.g. only 720p–1080p releases, for every source and every way a download
starts (release lists in the apps, Play / Download & play, the next episode fetched ahead of time)."""
from __future__ import annotations

import re

# setting value -> (lowest, highest) vertical resolution, and how it reads
RANGES = {
    "720-1080": (720, 1080, "720p–1080p"),
    "max1080": (0, 1080, "up to 1080p"),
    "1080": (1080, 1080, "1080p only"),
    "720": (720, 720, "720p only"),
    "any": (0, 100_000, "any quality"),
}
DEFAULT = "720-1080"

_RES = [
    (re.compile(r"(2160p|\b4k\b|\buhd\b)", re.I), 2160),
    (re.compile(r"1080[pi]", re.I), 1080),
    (re.compile(r"720p", re.I), 720),
    (re.compile(r"(576p|480p|\bdvd|\bsdtv|\bxvid|\bdvdrip)", re.I), 480),
]


def resolution(quality: str | None, title: str | None = None) -> int | None:
    """Vertical resolution from Radarr/Sonarr's quality name (e.g. "WEBDL-1080p", "Bluray-2160p", "DVD"),
    or else from the release title. None when it can't be told."""
    for text in (quality or "", title or ""):
        for rx, res in _RES:
            if rx.search(text):
                return res
    return None


def bounds(setting: str | None) -> tuple[int, int, str]:
    return RANGES.get((setting or DEFAULT).strip().lower(), RANGES[DEFAULT])


def limited(setting: str | None) -> bool:
    lo, hi, _ = bounds(setting)
    return (lo, hi) != (0, 100_000)


def allowed(row: dict, setting: str | None) -> bool:
    """Is this release within the limit? Unknown resolution counts as outside (when a limit is set)."""
    if not limited(setting):
        return True
    lo, hi, _ = bounds(setting)
    res = resolution(row.get("quality"), row.get("title"))
    return res is not None and lo <= res <= hi


def label(setting: str | None) -> str:
    return bounds(setting)[2]


def filter_rows(rows: list[dict], setting: str | None) -> tuple[list[dict], int]:
    keep = [r for r in rows if allowed(r, setting)]
    return keep, len(rows) - len(keep)


def pick(rows: list[dict], setting: str | None, season_pack: bool = False, prefer=None) -> dict | None:
    """The release to download automatically: within the limit, with your preferred audio language when there is one
    ([prefer]), matching your Radarr/Sonarr profile first
    ("approved"), torrents with the most seeders (they start streaming fastest), then the highest resolution.
    Season packs first when a whole season was asked for."""
    keep, _ = filter_rows(rows, setting)
    keep = [r for r in keep if (r.get("seeders") or 0) > 0 or r.get("protocol") != "torrent"]
    if not keep:
        return None
    return sorted(keep, key=lambda r: (
        not (season_pack and r.get("fullSeason")),
        not (prefer(r) if prefer else True),                         # your audio language (e.g. Russian dub) first
        not r.get("approved"),
        r.get("protocol") != "torrent",
        (r.get("seeders") or 0) < 10,                               # well seeded first (starts fast)
        -(resolution(r.get("quality"), r.get("title")) or 0),       # then the best picture within the limit
        -(r.get("seeders") or 0),
    ))[0]
