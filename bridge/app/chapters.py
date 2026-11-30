"""Chapter markers inside video files, used for "Skip intro" and to time "Up next" at the credits.

Reads Matroska (.mkv) chapters directly (no ffmpeg needed): only the small header parts of the file are read,
so it also works on a file that is still downloading (as long as its start, where chapters live, is there).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

SEGMENT = 0x18538067
SEEKHEAD = 0x114D9B74
SEEK, SEEK_ID, SEEK_POS = 0x4DBB, 0x53AB, 0x53AC
CHAPTERS = 0x1043A770
EDITION = 0x45B9
EDITION_DEFAULT = 0x45DB
ATOM = 0xB6
TIME_START, TIME_END, HIDDEN = 0x91, 0x92, 0x98
DISPLAY, STRING = 0x80, 0x85
CLUSTER = 0x1F43B675
CHAPTERS_ID_BYTES = bytes.fromhex("1043A770")

# Chapter-name rules. Written for Streaminc, following the behaviour the Intro Skipper project documents
# (https://github.com/intro-skipper/intro-skipper): "Opening Credits" is an intro, "Opening Night", "Photo Op",
# "Happy Ending" and "Ed Gein" are not; a title followed by "End" ("Intro End") marks an end, not a start.
_PREFIX = r"(?:^[\s0-9.♪#-]*|[/+,;:|]\s*)"
_NOT_END = r"(?![\s:]+end\b)"
_STOP = r"\s*(?:$|[:(/–—-]|\s[-–—]\s)"
INTRO = re.compile(
    _PREFIX + r"(?:(?:intro|introduction)(?:\s+start)?|"
    r"(?:op[0-9]*|opening|abertura|apertura|générique|vorspann|オープニング|(?:main\s+)?titles?)"
    r"(?:\s+(?:theme|song|music|credits|titles?|sequences?|start))?)" + _NOT_END + _STOP,
    re.I,
)
CREDITS = re.compile(
    _PREFIX + r"(?:(?:the\s+)?credits?|(?:mixed\s+)?(?:ed[0-9]*(?:v[0-9]+)?|ending)|outro|closing|cast\s+list|abspann|"
    r"encerramento|generique\s+de\s+fin|générique\s+de\s+fin|エンディング)"
    r"(?:\s+(?:theme|song|music|start))?" + _NOT_END + r"\s*(?:$|:|[–—-]\s|\s[–—-]\s)"
    r"|(?:^|[^a-z])(?:end|ending|closing|early|final)\s+(?:credits?|titles?)(?![a-z])" + _NOT_END,
    re.I,
)
RECAP = re.compile(
    r"(?:^|[-–—|:.()\[\]])\s*(?:recap(?![a-z])" + _NOT_END +
    r"|(?:summary|previously|previous\s+episode|earlier|last\s+(?:time|week|episode|season)|catch[ -]?up|"
    r"(?:the\s+)?(?:story|road)\s+so\s+far|rezumat|anterior|bisher)" + _NOT_END + r"\s*(?:$|[-–—|:.()\[\]…]|\s+on\b))"
    r"|(?:^|\s)previously,?\s+(?:on|in)(?![a-z])",
    re.I,
)


@dataclass
class Chapter:
    start_ms: int
    end_ms: int | None
    title: str


class _Reader:
    def __init__(self, f, size: int):
        self.f, self.size = f, size

    def vint(self, keep_marker: bool) -> tuple[int, int]:
        """Returns (value, length). Size -1 = unknown."""
        b = self.f.read(1)
        if not b:
            raise EOFError
        first = b[0]
        length = 1
        mask = 0x80
        while length <= 8 and not first & mask:
            mask >>= 1
            length += 1
        if length > 8:
            raise ValueError("bad EBML length")
        rest = self.f.read(length - 1)
        if len(rest) != length - 1:
            raise EOFError
        value = first if keep_marker else first & (mask - 1)
        for x in rest:
            value = (value << 8) | x
        if not keep_marker and value == (1 << (7 * length)) - 1:
            value = -1
        return value, length

    def header(self) -> tuple[int, int, int]:
        """(element id, data size, data start offset)."""
        eid, _ = self.vint(True)
        size, _ = self.vint(False)
        return eid, size, self.f.tell()

    def children(self, end: int):
        while self.f.tell() < end:
            eid, size, start = self.header()
            if size < 0:
                raise ValueError("unknown size inside a master element")
            yield eid, size, start
            self.f.seek(start + size)

    def uint(self, size: int) -> int:
        v = 0
        for x in self.f.read(size):
            v = (v << 8) | x
        return v


def _atoms(r: _Reader, end: int, out: list[Chapter]) -> None:
    for eid, size, start in r.children(end):
        if eid != ATOM:
            continue
        ts, te, hidden, title = 0, None, False, ""
        for cid, csize, cstart in r.children(start + size):
            if cid == TIME_START:
                ts = r.uint(csize)
            elif cid == TIME_END:
                te = r.uint(csize)
            elif cid == HIDDEN:
                hidden = r.uint(csize) == 1
            elif cid == DISPLAY and not title:
                for did, dsize, _ in r.children(cstart + csize):
                    if did == STRING:
                        title = r.f.read(dsize).decode("utf-8", "replace").strip("\x00 ")
                        break
        if not hidden:
            out.append(Chapter(ts // 1_000_000, te // 1_000_000 if te is not None else None, title))


def _chapters_at(r: _Reader, pos: int) -> list[Chapter]:
    r.f.seek(pos)
    eid, size, start = r.header()
    if eid != CHAPTERS or size < 0:
        return []
    editions: list[tuple[bool, list[Chapter]]] = []
    for cid, csize, cstart in r.children(start + size):
        if cid != EDITION:
            continue
        default = False
        r.f.seek(cstart)
        for did, dsize, _ in r.children(cstart + csize):
            if did == EDITION_DEFAULT:
                default = r.uint(dsize) == 1
        atoms: list[Chapter] = []
        r.f.seek(cstart)
        _atoms(r, cstart + csize, atoms)
        editions.append((default, atoms))
    if not editions:
        return []
    chosen = next((a for d, a in editions if d and a), None) or next((a for _, a in editions if a), [])
    return sorted(chosen, key=lambda c: c.start_ms)


def read_mkv_chapters(path: str) -> list[Chapter]:
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        r = _Reader(f, size)
        eid, _, _ = r.header()
        if eid != 0x1A45DFA3:  # not Matroska / WebM
            return []
        f.seek(0)
        eid, hsize, hstart = r.header()
        f.seek(hstart + hsize)
        eid, ssize, seg_start = r.header()
        if eid != SEGMENT:
            return []
        seg_end = size if ssize < 0 else min(size, seg_start + ssize)
        chapters_pos = None
        for _ in range(64):  # top-level elements before the video data
            if f.tell() >= seg_end:
                break
            epos = f.tell()
            eid, esize, estart = r.header()
            if eid == CHAPTERS:
                return _chapters_at(r, epos)
            if eid == SEEKHEAD and esize > 0:
                for sid, sz, st in r.children(estart + esize):
                    if sid != SEEK:
                        continue
                    target, pos = b"", None
                    for kid, ksz, _ in r.children(st + sz):
                        if kid == SEEK_ID:
                            target = f.read(ksz)
                        elif kid == SEEK_POS:
                            pos = r.uint(ksz)
                    if target == CHAPTERS_ID_BYTES and pos is not None:
                        chapters_pos = seg_start + pos
            if eid == CLUSTER or esize < 0:
                break
            f.seek(estart + esize)
        if chapters_pos is not None and chapters_pos < size:
            return _chapters_at(r, chapters_pos)
    return []


_cache: dict[tuple[str, int], list[Chapter]] = {}


def chapters(path: str | None) -> list[Chapter]:
    """Chapters of a video file; [] when there are none or the file can't be read (yet)."""
    if not path or not os.path.isfile(path):
        return []
    key = (path, os.path.getsize(path))
    if key in _cache:
        return _cache[key]
    try:
        found = read_mkv_chapters(path) if path.lower().endswith((".mkv", ".webm")) else []
    except (OSError, EOFError, ValueError, IndexError):
        found = []
    if found or len(_cache) < 500:
        _cache[key] = found
    return found


def segments(chs: list[Chapter], duration_ms: int | None = None) -> dict:
    """Intro / recap ranges and the credits start, from chapter names."""
    out: dict = {"intro": None, "recap": None, "creditsMs": None}

    def end_of(i: int, c: Chapter) -> int | None:
        return c.end_ms or (chs[i + 1].start_ms if i + 1 < len(chs) else None)

    for i, c in enumerate(chs):
        title = (c.title or "").strip()
        end = end_of(i, c)
        if out["intro"] is None and INTRO.search(title) and end and end > c.start_ms:
            out["intro"] = {"startMs": c.start_ms, "endMs": end, "source": "chapters"}
        elif out["recap"] is None and out["intro"] is None and RECAP.search(title) and end and end > c.start_ms:
            out["recap"] = {"startMs": c.start_ms, "endMs": end, "source": "chapters"}
    intro_end = out["intro"]["endMs"] if out["intro"] else 0
    # Credits: the first credits chapter after the intro (a post-credits scene may follow; Up next can be cancelled).
    for c in chs:
        if c.start_ms > max(intro_end, 0) and c.start_ms > 0 and CREDITS.search((c.title or "").strip()):
            out["creditsMs"] = c.start_ms
            break
    return out
