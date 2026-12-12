"""The interface every subtitle service implements. See example_provider.py for a template."""
from __future__ import annotations

from dataclasses import dataclass, field

import httpx


@dataclass
class Query:
    """What the TV is playing."""
    kind: str                  # "movie" or "series"
    imdb_id: str               # "tt0133093"
    season: int | None = None  # series only
    episode: int | None = None
    title: str = ""            # e.g. "The Matrix" (handy for services that search by name)
    year: int | None = None
    filename: str = ""         # name of the video file, e.g. "The.Matrix.1999.1080p.BluRay.x264.mkv"
    size: int = 0              # bytes
    hash: str = ""             # OpenSubtitles fingerprint of the file (16 hex), when the bridge can read it
    languages: list[str] = field(default_factory=list)  # wanted languages, ISO 639-1 ("ro", "en")


@dataclass
class Found:
    """One subtitle a service offers."""
    url: str                   # where to download it (passed back to Provider.download)
    lang: str                  # any code: "ro", "rum", "ron", "Romanian"… (normalised by the bridge)
    label: str = ""            # release / file name shown in the menu
    extra: dict = field(default_factory=dict)  # anything your download() needs later


class Provider:
    """Base class. Implement `search`; override `download` if a plain GET isn't enough
    (login, cookies, POST…). The bridge handles zip files, encodings, caching and sorting."""

    name = "Unnamed provider"

    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def search(self, q: Query) -> list[Found]:
        raise NotImplementedError

    async def download(self, item: Found) -> bytes:
        r = await self.http.get(item.url)
        r.raise_for_status()
        return r.content
