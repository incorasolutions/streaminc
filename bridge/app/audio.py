"""Preferred audio language (e.g. Russian dubbed): read a release's audio languages and rank releases by it.

There is no public database of separate dubbed audio tracks (dubs are copyrighted and only come inside releases),
so the bridge prefers *releases that contain the dub*: from Radarr/Sonarr's own language detection plus the usual
release-name tags (RUS, MVO / DVO / AVO voice-overs, DUB, "Dublaj"…). Nothing is downloaded twice: it only decides
which release Play / Download & play and the episode fetched ahead choose, and marks them in Choose release.
"""
from __future__ import annotations

import re

# code -> (name as Radarr/Sonarr report it, release-name tags)
LANGS: dict[str, tuple[str, tuple[str, ...]]] = {
    "ru": ("Russian", ("rus", "russian", "rusdub", "ru")),
    "uk": ("Ukrainian", ("ukr", "ukrainian", "ua")),
    "ro": ("Romanian", ("rom", "romanian", "ro", "rodub")),
    "en": ("English", ("eng", "english")),
    "de": ("German", ("ger", "german", "deu", "deutsch")),
    "fr": ("French", ("fre", "french", "fra", "vff", "vf", "truefrench")),
    "es": ("Spanish", ("spa", "spanish", "esp", "castellano", "latino")),
    "it": ("Italian", ("ita", "italian")),
    "pt": ("Portuguese", ("por", "portuguese", "dublado")),
    "pl": ("Polish", ("pol", "polish", "pldub", "lektor")),
    "hu": ("Hungarian", ("hun", "hungarian")),
    "tr": ("Turkish", ("tur", "turkish")),
    "cs": ("Czech", ("cze", "czech", "cz")),
    "bg": ("Bulgarian", ("bul", "bulgarian")),
}
NAMES = {code: name for code, (name, _) in LANGS.items()}
# Dubbed / voice-over markers (MVO, DVO, AVO: the Russian multi-, two- and one-voice translations).
_DUB = re.compile(r"(?i)(?<![a-z])(dub|dubbed|dublaj|dublado|doblaje|mvo|dvo|avo|lektor)(?![a-z])")


def _tokens(title: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", (title or "").lower()) if t}


def languages(row: dict) -> list[str]:
    """Audio language codes of a release: what Radarr/Sonarr detected plus the tags in its name."""
    found: list[str] = []
    detected = {n.lower() for n in row.get("languages") or [] if n}
    toks = _tokens(row.get("title") or "")
    for code, (name, tags) in LANGS.items():
        if name.lower() in detected or toks & set(tags):
            found.append(code)
    return found


def dubbed(row: dict) -> bool:
    return bool(_DUB.search(row.get("title") or ""))


def matches(row: dict, code: str | None) -> bool:
    return bool(code) and code in languages(row)


def describe(row: dict) -> dict:
    """Extra fields for the release list: audio languages (names) and whether it's a dub / voice-over."""
    return {"audio": [NAMES[c] for c in languages(row)], "dubbed": dubbed(row)}


def label(code: str | None) -> str:
    return NAMES.get(code or "", "")
