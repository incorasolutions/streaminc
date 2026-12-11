"""Transcoding for slow connections: a film or episode as HLS (H.264 + AAC stereo, 6-second pieces) at a chosen
bitrate, so it plays smoothly over a slow link (away from home, mobile data). Every player (Android's ExoPlayer, VLC,
mpv) plays HLS with seeking: the playlist lists every piece of the whole film up front, and ffmpeg makes the pieces
as they're asked for. A jump far ahead restarts ffmpeg there. A job nobody asks anything of for 90 seconds stops and
its pieces are deleted (they're kept in a temporary folder, never next to your files). HDR is tone-mapped to SDR.
Control (setup page): the bitrate at home and away; "original" = no transcoding. The work goes to the graphics chip
when there is one (Intel Quick Sync / AMD through VAAPI, NVIDIA NVENC), else to the processor."""
from __future__ import annotations

import asyncio
import glob
import json
import os
import shutil
import tempfile
import time

SEG = 6.0                         # seconds per piece
IDLE = 90                         # seconds without a request before a job stops
MAX_JOBS = 3                      # at most this many films transcode at once (the oldest stops first)
RATES = (8000, 4000, 2000, 1000)  # kbit/s offered in Control
HEIGHT = {8000: 1080, 4000: 1080, 2000: 720, 1000: 480}


HW = "auto"                       # Control: auto | vaapi | nvenc | off (the processor only)
report = lambda text: None        # noqa: E731 — main.py sends these to the activity log
_works: dict[str, bool] = {}      # what a test encode showed for each graphics encoder (until Control changes)


def device() -> str | None:
    """The graphics chip's render node (Intel / AMD), when the container was given /dev/dri."""
    nodes = sorted(glob.glob("/dev/dri/renderD*"))
    return nodes[0] if nodes else None


async def _try(mode: str) -> bool:
    """A one-second test encode on the graphics chip."""
    if mode == "vaapi" and not device():
        return False
    args = ["ffmpeg", "-nostdin", "-loglevel", "error", *hw_input(mode), "-f", "lavfi", "-i", "testsrc=size=640x360:rate=24:duration=1",
            *video_codec(mode, "scale=-2:360", 1000), "-f", "null", "-"]
    try:
        p = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        return await asyncio.wait_for(p.wait(), 30) == 0
    except (OSError, asyncio.TimeoutError):
        return False


async def encoder() -> str:
    """Which encoder the next job uses: "vaapi", "nvenc" or "" (the processor)."""
    if HW == "off":
        return ""
    for mode in ([HW] if HW in ("vaapi", "nvenc") else ["vaapi", "nvenc"]):
        if mode not in _works:
            _works[mode] = await _try(mode)
            if _works[mode]:
                report(f"Transcoding on the graphics chip: {NAMES[mode]}" + (f" ({device()})" if mode == "vaapi" else ""))
        if _works[mode]:
            return mode
    if HW in ("vaapi", "nvenc") and not _works.get(HW + ":said"):
        _works[HW + ":said"] = True
        report(f"Transcoding: {NAMES[HW]} didn't work here, the processor does it (see the setup page's help)")
    return ""


def failed(mode: str) -> None:
    """A real job failed on the graphics chip: the processor takes over from now on (until Control changes)."""
    if _works.get(mode):
        _works[mode] = False
        report(f"Transcoding on {NAMES[mode]} failed: the processor does it from now on")


def reset() -> None:
    _works.clear()


NAMES = {"vaapi": "Intel / AMD graphics (VAAPI)", "nvenc": "NVIDIA graphics (NVENC)", "": "the processor"}


def hw_input(mode: str) -> list[str]:
    """Decode on the graphics chip too when it can (ffmpeg falls back to the processor for what it can't)."""
    if mode == "vaapi":
        return ["-hwaccel", "vaapi", "-hwaccel_device", device() or "/dev/dri/renderD128", "-vaapi_device", device() or "/dev/dri/renderD128"]
    if mode == "nvenc":
        return ["-hwaccel", "cuda"]
    return []


def video_codec(mode: str, vf: str, v: int) -> list[str]:
    rate = ["-b:v", f"{v}k", "-maxrate", f"{v}k", "-bufsize", f"{2 * v}k"]
    if mode == "vaapi":
        return ["-vf", f"{vf},format=nv12,hwupload", "-c:v", "h264_vaapi", "-profile:v", "high", *rate]
    if mode == "nvenc":
        return ["-vf", f"{vf},format=yuv420p", "-c:v", "h264_nvenc", "-preset", "p4", "-profile:v", "high", "-forced-idr", "1", *rate]
    return ["-vf", f"{vf},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level", "4.1",
            "-sc_threshold", "0", *rate]


def available() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def height_for(kbps: int) -> int:
    return next((h for r, h in sorted(HEIGHT.items(), reverse=True) if kbps >= r), 360)


async def probe(src: str) -> dict:
    """Duration, the video's colours (HDR?) and the audio tracks' languages."""
    p = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", src,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await asyncio.wait_for(p.communicate(), 60)
    d = json.loads(out or b"{}")
    streams = d.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), {})
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    return {"duration": float((d.get("format") or {}).get("duration") or 0),
            "hdr": video.get("color_transfer") in ("smpte2084", "arib-std-b67"),
            "audio": [((s.get("tags") or {}).get("language") or "").lower() for s in audio]}


def playlist(duration: float) -> str:
    """Every piece of the whole film, so players know its length and can seek anywhere."""
    n = max(1, int(duration // SEG) + (1 if duration % SEG > 0.05 else 0))
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{int(SEG) + 1}", "#EXT-X-MEDIA-SEQUENCE:0",
             "#EXT-X-PLAYLIST-TYPE:VOD"]
    for i in range(n):
        lines += [f"#EXTINF:{min(SEG, duration - i * SEG):.3f},", f"{i}.ts"]
    return "\n".join(lines + ["#EXT-X-ENDLIST", ""])


def command(src: str, start_seg: int, kbps: int, info: dict, lang: str, out_dir: str, hw: str = "") -> list[str]:
    start = start_seg * SEG
    langs = info.get("audio") or []
    a = next((i for i, x in enumerate(langs) if lang and (x == lang or x[:2] == lang[:2])), 0)   # "ro" finds "ron"
    scale = f"scale=-2:'min(ih,{height_for(kbps)})'"
    vf = (f"zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
          f"zscale=t=bt709:m=bt709:r=tv,{scale}") if info.get("hdr") else scale
    v = max(300, kbps - 160)
    return ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *hw_input(hw), "-ss", f"{start:.3f}", "-i", src,
            "-map", "0:v:0", *(["-map", f"0:a:{a}"] if langs else []), "-sn", "-dn",
            *video_codec(hw, vf, v),
            "-force_key_frames", f"expr:gte(t,n_forced*{SEG:g})",
            *(["-c:a", "aac", "-ac", "2", "-b:a", "128k"] if langs else []),
            "-f", "segment", "-segment_time", f"{SEG:g}", "-segment_format", "mpegts",
            "-segment_start_number", str(start_seg), "-output_ts_offset", f"{start:.3f}",
            os.path.join(out_dir, "%d.ts")]


class Job:
    def __init__(self, key: str, src: str, kbps: int, lang: str, info: dict):
        self.key, self.src, self.kbps, self.lang, self.info = key, src, kbps, lang, info
        self.dir = tempfile.mkdtemp(prefix="streaminc-hls-")
        self.proc: asyncio.subprocess.Process | None = None
        self.start_seg = 0
        self.used = time.monotonic()
        self.hw = ""                  # the graphics encoder this job uses ("" = the processor)

    def made(self) -> int:
        """The highest piece on disk (from this run), -1 if none."""
        best = -1
        for f in os.listdir(self.dir):
            if f.endswith(".ts") and f[:-3].isdigit() and int(f[:-3]) >= self.start_seg:
                best = max(best, int(f[:-3]))
        return best

    def ready(self, n: int) -> bool:
        """A piece is complete once the next one has started, or ffmpeg has finished."""
        here = os.path.exists(os.path.join(self.dir, f"{n}.ts"))
        if not here:
            return False
        done = self.proc is None or self.proc.returncode is not None
        return done or os.path.exists(os.path.join(self.dir, f"{n + 1}.ts"))

    def last(self) -> int:
        d = self.info.get("duration") or 0
        return max(0, int(d // SEG) + (1 if d % SEG > 0.05 else 0) - 1)

    async def start(self, n: int) -> None:
        await self.stop()
        self.start_seg = n
        for f in os.listdir(self.dir):                       # a new run from n: what it will make again goes
            if f.endswith(".ts") and f[:-3].isdigit() and int(f[:-3]) >= n:
                os.remove(os.path.join(self.dir, f))
        self.proc = await asyncio.create_subprocess_exec(
            *command(self.src, n, self.kbps, self.info, self.lang, self.dir, self.hw),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)

    async def stop(self) -> None:
        p, self.proc = self.proc, None
        if p and p.returncode is None:
            p.kill()
            try:
                await asyncio.wait_for(p.wait(), 5)
            except asyncio.TimeoutError:
                pass

    async def segment(self, n: int, timeout: float = 90) -> str | None:
        """The piece's file once it's complete (starts or moves ffmpeg when needed), None if it can't be made."""
        self.used = time.monotonic()
        if n < 0 or n > self.last():
            return None
        path = os.path.join(self.dir, f"{n}.ts")
        running = self.proc is not None and self.proc.returncode is None
        if not (os.path.exists(path) and self.ready(n)):
            if not running or n < self.start_seg or n > self.made() + 3:
                await self.start(n)
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.ready(n):
                return path
            if self.proc is not None and self.proc.returncode not in (None, 0):
                if not self.hw:
                    return None
                failed(self.hw)               # the graphics chip couldn't: the processor makes it
                self.hw = ""
                await self.start(n)
            await asyncio.sleep(0.2)
            self.used = time.monotonic()
        return None

    async def close(self) -> None:
        await self.stop()
        shutil.rmtree(self.dir, ignore_errors=True)


class Transcoder:
    def __init__(self):
        self.jobs: dict[str, Job] = {}
        self._infos: dict[str, dict] = {}
        self._lock = asyncio.Lock()

    async def info(self, key: str, src: str) -> dict:
        if key not in self._infos:
            self._infos[key] = await probe(src)
        return self._infos[key]

    async def job(self, key: str, src: str, kbps: int, lang: str) -> Job:
        jk = f"{key}|{kbps}|{lang}"
        async with self._lock:
            j = self.jobs.get(jk)
            if j is None:
                info = await self.info(key, src)
                while len(self.jobs) >= MAX_JOBS:
                    oldest = min(self.jobs.values(), key=lambda x: x.used)
                    del self.jobs[next(k for k, v in self.jobs.items() if v is oldest)]
                    await oldest.close()
                j = self.jobs[jk] = Job(jk, src, kbps, lang, info)
                j.hw = await encoder()
            j.src = src
            j.used = time.monotonic()
            return j

    async def sweep(self) -> None:
        """Stop the jobs nobody watches any more (called every 30 seconds)."""
        now = time.monotonic()
        for k, j in list(self.jobs.items()):
            if now - j.used > IDLE:
                self.jobs.pop(k, None)
                await j.close()

    async def close(self) -> None:
        for k in list(self.jobs):
            await self.jobs.pop(k).close()
