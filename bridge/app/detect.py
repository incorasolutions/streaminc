"""Automatic intro / credits detection (Streaminc's own implementation).

Idea (the same principle Jellyfin's Intro Skipper plugin uses, written from scratch here):
  * Episodes of a season share the same opening theme. Take an audio fingerprint (Chromaprint, via ffmpeg) of the
    first minutes of two neighbouring episodes and find the longest stretch where they sound the same: that's the
    intro, wherever it starts (cold opens of different length are fine).
  * Credits usually share their music too: the same comparison over the last minutes gives where they start.
    When the music differs, a long mostly-black stretch at the end (text on black) is used instead.

Fingerprints come from ffmpeg's Chromaprint muxer when the bridge's ffmpeg has it; any other ffmpeg works too,
with Streaminc's built-in fingerprint (the same framing as Chromaprint, 32 band-energy bits per 0.124 s, numpy only).

Everything is computed from your own files on the server, in the background, at low priority.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field

import numpy as np

log = logging.getLogger("streaminc.detect")

INTRO_WINDOW = 600          # look for the intro in the first 10 minutes …
INTRO_SHARE = 0.35          # … or the first 35 % of a short episode
CREDITS_WINDOW = 300        # look for credits in the last 5 minutes
MOVIE_CREDITS_WINDOW = 900  # a movie's credits: the last 15 minutes
MIN_INTRO, MAX_INTRO = 15.0, 150.0
MIN_CREDITS = 15.0
GOOD_BITS = 3.0             # average differing bits (of 32) that still count as "the same sound"
SMOOTH = 16                 # ≈ 2 s of fingerprint values per smoothing window
MAX_GAP = 16                # tolerate ≈ 2 s of mismatch inside a match (a gag, a sound effect)


_chromaprint: bool | None = None
BUILTIN_ONLY = False        # tests: use the built-in fingerprint even when Chromaprint is there


def available() -> bool:
    """ffmpeg and ffprobe are installed (any build: without Chromaprint the built-in fingerprint is used)."""
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def has_chromaprint() -> bool:
    global _chromaprint
    if _chromaprint is None:
        try:
            out = subprocess.run(["ffmpeg", "-hide_banner", "-muxers"], capture_output=True, text=True,
                                 timeout=20).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        _chromaprint = "chromaprint" in out
    return _chromaprint and not BUILTIN_ONLY


def method() -> str:
    return "chromaprint" if has_chromaprint() else "built-in"


def _nice() -> list[str]:
    return ["nice", "-n", "15"] if shutil.which("nice") else []


def duration(path: str) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=60,
        ).stdout.strip()
        return float(out) if out else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


@dataclass
class Print:
    values: np.ndarray   # uint32 fingerprint values
    start: float         # seconds into the file where the window starts
    step: float          # seconds per value
    good: float = GOOD_BITS  # average differing bits that still count as the same sound
    phases: list = field(default_factory=list)  # the same sound fingerprinted a little later (built-in only)

    def at(self, i: int) -> float:
        return self.start + i * self.step


SR, FRAME, HOP, PHASES = 11025, 4096, 1364, 4   # Chromaprint's framing, 4 sub-phases
BANDS = np.geomspace(300.0, 2000.0, 34)
BUILTIN_GOOD = 4.5


def _builtin_print(path: str, start: float, length: float) -> Print | None:
    """Band-energy fingerprint: bit m says whether band m is louder than band m+1 (log levels, averaged over two
    frames). 32 bits per 0.124 s like Chromaprint, computed at 4 sub-phases 31 ms apart: two files' frames never
    start at the same instant, so the matching uses the phase that lines up best."""
    cmd = _nice() + ["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", path,
                     "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=600).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    pcm = np.frombuffer(out[: len(out) // 2 * 2], dtype="<i2").astype(np.float32)
    fine = HOP // PHASES
    n = 1 + (len(pcm) - FRAME) // fine if len(pcm) >= FRAME else 0
    if n < (SMOOTH * 4 + 2) * PHASES:
        return None
    freqs = np.fft.rfftfreq(FRAME, 1 / SR)
    edges = np.searchsorted(freqs, BANDS)
    window = np.hanning(FRAME).astype(np.float32)
    parts = []
    for c0 in range(0, n, 256):
        c1 = min(n, c0 + 256)
        frames = np.lib.stride_tricks.as_strided(pcm[c0 * fine:], shape=(c1 - c0, FRAME),
                                                 strides=(fine * pcm.itemsize, pcm.itemsize))
        power = np.abs(np.fft.rfft(frames * window, axis=1)) ** 2
        cs = np.concatenate([np.zeros((c1 - c0, 1), np.float64), np.cumsum(power, axis=1)], axis=1)
        parts.append(cs[:, edges[1:]] - cs[:, edges[:-1]])
    energy = np.vstack(parts)                       # n × 33, one row per 31 ms
    # Log levels with a floor at 1/1000 of the frame's loudest band: near-empty bands become equal and give
    # steady bits instead of noise (pure tones, quiet passages).
    level = np.log(energy + energy.max(axis=1, keepdims=True) * 1e-3 + 1.0)
    loud = energy.sum(axis=1)
    rng = np.random.default_rng(abs(hash((path, start))) % (2 ** 32))
    prints = []
    for k in range(PHASES):
        lv, ld = level[k::PHASES], loud[k::PHASES]
        lv = (lv[1:] + lv[:-1]) / 2
        bits = (lv[:, :-1] - lv[:, 1:]) > 0         # frames × 32
        values = (bits.astype(np.uint32) << np.arange(32, dtype=np.uint32)).sum(axis=1, dtype=np.uint64)
        values = values.astype(np.uint32)
        # Silence has no shape: give it noise, so two quiet stretches never count as "the same sound".
        quiet = ld[1:] < 50.0 * FRAME * FRAME       # ≈ -60 dBFS
        if quiet.any():
            values[quiet] = rng.integers(0, 2 ** 32, int(quiet.sum()), dtype=np.uint32)
        prints.append(Print(values, start + (k * fine + FRAME) / SR, HOP / SR, BUILTIN_GOOD))
    first = prints[0]
    first.phases = prints[1:]
    return first


def fingerprint(path: str, start: float, length: float) -> Print | None:
    """Fingerprint of [start, start+length) of the file's audio (Chromaprint, else the built-in one)."""
    if not has_chromaprint():
        return _builtin_print(path, start, length)
    cmd = _nice() + ["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", path,
                     "-vn", "-sn", "-dn", "-ac", "1", "-f", "chromaprint", "-fp_format", "raw", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=600).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    values = np.frombuffer(out[: len(out) // 4 * 4], dtype="<u4")
    if len(values) < SMOOTH * 4:
        return None
    return Print(values, start, length / len(values))


def _longest_run(good: np.ndarray, max_gap: int) -> tuple[int, int] | None:
    """Longest index range [a, b) where good is True, allowing gaps of up to max_gap False values."""
    idx = np.flatnonzero(good)
    if len(idx) == 0:
        return None
    breaks = np.flatnonzero(np.diff(idx) > max_gap + 1)
    starts = idx[np.r_[0, breaks + 1]]
    ends = idx[np.r_[breaks, len(idx) - 1]] + 1
    k = int(np.argmax(ends - starts))
    return int(starts[k]), int(ends[k])


def shared(a: Print, b: Print, min_s: float, max_s: float) -> tuple[float, float, float, float] | None:
    """Longest stretch of identical sound in both windows: (a_start, a_end, b_start, b_end) in seconds.
    With sub-phases (built-in fingerprint), b's phase that lines up best with a wins."""
    best = None
    for bp in [b] + list(b.phases):
        r = _shared(a, bp, min_s, max_s)
        if r and (best is None or r[1] - r[0] > best[1] - best[0]):
            best = r
    return best


def _shared(a: Print, b: Print, min_s: float, max_s: float) -> tuple[float, float, float, float] | None:
    va, vb = a.values, b.values
    n, m = len(va), len(vb)
    min_items = int(min_s / a.step)
    kernel = np.ones(SMOOTH) / SMOOTH
    best = None
    for shift in range(-(m - min_items), n - min_items):  # a[i] ↔ b[i - shift]
        i0, i1 = max(0, shift), min(n, m + shift)
        if i1 - i0 < min_items:
            continue
        bits = np.bitwise_count(va[i0:i1] ^ vb[i0 - shift:i1 - shift])
        if bits.mean() > 12:  # nothing alike anywhere at this alignment
            continue
        smooth = np.convolve(bits, kernel, mode="same")
        good = smooth <= a.good
        if not good.any():
            continue
        r = _longest_run(good, MAX_GAP)
        if r and (best is None or r[1] - r[0] > best[0]):
            r0, r1 = r
            best = (r1 - r0, i0 + r0, i0 + r1, i0 + r0 - shift, i0 + r1 - shift)
    if best is None:
        return None
    _, a0, a1, b0, b1 = best
    sa0, sa1, sb0, sb1 = a.at(a0), a.at(a1), b.at(b0), b.at(b1)
    if not (min_s <= sa1 - sa0):
        return None
    if sa1 - sa0 > max_s:  # longer than any intro (e.g. a re-used scene): not an intro
        return None
    return sa0, sa1, sb0, sb1


def black_credits(path: str, dur: float, window: float = CREDITS_WINDOW, keyframes: bool = False) -> float | None:
    """Start of a long mostly-black stretch running to the end (credits rolling over black)."""
    start = max(0.0, dur - window)
    fast = ["-skip_frame", "nokey"] if keyframes else []   # a long window: keyframes only (seconds apart, plenty)
    cmd = _nice() + ["ffmpeg", "-v", "info", "-hide_banner", *fast, "-ss", f"{start:.2f}", "-i", path, "-an", "-sn", "-dn",
                     "-vf", "fps=2,scale=320:-2,blackdetect=d=0.5:pic_th=0.80:pix_th=0.12", "-f", "null", "-"]
    try:
        err = subprocess.run(cmd, capture_output=True, text=True, timeout=600).stderr
    except (OSError, subprocess.SubprocessError):
        return None
    spans = [(start + float(a), start + float(b)) for a, b in
             re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    if not spans:
        return None
    # Walk back from the end while the black stretches cover most of the time.
    end = spans[-1][1]
    if dur - end > 15:  # the last black stretch isn't near the end: not credits
        return None
    first, covered = spans[-1][0], spans[-1][1] - spans[-1][0]
    for s0, s1 in reversed(spans[:-1]):
        if (covered + (s1 - s0)) / (end - s0) < 0.7:
            break
        first, covered = s0, covered + (s1 - s0)
    return first if end - first >= 20 else None


# --------------------------------------------------------------------------- one season

def analyze_season(paths: list[str], refs: list[str] | None = None) -> dict[str, dict]:
    """paths: the season's episode files in episode order; refs: episodes of the neighbouring seasons, only compared
    against (a season with a single episode, or whose episodes don't match each other, still gets found).
    Returns {path: {introStartMs, introEndMs, creditsMs}}."""
    eps = []
    for p in list(paths) + [r for r in refs or [] if r not in paths]:
        d = duration(p)
        if not d or d < 120:
            continue
        # First 35 % of the episode, but at least 4 minutes (at most 60 % of a very short one), at most 10 minutes.
        iw = min(INTRO_WINDOW, max(d * INTRO_SHARE, min(240.0, d * 0.6)))
        cw = min(CREDITS_WINDOW, d * 0.25)
        eps.append({"path": p, "dur": d, "intro": fingerprint(p, 0, iw), "end": fingerprint(p, d - cw, cw)})
    own = [e for e in eps if e["path"] in paths]
    others = [e for e in eps if e["path"] not in paths]
    out: dict[str, dict] = {p["path"]: {} for p in own}
    for i, e in enumerate(own):
        neighbours = [own[j] for j in (i + 1, i - 1, i + 2, i - 2) if 0 <= j < len(own)] + others
        intro = credits = None
        for o in neighbours:
            if intro is None and e["intro"] is not None and o["intro"] is not None:
                r = shared(e["intro"], o["intro"], MIN_INTRO, MAX_INTRO)
                if r:
                    intro = (r[0], r[1])
            if credits is None and e["end"] is not None and o["end"] is not None:
                r = shared(e["end"], o["end"], MIN_CREDITS, CREDITS_WINDOW)
                if r and e["dur"] - r[0] >= MIN_CREDITS:
                    credits = r[0]
            if intro is not None and credits is not None:
                break
        if credits is None:
            credits = black_credits(e["path"], e["dur"])
        rec = out[e["path"]]
        if intro:
            rec["introStartMs"], rec["introEndMs"] = int(intro[0] * 1000), int(intro[1] * 1000)
        if credits:
            rec["creditsMs"] = int(credits * 1000)
    return out


# --------------------------------------------------------------------------- results on disk

class Store:
    """Results in /config/detections.json, keyed by file path; a changed file size means a new file."""

    def __init__(self, path: str):
        self.path = path
        self.data: dict = {}
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("files", {})
        self.data.setdefault("seasons", {})

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)

    def get(self, path: str | None) -> dict | None:
        if not path:
            return None
        rec = self.data["files"].get(path)
        try:
            if rec and rec.get("size") == os.path.getsize(path):
                return rec
        except OSError:
            return None
        return None

    def put(self, path: str, rec: dict) -> None:
        try:
            size = os.path.getsize(path)
        except OSError:
            return
        self.data["files"][path] = {**rec, "size": size, "at": int(time.time())}

    def season_signature(self, key: str) -> str | None:
        return self.data["seasons"].get(key)

    def mark_season(self, key: str, signature: str) -> None:
        self.data["seasons"][key] = signature


def analyze_movie(path: str) -> dict:
    """A movie has no sibling to compare with: the credits are the long dark stretch at the end."""
    d = duration(path)
    if not d or d < 600:
        return {}
    credits = black_credits(path, d, MOVIE_CREDITS_WINDOW, keyframes=True)
    return {"creditsMs": int(credits * 1000)} if credits else {}
