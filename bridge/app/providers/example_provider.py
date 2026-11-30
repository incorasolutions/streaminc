"""TEMPLATE: copy this file to add your own subtitle service.

1. Copy it, e.g. to `my_site.py`, in this same folder (bridge/app/providers/).
2. Fill in `search()` (and `download()` if needed).
3. Register it in `providers/__init__.py`:  CUSTOM_PROVIDERS = [MySiteProvider]
4. Rebuild the bridge:  docker compose up -d --build

`search()` gets a Query (IMDb id, season/episode, title, year, video file name, wanted languages)
and returns a list of Found(url, lang, label). Everything else (zip extraction, Windows-1250 →
UTF-8, Romanian ș/ț fix, caching, sorting by language and by how well the name matches the
video file) is done by the bridge.
"""
from __future__ import annotations

from .base import Found, Provider, Query


class ExampleProvider(Provider):
    name = "Example subtitles"

    async def search(self, q: Query) -> list[Found]:
        # Example for a JSON API that searches by IMDb id:
        r = await self.http.get(
            "https://subtitles.example.com/api/search",
            params={"imdb": q.imdb_id, "season": q.season, "episode": q.episode,
                    "languages": ",".join(q.languages)},
            headers={"Authorization": "Bearer YOUR-API-KEY"},
        )
        if r.status_code != 200:
            return []
        return [
            Found(url=item["download_url"], lang=item["language"], label=item.get("release", ""))
            for item in r.json().get("results", [])
        ]

    # Only needed when a plain GET of `item.url` isn't enough:
    # async def download(self, item: Found) -> bytes:
    #     r = await self.http.post("https://subtitles.example.com/api/download", json={"id": item.extra["id"]})
    #     r.raise_for_status()
    #     return r.content
