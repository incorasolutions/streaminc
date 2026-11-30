#!/usr/bin/env python3
"""Replace duplicate files in your Movies/Series folders with hardlinks to the torrent downloads.

Run it on the server (or in a container that sees downloads AND library as ONE mount, see README).

    python3 dedupe_hardlinks.py --downloads /mnt/data/downloads \
        --library /mnt/data/movies --library /mnt/data/kids-movies \
        --library /mnt/data/series --library /mnt/data/kids-series            # dry run: only shows
    python3 dedupe_hardlinks.py ... --apply                                    # really does it

Safety rules:
  * Default is a dry run. Nothing changes without --apply.
  * A library file is only touched when a downloads file is IDENTICAL byte for byte.
  * Nothing is deleted. The library file is atomically replaced by a hardlink with the same
    content, at the same path, so Radarr/Sonarr/Plex/Streaminc see no difference.
  * Files without an identical copy in downloads (extras, subtitles, other releases…) are never touched.
  * Every change is written to a log (CSV).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import sys
import time
from collections import defaultdict
from dataclasses import dataclass

VIDEO = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts", ".webm", ".wmv", ".mpg", ".mpeg"}
SKIP_SUFFIX = (".!qb", ".part", ".tmp", ".streaminc-link")
CHUNK = 4 * 1024 * 1024


@dataclass
class F:
    path: str
    size: int
    dev: int
    ino: int


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return str(n)


def scan(root: str, min_size: int, all_files: bool) -> list[F]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            low = name.lower()
            if low.endswith(SKIP_SUFFIX) or name.startswith("."):
                continue
            if not all_files and os.path.splitext(low)[1] not in VIDEO:
                continue
            p = os.path.join(dirpath, name)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if not os.path.isfile(p) or os.path.islink(p) or st.st_size < min_size:
                continue
            out.append(F(p, st.st_size, st.st_dev, st.st_ino))
    return out


def sample_hash(path: str, size: int) -> str:
    """Cheap pre-check: hash of 1 MB at the start, middle and end."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for off in (0, max(0, size // 2 - 512 * 1024), max(0, size - 1024 * 1024)):
            f.seek(off)
            h.update(f.read(1024 * 1024))
    return h.hexdigest()


def identical(a: str, b: str) -> bool:
    """Full byte-by-byte comparison (stops at the first difference)."""
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(CHUNK), fb.read(CHUNK)
            if x != y:
                return False
            if not x:
                return True


def tokens(path: str) -> set[str]:
    name = os.path.splitext(os.path.basename(path))[0].lower()
    parent = os.path.basename(os.path.dirname(path)).lower()
    words = set(re.findall(r"[a-z0-9]+", name + " " + parent))
    noise = {"1080p", "720p", "2160p", "480p", "web", "dl", "webrip", "bluray", "x264", "x265", "h264", "h265",
             "hevc", "aac", "ac3", "dts", "dd5", "ddp5", "1", "hdr", "remux", "proper", "repack", "mkv", "mp4"}
    return words - noise


def same_title(a: str, b: str) -> bool:
    ep = re.compile(r"s(\d{1,2})e(\d{1,3})", re.I)
    ea, eb = ep.search(os.path.basename(a)), ep.search(os.path.basename(b))
    if ea or eb:
        if not (ea and eb) or (int(ea[1]), int(ea[2])) != (int(eb[1]), int(eb[2])):
            return False
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / max(1, min(len(ta), len(tb))) >= 0.6


def can_link(src_dir: str, dst_dir: str) -> str | None:
    """Try a real hardlink between two folders with a tiny temp file. Returns None if it works,
    otherwise a human explanation."""
    import errno
    probe = os.path.join(src_dir, ".streaminc-probe")
    target = os.path.join(dst_dir, ".streaminc-probe-link")
    try:
        with open(probe, "w") as f:
            f.write("x")
        os.link(probe, target)
        return None
    except OSError as e:
        if e.errno == errno.EXDEV:
            return "separate mount points (Linux does not allow hardlinks between them, even on the same disk)"
        if e.errno in (errno.EPERM, errno.EACCES, errno.EROFS):
            return f"no permission to create links here ({e.strerror})"
        return str(e)
    finally:
        for p in (target, probe):
            try:
                os.remove(p)
            except OSError:
                pass


def replace_with_link(src: str, dst: str) -> None:
    """Atomically make `dst` a hardlink to `src` (same content was verified before)."""
    tmp = os.path.join(os.path.dirname(dst), "." + os.path.basename(dst) + ".streaminc-link")
    if os.path.exists(tmp):
        os.remove(tmp)
    os.link(src, tmp)
    try:
        os.replace(tmp, dst)
    except OSError:
        os.remove(tmp)
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--downloads", action="append", required=True, help="torrent downloads folder (repeatable)")
    ap.add_argument("--library", action="append", required=True, help="movies / series folder (repeatable)")
    ap.add_argument("--apply", action="store_true", help="really replace duplicates (default: dry run)")
    ap.add_argument("--min-size-mb", type=int, default=50, help="ignore smaller files (default 50)")
    ap.add_argument("--all-files", action="store_true", help="not only video files (e.g. also .srt)")
    ap.add_argument("--log", default="streaminc-hardlinks.csv", help="CSV log of what was done")
    a = ap.parse_args(argv)

    for d in a.downloads + a.library:
        if not os.path.isdir(d):
            print(f"✗ Folder not found: {d}")
            return 2

    min_size = a.min_size_mb * 1024 * 1024
    print(("APPLY MODE: duplicates will be replaced by hardlinks" if a.apply
           else "DRY RUN: nothing will be changed (add --apply to do it)") + "\n")

    t0 = time.time()
    dl = [f for d in a.downloads for f in scan(d, min_size, a.all_files)]
    lib = [f for d in a.library for f in scan(d, min_size, a.all_files)]
    print(f"Scanned {len(dl)} files in downloads and {len(lib)} in the library ({time.time() - t0:.0f}s)\n")

    dl_devs = {f.dev for f in dl} | {os.stat(d).st_dev for d in a.downloads}
    for d in a.library:
        if os.stat(d).st_dev not in dl_devs:
            print(f"! {d} is on a DIFFERENT disk than the downloads. Hardlinks are impossible there;")
            print("  its files will only be reported, not linked. Keep downloads and media on the same disk.\n")

    # Real test: can we hardlink from each downloads folder into each library folder?
    blocked: dict[str, str] = {}
    for libdir in a.library:
        for dldir in a.downloads:
            why = can_link(dldir, libdir)
            if why:
                blocked[libdir] = why
                print(f"✗ Cannot hardlink {dldir}  →  {libdir}: {why}")
    if blocked:
        print("  Files in those folders will only be reported. See the README section 'Cross-device link'.\n")

    def lib_root(path: str) -> str:
        return max((d for d in a.library if path.startswith(d.rstrip("/") + "/")), key=len, default="")

    by_size: dict[int, list[F]] = defaultdict(list)
    for f in dl:
        by_size[f.size].append(f)
    dl_inodes = {(f.dev, f.ino) for f in dl}

    linked, already, unique, other_release, failed = [], [], [], [], []
    cross: list[tuple[F, F]] = []
    matched_dl: set[str] = set()
    hashes: dict[str, str] = {}

    def h(f: F) -> str:
        if f.path not in hashes:
            hashes[f.path] = sample_hash(f.path, f.size)
        return hashes[f.path]

    log_rows = []
    for i, f in enumerate(sorted(lib, key=lambda x: x.path), 1):
        if (f.dev, f.ino) in dl_inodes:
            already.append(f)
            matched_dl.update(x.path for x in dl if (x.dev, x.ino) == (f.dev, f.ino))
            continue
        twin = None
        for c in by_size.get(f.size, []):
            if c.dev != f.dev:
                continue
            try:
                if h(c) == h(f) and identical(c.path, f.path):
                    twin = c
                    break
            except OSError as e:
                failed.append((f.path, str(e)))
        if not twin:
            near = [c.path for c in dl if same_title(c.path, f.path)]
            (other_release if near else unique).append((f, near[:2]))
            continue
        matched_dl.add(twin.path)
        if lib_root(f.path) in blocked:
            cross.append((f, twin))
            continue
        print(f"[{i}/{len(lib)}] {'LINK' if a.apply else 'would link'}  {f.path}\n"
              f"      ⇢ same file as {twin.path}  (saves {human(f.size)})")
        if a.apply:
            try:
                replace_with_link(twin.path, f.path)
                linked.append(f)
                log_rows.append([time.strftime("%Y-%m-%d %H:%M:%S"), f.path, twin.path, f.size])
            except OSError as e:
                failed.append((f.path, str(e)))
                print(f"      ✗ failed: {e}")
        else:
            linked.append(f)

    if log_rows:
        new = not os.path.exists(a.log)
        with open(a.log, "a", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["time", "library_file_now_hardlinked", "torrent_file", "bytes"])
            w.writerows(log_rows)

    dl_only = [f for f in dl if f.path not in matched_dl and (f.dev, f.ino) not in {(x.dev, x.ino) for x in lib}]

    print("\n================ SUMMARY ================")
    verb = "Linked" if a.apply else "Can be linked"
    print(f"✓ {verb}: {len(linked)} files, {human(sum(f.size for f in linked))} of disk space "
          f"{'freed' if a.apply else 'to free'}")
    print(f"✓ Already hardlinked (nothing to do): {len(already)}")
    print(f"• Only in library, no copy in downloads (left alone): {len(unique)}")
    print(f"• In downloads but not in library (left alone): {len(dl_only)}")
    if cross:
        print(f"! Identical copies that CAN'T be linked yet (separate mount points): {len(cross)} files, "
              f"{human(sum(f.size for f, _ in cross))}. Fix the mounts, then run again.")
    if other_release:
        print(f"? Probably the same title but a DIFFERENT file/release (left alone, decide yourself): "
              f"{len(other_release)}")
        for f, near in other_release[:40]:
            print(f"    {f.path}\n      vs {near[0]}")
        if len(other_release) > 40:
            print(f"    … and {len(other_release) - 40} more")
    if failed:
        print(f"✗ Problems: {len(failed)}")
        for p, e in failed[:20]:
            print(f"    {p}: {e}")
    if a.apply and log_rows:
        print(f"\nLog written to {os.path.abspath(a.log)}")
    if not a.apply and linked:
        print("\nLooks right? Run the same command again with --apply.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
