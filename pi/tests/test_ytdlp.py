"""Trailers: streaminc keeps its own up-to-date yt-dlp (weekly), and keeps the old one if a download is bad."""
import os
import time

from streaminc_tv import ytdlp

PROGRAM = b"#!/usr/bin/env python3\n" + b"x" * 200_000


def test_downloads_once_a_week_and_never_keeps_junk(tmp_path):
    calls = []
    def fetch(url):
        calls.append(url)
        return PROGRAM
    assert ytdlp.refresh(str(tmp_path), fetch) and ytdlp.usable(str(tmp_path))
    assert calls == [ytdlp.URL] and os.access(ytdlp.path(str(tmp_path)), os.X_OK)
    assert not ytdlp.refresh(str(tmp_path), fetch) and len(calls) == 1          # fresh: no download
    old = time.time() - 8 * 24 * 3600
    os.utime(ytdlp.path(str(tmp_path)), (old, old))
    assert not ytdlp.refresh(str(tmp_path), lambda u: b"<html>rate limited</html>")   # bad answer: the old one stays
    assert ytdlp.usable(str(tmp_path))
    assert not ytdlp.refresh(str(tmp_path / "none"), lambda u: (_ for _ in ()).throw(OSError("offline")))
