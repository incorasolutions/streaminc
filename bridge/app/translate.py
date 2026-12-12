"""Subtitles translated on the fly (optional add-on): when a title has no subtitles in your language, the English ones
are translated by a LibreTranslate server - your own (offline, everything stays at home) or an online one with a key.

Only the text of each subtitle line is sent; timings stay as they were. The result is cached next to the subtitle,
so the second time it's instant.
"""
from __future__ import annotations

import os
import re

import httpx

from .config import settings

CUE = re.compile(r"(\d+\s*\n\d\d:\d\d:\d\d[,.]\d{3} --> \d\d:\d\d:\d\d[,.]\d{3}[^\n]*\n)(.*?)(?=\n\s*\n|\Z)", re.S)
BATCH = 60


def enabled() -> bool:
    return bool(settings.translate_url)


async def _batch(http: httpx.AsyncClient, lines: list[str], source: str, target: str) -> list[str]:
    body = {"q": lines, "source": source, "target": target, "format": "text"}
    if settings.translate_key:
        body["api_key"] = settings.translate_key
    r = await http.post(settings.translate_url + "/translate", json=body)
    r.raise_for_status()
    out = r.json().get("translatedText")
    if isinstance(out, str):
        out = [out]
    if not isinstance(out, list) or len(out) != len(lines):
        raise ValueError("the translation server gave an unexpected answer")
    return [str(x) for x in out]


async def srt(text: str, source: str, target: str, cache_path: str | None = None,
              transport: httpx.AsyncBaseTransport | None = None) -> str:
    """The same SRT with every line's text translated (line breaks inside a subtitle are kept)."""
    if cache_path and os.path.isfile(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return f.read()
    cues = list(CUE.finditer(text))
    texts = [m.group(2).replace("\n", " \u2028 ") for m in cues]
    done: list[str] = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0), transport=transport) as http:
        for i in range(0, len(texts), BATCH):
            done += await _batch(http, texts[i:i + BATCH], source, target)
    out = "\n\n".join(m.group(1) + t.replace(" \u2028 ", "\n").replace("\u2028", "\n").strip() for m, t in zip(cues, done)) + "\n"
    if cache_path:
        tmp = cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(out)
        os.replace(tmp, cache_path)
    return out
