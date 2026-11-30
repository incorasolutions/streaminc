"""Serve video files over HTTP with Range support.

Two kinds of sources:
  * a finished file (imported into the Radarr/Sonarr library, or a completed torrent)
  * a file that is still downloading in qBittorrent. Here we never hand out a byte
    before qBittorrent reports the piece containing it as downloaded, so the player
    simply buffers instead of reading zeros.

Nothing in this module writes, moves or deletes files.
"""
from __future__ import annotations

import asyncio
from collections import deque
import mimetypes
import os
import re
import time
from dataclasses import dataclass
from typing import AsyncIterator

from fastapi import HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from .config import settings
from .qbit import QbitClient

VIDEO_EXT = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts", ".webm", ".wmv", ".mpg", ".mpeg"}
CHUNK = 512 * 1024

mimetypes.add_type("video/x-matroska", ".mkv")
mimetypes.add_type("video/mp2t", ".ts")
mimetypes.add_type("video/mp2t", ".m2ts")
mimetypes.add_type("video/webm", ".webm")


@dataclass
class TorrentPart:
    hash: str
    file_index: int
    file_offset: int  # byte offset of this file inside the torrent's concatenated data
    piece_size: int


@dataclass
class Source:
    candidates: list[str]  # local paths to try, in order
    size: int
    name: str
    torrent: TorrentPart | None = None

    @property
    def mime(self) -> str:
        base = self.name[:-4] if self.name.endswith(".!qB") else self.name
        return mimetypes.guess_type(base)[0] or "application/octet-stream"

    def existing_path(self) -> str | None:
        for p in self.candidates:
            if os.path.isfile(p):
                return p
        return None


def is_video(name: str) -> bool:
    n = name[:-4] if name.endswith(".!qB") else name
    return os.path.splitext(n)[1].lower() in VIDEO_EXT and "sample" not in os.path.basename(n).lower()


def episode_pattern(season: int, episode: int) -> re.Pattern:
    return re.compile(
        rf"(?:s0*{season}[ ._-]*e0*{episode}(?!\d))|(?:(?<!\d){season}x0*{episode}(?!\d))",
        re.IGNORECASE,
    )


def real_file(local: str, movie: bool) -> str:
    """Radarr/Sonarr sometimes list a release's *sample* (e.g. "Movie (2008) 720p-sample.mkv", about a minute long)
    as the file. Use the real video next to it: the one with the same name without "sample" or, for a movie,
    the largest video in its folder. Nothing on disk is changed."""
    base = os.path.basename(local)
    if "sample" not in base.lower():
        return local
    folder = os.path.dirname(local)
    folders = [folder]
    if os.path.basename(folder).lower() == "sample":   # Release/Sample/xyz-sample.mkv
        folders.append(os.path.dirname(folder))
    stem = os.path.splitext(base)[0]
    clean = re.sub(r"(?i)(?:[ ._-]*\bsample\b[ ._-]*)", " ", stem).strip(" ._-").lower()
    try:
        own = os.path.getsize(local)
    except OSError:
        own = 0
    found: list[tuple[str, int]] = []
    for d in folders:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            p = os.path.join(d, n)
            if is_video(n) and os.path.isfile(p):
                try:
                    found.append((p, os.path.getsize(p)))
                except OSError:
                    pass
    bigger = [(p, sz) for p, sz in found if sz > own]
    same = [(p, sz) for p, sz in bigger
            if re.sub(r"[ ._-]+", " ", os.path.splitext(os.path.basename(p))[0]).strip().lower()
            == re.sub(r"[ ._-]+", " ", clean).strip()]
    if same:
        return max(same, key=lambda x: x[1])[0]
    if movie and bigger:
        return max(bigger, key=lambda x: x[1])[0]
    return local


def library_source(remote_path: str, size: int, movie: bool = True) -> Source:
    local = settings.map_path(remote_path)
    real = real_file(local, movie)
    if real != local:
        try:
            size = os.path.getsize(real)   # the recorded size was the sample's
        except OSError:
            size = 0
    return Source(candidates=[real], size=size, name=os.path.basename(real))


async def torrent_source(
    qbit: QbitClient, hash_: str, season: int | None = None, episode: int | None = None
) -> Source | None:
    """Pick the right video file inside a torrent and work out where it lives on disk."""
    t = await qbit.torrent(hash_)
    if not t:
        return None
    files = await qbit.files(hash_)
    if not files:
        return None  # metadata not downloaded yet
    props = await qbit.properties(hash_)
    piece_size = int(props.get("piece_size") or 0)

    for i, f in enumerate(files):
        f.setdefault("index", i)
    files.sort(key=lambda f: f["index"])
    offset = 0
    for f in files:
        f["_offset"] = offset
        offset += int(f["size"])

    videos = [f for f in files if is_video(f["name"]) and f.get("priority", 1) != 0]
    if season is not None and episode is not None:
        pat = episode_pattern(season, episode)
        matching = [f for f in videos if pat.search(os.path.basename(f["name"]))]
        if matching:
            videos = matching
        elif len(videos) > 1:
            return None  # season pack without this episode
    if not videos:
        return None
    chosen = max(videos, key=lambda f: int(f["size"]))

    name = chosen["name"]
    content_path = t.get("content_path") or ""
    roots = []
    if content_path:
        if len(files) == 1:
            roots.append(("__file__", content_path))
        roots.append(("dir", os.path.dirname(content_path.rstrip("/"))))
        roots.append(("dir", content_path))
    for key in ("save_path", "download_path"):
        if t.get(key):
            roots.append(("dir", t[key]))

    candidates: list[str] = []
    for kind, root in roots:
        remote = root if kind == "__file__" else f"{root.rstrip('/')}/{name}"
        local = settings.map_path(remote)
        for c in (local, local + ".!qB"):
            if c not in candidates:
                candidates.append(c)

    return Source(
        candidates=candidates,
        size=int(chosen["size"]),
        name=os.path.basename(name),
        torrent=TorrentPart(
            hash=hash_.lower(),
            file_index=int(chosen["index"]),
            file_offset=int(chosen["_offset"]),
            piece_size=piece_size,
        ),
    )


async def ready_from_start(qbit: QbitClient, src: Source) -> int:
    """Bytes of the file that are downloaded *continuously from the start*: what the player can
    actually play without stalling. (Pieces scattered elsewhere don't help playback start.)"""
    if not src.torrent or not src.torrent.piece_size:
        return src.size
    states = await qbit.piece_states(src.torrent.hash)
    tp = src.torrent
    first = tp.file_offset // tp.piece_size
    last = (tp.file_offset + max(src.size - 1, 0)) // tp.piece_size
    i = first
    while i <= last and i < len(states) and states[i] == 2:
        i += 1
    if i > last:
        return src.size
    return max(0, i * tp.piece_size - tp.file_offset)


async def buffered_ratio(qbit: QbitClient, src: Source, head_bytes: int = 32 * 1024 * 1024) -> float:
    """Share (0..1) of the first `head_bytes` that is ready continuously from the start."""
    if not src.torrent or not src.torrent.piece_size:
        return 1.0
    need = min(src.size, head_bytes)
    return min(1.0, await ready_from_start(qbit, src) / need) if need else 1.0


class _Waiter:
    def __init__(self, qbit: QbitClient, part: TorrentPart, size: int):
        self.qbit = qbit
        self.part = part
        self.size = size
        self.complete = False

    async def wait_for(self, start: int, length: int, request: Request) -> bool:
        """Block until bytes [start, start+length) of the file are downloaded."""
        if self.complete or not self.part.piece_size:
            return True
        tp = self.part
        first = (tp.file_offset + start) // tp.piece_size
        last = (tp.file_offset + start + length - 1) // tp.piece_size
        deadline = time.monotonic() + settings.stream_wait_seconds
        while True:
            states = await self.qbit.piece_states(tp.hash)
            if states and all(s == 2 for s in states):
                self.complete = True
                return True
            window = states[first:last + 1]
            if window and all(s == 2 for s in window):
                return True
            if await request.is_disconnected() or time.monotonic() > deadline:
                return False
            await asyncio.sleep(0.5)


def _parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    if not header:
        return None
    m = re.fullmatch(r"\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*(?:,.*)?", header)
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    if a == "" and b == "":
        return None
    if a == "":
        n = int(b)
        return max(0, size - n), size - 1
    start = int(a)
    end = int(b) if b else size - 1
    return start, min(end, size - 1)


# Playback log (owner's setup page → Playback log): the last stream requests and how each ended, plus what the
# apps report when playback stops early. Kept in memory only.
LOG: deque = deque(maxlen=80)


def _log(entry: dict) -> dict:
    entry["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    LOG.append(entry)
    return entry


def log_player(report: dict) -> None:
    """What an app saw (e.g. "the stream ended early at 1:02 of 2:05:00")."""
    _log({"type": "player", **{k: report.get(k) for k in ("device", "title", "kind", "id", "positionMs", "durationMs", "reason")}})


async def serve(src: Source, request: Request, qbit: QbitClient) -> Response:
    size = src.size
    entry = _log({"type": "stream", "file": src.name, "reportedSize": src.size, "diskSize": None,
                  "range": request.headers.get("range") or "", "sent": 0, "end": "started",
                  "client": request.headers.get("user-agent", "")[:60]})
    if src.torrent is None:
        # A finished file: its real size on disk. Radarr/Sonarr's recorded size can be out of date (e.g. after
        # a file was replaced), and a smaller one makes players stop early ("plays only a minute").
        path = src.existing_path()
        if path:
            try:
                size = os.path.getsize(path)
                entry["diskSize"] = size
            except OSError:
                pass
    rng = _parse_range(request.headers.get("range"), size)
    if rng is not None and (rng[0] >= size or rng[0] > rng[1]):
        entry["end"] = f"416: range past the end of the file ({size} bytes)"
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    start, end = rng if rng else (0, size - 1)
    length = end - start + 1

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Content-Disposition": f'inline; filename="{src.name.removesuffix(".!qB")}"',
        "Cache-Control": "no-store",
    }
    status = 200
    if rng:
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"

    if request.method == "HEAD":
        entry["end"] = "HEAD"
        return Response(status_code=status, headers=headers, media_type=src.mime)

    waiter = _Waiter(qbit, src.torrent, size) if src.torrent else None

    # Wait for the first chunk *before* answering, so the player sees a slow
    # response (buffering) rather than a broken one.
    if waiter and not await waiter.wait_for(start, min(CHUNK, length), request):
        entry["end"] = "504: waited too long for the torrent"
        raise HTTPException(504, "Timed out waiting for the torrent to download this part")
    path = src.existing_path()
    if path is None:
        deadline = time.monotonic() + 60
        while path is None and time.monotonic() < deadline:
            if await request.is_disconnected():
                raise HTTPException(499, "client gone")
            await asyncio.sleep(1)
            path = src.existing_path()
    if path is None:
        entry["end"] = "404: file not found on disk"
        raise HTTPException(404, f"File not found on disk. Tried: {src.candidates}. Check PATH_MAPPINGS.")

    async def body() -> AsyncIterator[bytes]:
        # Keep one handle open: if qBittorrent renames the file (.!qB -> final name)
        # or moves it after completion, this handle still reads the same data.
        fh = await asyncio.to_thread(open, path, "rb")
        entry["end"] = "streaming"
        t0 = time.monotonic()
        pos, remaining = start, length
        try:
            while remaining > 0:
                n = min(CHUNK, remaining)
                if waiter and not await waiter.wait_for(pos, n, request):
                    entry["end"] = "stopped: waited too long for the torrent / player left"
                    return
                await asyncio.to_thread(fh.seek, pos)
                data = await asyncio.to_thread(fh.read, n)
                if not data:
                    entry["end"] = f"FILE ENDED EARLY at byte {pos} (expected {start + length})"
                    return
                yield data
                pos += len(data)
                remaining -= len(data)
                entry["sent"] = pos - start
            entry["end"] = "complete"
        except BaseException:
            entry["end"] = "player closed the connection"
            raise
        finally:
            entry["seconds"] = round(time.monotonic() - t0)
            await asyncio.to_thread(fh.close)

    return StreamingResponse(body(), status_code=status, headers=headers, media_type=src.mime)
