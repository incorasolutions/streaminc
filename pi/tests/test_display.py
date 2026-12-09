"""The TV's refresh rate follows the film (wlr-randr under cage)."""
import os
import stat

from streaminc_tv import display

LISTING = """HDMI-A-1 "Samsung Electric Company SAMSUNG (HDMI-A-1)"
  Make: Samsung Electric Company
  Model: SAMSUNG
  Enabled: yes
  Modes:
    3840x2160 px, 30.000000 Hz
    3840x2160 px, 23.976000 Hz
    1920x1080 px, 60.000000 Hz (preferred, current)
    1920x1080 px, 59.940000 Hz
    1920x1080 px, 50.000000 Hz
    1920x1080 px, 25.000000 Hz
    1920x1080 px, 24.000000 Hz
    1920x1080 px, 23.976000 Hz
    1280x720 px, 60.000000 Hz
  Position: 0,0
  Transform: normal
  Scale: 1.000000
"""


def test_reads_wlr_randr():
    o = display.outputs(LISTING)
    assert [x["name"] for x in o] == ["HDMI-A-1"] and o[0]["enabled"]
    assert len(o[0]["modes"]) == 9 and (1920, 1080, 60.0, True) in o[0]["modes"]


def test_picks_the_films_rate_at_the_same_resolution():
    modes = display.outputs(LISTING)[0]["modes"]
    hz = lambda fps: (display.pick(modes, fps) or (0, 0, None))[2]  # noqa: E731
    assert hz(23.976) == 23.976 and hz(24.0) == 24.0           # told apart
    assert hz(25.0) == 25.0 and hz(29.97) == 59.94             # 29.97: no such mode, twice it is
    assert hz(50.0) == 50.0 and hz(59.94) == 59.94
    assert display.pick(modes, 60.0) is None                    # already there
    assert display.pick(modes, 0) is None and display.pick(modes, 17.3) is None
    assert display.pick([m for m in modes if m[2] != 23.976], 23.976) is None   # no exact rate: stay


def test_switches_and_comes_back(tmp_path, monkeypatch):
    log = tmp_path / "calls"
    fake = tmp_path / "wlr-randr"
    listing = tmp_path / "listing"
    listing.write_text(LISTING)
    fake.write_text(f'#!/bin/sh\necho "$*" >> {log}\n[ $# -eq 0 ] && cat {listing}\nexit 0\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setattr(display, "_saved", None)
    monkeypatch.setattr(display, "ENABLED", True)
    assert display.match(23.976) is True
    display.restore()
    calls = log.read_text().splitlines()
    assert calls == ["", "--output HDMI-A-1 --mode 1920x1080@23.976000Hz", "--output HDMI-A-1 --mode 1920x1080@60.000000Hz"]
    monkeypatch.setattr(display, "ENABLED", False)              # Control: leave the TV as it is
    assert display.match(23.976) is False and len(log.read_text().splitlines()) == 3
