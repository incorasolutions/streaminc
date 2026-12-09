"""The TV's refresh rate follows the film: 23.976 / 24 / 25 / 29.97 / 50 / 59.94 / 60 Hz, so the picture moves
smoothly (no judder from showing 24 frames a second at 60 Hz). Same resolution, only the rate changes; the TV's own
rate comes back when playback stops. Done with wlr-randr (the kiosk display server cage lets it change the mode).
On / off: the bridge's Control → TV boxes."""
from __future__ import annotations

import re
import shutil
import subprocess
import threading

ENABLED = True                    # Control: box_refresh ("match" / "off")
_MODE = re.compile(r"^\s+(\d+)x(\d+) px, ([\d.]+) Hz(.*)$")
_lock = threading.Lock()
_saved: tuple[str, int, int, float] | None = None     # the mode before streaminc changed it


def _run(args: list[str]) -> str:
    return subprocess.run(["wlr-randr", *args], capture_output=True, text=True, timeout=10, check=True).stdout


def outputs(text: str) -> list[dict]:
    """wlr-randr's listing → [{name, enabled, modes: [(w, h, hz, current)]}]."""
    out: list[dict] = []
    in_modes = False
    for line in text.splitlines():
        if line and not line[0].isspace():
            out.append({"name": line.split()[0], "enabled": True, "modes": []})
            in_modes = False
        elif not out:
            continue
        elif line.strip().startswith("Enabled:"):
            out[-1]["enabled"] = line.split(":", 1)[1].strip() == "yes"
        elif line.strip() == "Modes:":
            in_modes = True
        elif in_modes and (m := _MODE.match(line)):
            out[-1]["modes"].append((int(m.group(1)), int(m.group(2)), float(m.group(3)), "current" in m.group(4)))
        elif in_modes and not line.startswith("    "):
            in_modes = False
    return out


def pick(modes: list[tuple], fps: float) -> tuple | None:
    """The mode for a film at `fps`: the current resolution at fps itself, else at twice it (48, 50, 59.94 …), else
    None (stay). 23.976 and 24 are told apart (a 24 Hz mode for 23.976 would skip a frame every 42 seconds)."""
    cur = next((m for m in modes if m[3]), None)
    if not cur or not 10 <= fps <= 120:
        return None
    same = [m for m in modes if m[0] == cur[0] and m[1] == cur[1]]
    for k in (1, 2):
        want = fps * k
        best = min(same, key=lambda m: abs(m[2] - want))
        if abs(best[2] - want) <= want * 0.0005 + 0.002:
            return None if best[2] == cur[2] else best
    return None


def match(fps: float) -> bool:
    """Switch to the film's rate (True when the TV changed mode: it then needs a moment to show a picture)."""
    global _saved
    if not ENABLED or not shutil.which("wlr-randr"):
        return False
    with _lock:
        try:
            outs = [o for o in outputs(_run([])) if o["enabled"] and o["modes"]]
            if not outs:
                return False
            o = outs[0]
            new = pick(o["modes"], fps)
            if not new:
                return False
            cur = next(m for m in o["modes"] if m[3])
            if _saved is None:
                _saved = (o["name"], cur[0], cur[1], cur[2])
            _run(["--output", o["name"], "--mode", f"{new[0]}x{new[1]}@{new[2]:.6f}Hz"])
            return True
        except (OSError, subprocess.SubprocessError, StopIteration, ValueError):
            return False


def restore() -> None:
    """The TV's own rate again (after playback)."""
    global _saved
    with _lock:
        if _saved is None:
            return
        name, w, h, hz = _saved
        _saved = None
        try:
            _run(["--output", name, "--mode", f"{w}x{h}@{hz:.6f}Hz"])
        except (OSError, subprocess.SubprocessError):
            pass
