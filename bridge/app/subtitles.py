"""Subtitles from Stremio subtitle add-ons (OpenSubtitles v3 by default, plus any you add).

Every add-on speaks the same protocol:
    GET {base}/subtitles/{movie|series}/{imdbId[:season:episode]}[/filename=...].json
    -> {"subtitles": [{"id", "url", "lang", ...}]}

The bridge downloads the chosen file, unzips it if needed, converts it to UTF-8 SRT
(Romanian subtitles are often Windows-1250) and caches it in /config/subtitles.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import time
import zipfile
from urllib.parse import quote

import httpx

from .config import CONFIG_FILE, settings
from .providers import Found, Provider, Query, addon_bases, all_providers  # noqa: F401

DEFAULT_ADDONS = "https://opensubtitles-v3.strem.io/manifest.json"

# Add-ons use ISO 639-2 (rum, eng, pob…), 639-1 (ro, en) or names. Normalise to 639-1.
LANG = {
    "rum": "ro", "ron": "ro", "ro": "ro", "romanian": "ro",
    "eng": "en", "en": "en", "english": "en",
    "fre": "fr", "fra": "fr", "fr": "fr", "ger": "de", "deu": "de", "de": "de",
    "spa": "es", "spn": "es", "es": "es", "ita": "it", "it": "it", "por": "pt", "pt": "pt",
    "pob": "pt-BR", "pb": "pt-BR", "hun": "hu", "hu": "hu", "pol": "pl", "pl": "pl",
    "cze": "cs", "ces": "cs", "cs": "cs", "slo": "sk", "slk": "sk", "sk": "sk", "bul": "bg", "bg": "bg",
    "gre": "el", "ell": "el", "el": "el", "tur": "tr", "tr": "tr", "rus": "ru", "ru": "ru",
    "ukr": "uk", "uk": "uk", "dut": "nl", "nld": "nl", "nl": "nl", "swe": "sv", "sv": "sv",
    "dan": "da", "da": "da", "fin": "fi", "fi": "fi", "nor": "no", "no": "no", "hrv": "hr", "hr": "hr",
    "scc": "sr", "srp": "sr", "sr": "sr", "slv": "sl", "sl": "sl", "heb": "he", "he": "he",
    "ara": "ar", "ar": "ar", "chi": "zh", "zho": "zh", "zh": "zh", "jpn": "ja", "ja": "ja",
    "kor": "ko", "ko": "ko",
}
NAMES = {
    "ro": "Română", "en": "English", "fr": "Français", "de": "Deutsch", "es": "Español", "it": "Italiano",
    "pt": "Português", "pt-BR": "Português (BR)", "hu": "Magyar", "pl": "Polski", "cs": "Čeština",
    "sk": "Slovenčina", "bg": "Български", "el": "Ελληνικά", "tr": "Türkçe", "ru": "Русский",
    "uk": "Українська", "nl": "Nederlands", "sv": "Svenska", "da": "Dansk", "fi": "Suomi", "no": "Norsk",
    "hr": "Hrvatski", "sr": "Srpski", "sl": "Slovenščina", "he": "עברית", "ar": "العربية", "zh": "中文",
    "ja": "日本語", "ko": "한국어",
}
# Central-European languages usually come in Windows-1250 when not UTF-8.
CP1250 = {"ro", "hu", "pl", "cs", "sk", "hr", "sl", "sr"}

_http = httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": "Streaminc/1.0"})
_names: dict[str, str] = {}
_results: dict[str, dict] = {}  # subtitle id -> {url, lang}
_list_cache: dict[str, tuple[float, list]] = {}


def file_hash(path: str) -> str:
    """OpenSubtitles' fingerprint of a video file: size + the 64-bit sums of its first and last 64 KB (16 hex).
    Subtitles found with it were made for this exact file, so they're in sync."""
    import struct
    try:
        size = os.path.getsize(path)
        if size < 131072:
            return ""
        h = size
        with open(path, "rb") as f:
            for where in (0, size - 65536):
                f.seek(where)
                for (v,) in struct.iter_unpack("<Q", f.read(65536)):
                    h = (h + v) & 0xFFFFFFFFFFFFFFFF
        return f"{h:016x}"
    except OSError:
        return ""


def norm_lang(code: str) -> str:
    c = (code or "").strip().lower()
    return LANG.get(c, c[:2] if len(c) >= 2 else c)


def _similarity(a: str, b: str) -> float:
    ta = set(re.findall(r"[a-z0-9]+", a.lower()))
    tb = set(re.findall(r"[a-z0-9]+", b.lower()))
    return len(ta & tb) / max(1, len(ta | tb))


# Services in the order they're listed (and picked automatically) within a language: the Romanian sites first (Subs.ro
# is the official, best-synced one), then OpenSubtitles, then any other (Stremio add-ons…).
PREFERRED = ["subs.ro", "titrari.ro", "regielive", "subtitrari-noi.ro", "opensubtitles"]


def provider_rank(name: str) -> int:
    n = (name or "").lower()
    return next((i for i, p in enumerate(PREFERRED) if p in n), len(PREFERRED))


async def search(q: Query) -> list[dict]:
    """Ask every subtitle service in parallel; return a merged list: by wanted language, then grouped by service
    (PREFERRED order), then by how well the subtitle name matches the video file. "group" names the section."""
    key = f"{q.kind}/{q.imdb_id}/{q.season}/{q.episode}/{q.filename}"
    hit = _list_cache.get(key)
    if hit and hit[0] > time.time():
        items = hit[1]
    else:
        providers = all_providers(_http)

        async def one(p: Provider) -> list[tuple[Provider, Found]]:
            try:
                return [(p, f) for f in await p.search(q)]
            except Exception:  # noqa: BLE001 - one broken service must not hide the others
                return []

        found = await asyncio.gather(*(one(p) for p in providers))
        items = []
        seen = set()
        for p, f in (x for group in found for x in group):
            if not f.url or f.url in seen:
                continue
            seen.add(f.url)
            sid = hashlib.sha1(f.url.encode()).hexdigest()[:16]
            lang = norm_lang(f.lang)
            _results[sid] = {"provider": p, "found": f, "lang": lang, "url": f.url,
                             "season": q.season, "episode": q.episode,
                             "title": q.title, "year": q.year, "filename": q.filename}
            score = _similarity(f.label, q.filename) if q.filename else 0.0
            items.append({
                "id": sid, "provider": p.name, "lang": lang, "langName": NAMES.get(lang, lang),
                "label": f.label, "score": score,
                # "file": made for this exact file (fingerprint) or the very same release name -> in sync;
                # "title": found by the title only, may need Subtitle sync
                "match": "file" if (f.extra or {}).get("hash") or score >= 0.8 else "title",
            })
        _list_cache[key] = (time.time() + 3600, items)

    order = {lng: i for i, lng in enumerate(q.languages)}
    out = [{**it, "limited": is_limited(it["provider"]), "group": f"{it['langName']} · {it['provider']}"} for it in items]
    return sorted(out, key=lambda s: (order.get(s["lang"], 99), s["limited"], provider_rank(s["provider"]),
                                      s["provider"].lower(), -s["score"]))


def _cache_dir() -> str:
    d = os.path.join(os.path.dirname(CONFIG_FILE) or ".", "subtitles")
    os.makedirs(d, exist_ok=True)
    return d


# ----------------------------------------------------------------- the subtitle each title uses (kept locally)

def _saved_file() -> str:
    return os.path.join(_cache_dir(), "saved.json")


def _saved_all() -> dict:
    try:
        with open(_saved_file(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def is_downloaded(sid: str) -> bool:
    d = _cache_dir()
    return os.path.isfile(os.path.join(d, sid + ".srt")) or os.path.isfile(os.path.join(d, sid + ".ass"))


def saved(key: str) -> dict | None:
    """The subtitle chosen for this title (key "movie:603" / "episode:1234"), if its file is still here."""
    s = _saved_all().get(key)
    if not s or (not s.get("off") and not is_downloaded(s.get("id", ""))):
        return None
    return s


def save(key: str, choice: dict) -> dict:
    """Remember the subtitle (id, language, sync offset) or "off" for a title. Small JSON next to the files."""
    keep = {k: choice[k] for k in ("id", "lang", "langName", "provider", "label", "offset", "off") if k in choice}
    keep["savedAt"] = int(time.time())
    if not keep.get("off") and not is_downloaded(str(keep.get("id", ""))):
        raise KeyError(keep.get("id"))
    data = _saved_all()
    data[key] = keep
    tmp = _saved_file() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, _saved_file())
    return keep


def decode(data: bytes, lang: str) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    return data.decode("cp1250" if lang in CP1250 else "cp1252", "replace")


def _fix_romanian(text: str) -> str:
    # Old cedilla forms -> correct comma-below letters (render properly on modern fonts).
    return text.translate(str.maketrans("şŞţŢ", "șȘțȚ"))


SUB_EXT = (".srt", ".ass", ".ssa", ".vtt", ".sub")


def _archive_files(data: bytes) -> list[tuple[str, bytes]]:
    """Subtitle files inside a zip / rar / 7z archive."""
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return [(n, z.read(n)) for n in z.namelist() if n.lower().endswith(SUB_EXT)]
    # RAR (v4/v5), 7z… via bsdtar (libarchive). It never writes outside the temp folder.
    import shutil
    import subprocess
    import tempfile
    if not shutil.which("bsdtar"):
        raise ValueError("this subtitle is a RAR/7z archive and bsdtar is not installed (rebuild the bridge image)")
    with tempfile.TemporaryDirectory() as tmp:
        arc = os.path.join(tmp, "archive")
        with open(arc, "wb") as f:
            f.write(data)
        out = os.path.join(tmp, "out")
        os.mkdir(out)
        subprocess.run(["bsdtar", "-xf", arc, "-C", out], check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        files = []
        for root, _, names in os.walk(out):
            for n in names:
                if n.lower().endswith(SUB_EXT):
                    with open(os.path.join(root, n), "rb") as f:
                        files.append((os.path.relpath(os.path.join(root, n), out), f.read()))
        return files


def _pick_from_archive(data: bytes, season: int | None = None, episode: int | None = None,
                       title: str = "", year: int | None = None, filename: str = "") -> tuple[bytes, str]:
    files = _archive_files(data)
    if not files:
        raise ValueError("archive has no subtitle file")
    if season is not None and episode is not None:
        ep = re.compile(rf"s0*{season}[ ._-]*e0*{episode}(?!\d)|(?<!\d)0*{season}x0*{episode}(?!\d)"
                        rf"|(?:ep|episod(?:ul)?|e)[ ._-]*0*{episode}(?!\d)", re.I)
        matching = [f for f in files if ep.search(os.path.basename(f[0]))]
        if matching:
            files = matching
        elif len(files) > 1:
            raise ValueError(f"this archive has no subtitle for S{season:02d}E{episode:02d}")
    def score(f: tuple[str, bytes]) -> float:
        name = os.path.basename(f[0])
        sc = 0.0
        if year and str(year) in name:
            sc += 2
        other_years = [y for y in re.findall(r"(?<!\d)(19\d\d|20\d\d)(?!\d)", name) if str(year) != y]
        if year and other_years:
            sc -= 2                       # e.g. a sequel inside a "complete collection" pack
        if title:
            sc += _similarity(name, title)
        if filename:
            sc += 2 * _similarity(name, filename)
        if name.lower().endswith(".srt"):
            sc += 0.5
        return sc

    files.sort(key=lambda f: (-score(f), -len(f[1])))
    return files[0][1], files[0][0]


def _pick_from_zip(data: bytes) -> tuple[bytes, str]:
    return _pick_from_archive(data)


_MICRODVD = re.compile(r"^\{(\d+)\}\{(\d*)\}(.*)$")


def _microdvd_to_srt(text: str, fps: float = 23.976) -> str:
    """'{100}{290}Line one|Line two' (frame numbers) -> SubRip. A first line '{1}{1}25' gives the FPS."""
    lines = [ln for ln in text.split("\n") if ln.strip()]
    first = _MICRODVD.match(lines[0]) if lines else None
    if first and first.group(1) in ("0", "1") and re.fullmatch(r"\d+(\.\d+)?", first.group(3).strip()):
        fps = float(first.group(3)) or fps
        lines = lines[1:]

    def ts(frame: int) -> str:
        ms = int(frame / fps * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    out, n = [], 0
    for ln in lines:
        m = _MICRODVD.match(ln.strip())
        if not m:
            continue
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else start + int(fps * 3)
        body = re.sub(r"\{[^}]*\}", "", m.group(3)).replace("|", "\n").strip()
        if not body:
            continue
        n += 1
        out.append(f"{n}\n{ts(start)} --> {ts(end)}\n{body}")
    return "\n\n".join(out) + "\n"


def to_srt(text: str) -> str:
    """Make SubRip tolerant: normalise newlines, and convert WebVTT / MicroDVD to SRT."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    if _MICRODVD.match(text.lstrip().split("\n", 1)[0]):
        return _microdvd_to_srt(text.lstrip())
    if text.lstrip().startswith("WEBVTT"):
        body = text.split("\n", 1)[1] if "\n" in text else ""
        blocks = [b for b in body.strip().split("\n\n") if "-->" in b]
        out = []
        for i, b in enumerate(blocks, 1):
            lines = [ln for ln in b.split("\n") if ln.strip()]
            ti = next(j for j, ln in enumerate(lines) if "-->" in ln)
            t = re.sub(r"(\d+:\d+)\.(\d+)", r"\1,\2", lines[ti])
            t = re.sub(r"(^|\s)(\d\d:\d\d,\d+)", r"\g<1>00:\2", t).split(" align")[0].split(" position")[0]
            out.append(f"{i}\n{t}\n" + "\n".join(lines[ti + 1:]))
        return "\n\n".join(out) + "\n"
    return text


class SubtitleError(Exception):
    """Download failed; the message is shown on the TV as-is."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


# provider name -> monotonic time until which it is considered rate-limited
_limited: dict[str, float] = {}
LIMIT_SECONDS = 3600


def is_limited(provider_name: str) -> bool:
    return _limited.get(provider_name, 0) > time.monotonic()


def _explain(provider: str, status: int) -> str:
    if status in (402, 429):
        return (f"{provider}: daily download limit reached for your internet connection (HTTP {status}). "
                f"It resets within 24 h. Pick another subtitle or another service meanwhile.")
    if status in (401, 403):
        return f"{provider} refused the download (HTTP {status}). Check its API key / account on the setup page."
    if status == 404:
        return f"{provider} no longer has this subtitle (HTTP 404). Pick another one."
    return f"{provider} failed to deliver this subtitle (HTTP {status}). Pick another one."


async def fetch(sid: str) -> tuple[str, str]:
    """Return (text, mime) for a subtitle id from a previous search."""
    path_srt = os.path.join(_cache_dir(), sid + ".srt")
    path_ass = os.path.join(_cache_dir(), sid + ".ass")
    for p, mime in ((path_srt, "application/x-subrip"), (path_ass, "text/x-ssa")):
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return f.read(), mime
    meta = _results.get(sid)
    if not meta:
        raise KeyError(sid)
    provider = meta["provider"]
    try:
        data = await provider.download(meta["found"])
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code in (402, 429):
            _limited[provider.name] = time.monotonic() + LIMIT_SECONDS
        raise SubtitleError(_explain(provider.name, code), 502) from e
    except httpx.HTTPError as e:
        raise SubtitleError(f"{provider.name} could not be reached ({type(e).__name__}). Try again.") from e
    if not data or data.lstrip()[:1] in (b"<", b"{"):
        # An HTML error page or JSON error instead of a subtitle file.
        raise SubtitleError(f"{provider.name} returned an error page instead of a subtitle. Pick another one.")
    name = meta["url"]
    if data[:2] == b"PK" or data[:4] == b"Rar!" or data[:6] == b"7z\xbc\xaf\x27\x1c":
        try:
            data, name = _pick_from_archive(data, meta.get("season"), meta.get("episode"),
                                            meta.get("title") or "", meta.get("year"), meta.get("filename") or "")
        except ValueError as e:
            raise SubtitleError(f"{provider.name}: {e}.") from e
    text = decode(data, meta["lang"])
    if meta["lang"] == "ro":
        text = _fix_romanian(text)
    is_ass = name.lower().endswith((".ass", ".ssa")) or text.lstrip().startswith("[Script Info]")
    if is_ass:
        out, mime, path = text, "text/x-ssa", path_ass
    else:
        out, mime, path = to_srt(text), "application/x-subrip", path_srt
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(out)
    except OSError:
        pass
    return out, mime


_TS = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})")


def shift_srt(text: str, offset_ms: int) -> str:
    """Move every SRT timestamp by offset_ms (never below zero)."""
    def sub(m: re.Match) -> str:
        h, mi, se, ms = (int(x) for x in m.groups())
        t = max(0, ((h * 60 + mi) * 60 + se) * 1000 + ms + offset_ms)
        return f"{t // 3600000:02d}:{t // 60000 % 60:02d}:{t // 1000 % 60:02d},{t % 1000:03d}"
    return _TS.sub(sub, text)
