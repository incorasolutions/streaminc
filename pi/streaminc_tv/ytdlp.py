"""Trailers from YouTube without an account: mpv plays YouTube links through yt-dlp. Debian's yt-dlp gets old and
YouTube changes often, so streaminc keeps its own copy of the latest yt-dlp (one file from yt-dlp's GitHub
releases, run by python3), refreshed weekly in the background. Without it, the system's yt-dlp is used."""
import os
import threading
import time

URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"
WEEK = 7 * 24 * 3600


def path(folder: str) -> str:
    return os.path.join(folder, "yt-dlp")


def usable(folder: str) -> str | None:
    p = path(folder)
    return p if os.path.isfile(p) and os.access(p, os.X_OK) and os.path.getsize(p) > 100_000 else None


def refresh(folder: str, fetch=None) -> bool:
    """Download the latest yt-dlp when there is none or it is a week old. fetch(url) -> bytes (tests)."""
    p = path(folder)
    try:
        if usable(folder) and time.time() - os.path.getmtime(p) < WEEK:
            return False
        if fetch is None:
            import httpx
            def fetch(u):
                r = httpx.get(u, follow_redirects=True, timeout=120)
                r.raise_for_status()
                return r.content
        data = fetch(URL)
        if len(data) < 100_000 or not data.startswith(b"#!"):      # not the yt-dlp program: keep what we have
            return False
        tmp = p + ".new"
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o755)
        os.replace(tmp, p)
        return True
    except Exception:  # noqa: BLE001  (no internet: trailers use the system's yt-dlp)
        return False


def refresh_in_background(folder: str) -> None:
    threading.Thread(target=refresh, args=(folder,), daemon=True).start()
