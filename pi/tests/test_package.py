"""The streaminc-tv .deb: scripts, CEC keymap, service, and what ends up in the package."""
import os
import shutil
import subprocess
import tomllib

import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(PI, "debian")


def test_cec_keymap_gives_ordinary_keys():
    codes = tomllib.load(open(os.path.join(D, "cec-keymap.toml"), "rb"))["protocols"][0]["scancodes"]
    assert codes["0x00"] == "KEY_ENTER" and codes["0x0d"] == "KEY_ESC"            # OK, Back/Exit
    assert [codes[f"0x0{i}"] for i in range(1, 5)] == ["KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT"]
    assert codes["0x30"] == "KEY_PAGEUP" and codes["0x31"] == "KEY_PAGEDOWN"      # CH+ / CH-
    assert [codes[f"0x{0x20 + i:02x}"] for i in range(10)] == [f"KEY_{i}" for i in range(10)]


def test_scripts_are_valid_shell():
    for name in ("cec-setup", "install-update", "postinst", "prerm", "postrm"):
        subprocess.run(["sh", "-n", os.path.join(D, name)], check=True)


def test_purge_keeps_the_box_settings():
    for name in ("postrm", "prerm"):
        assert "rm -" not in open(os.path.join(D, name)).read()


def test_update_helper_only_installs_streaminc():
    s = open(os.path.join(D, "install-update")).read()
    assert '"streaminc-tv"' in s and "dpkg-deb -f" in s and '[ "$#" -eq 0 ]' in s
    assert open(os.path.join(D, "sudoers")).read().strip().endswith("NOPASSWD: /usr/lib/streaminc-tv/install-update")


@pytest.mark.skipif(not shutil.which("dpkg-deb"), reason="needs dpkg-deb")
def test_package_contents(tmp_path):
    from streaminc_tv import VERSION
    out = tmp_path / "streaminc-tv.deb"
    subprocess.run([os.path.join(PI, "build-deb.sh"), VERSION, str(out)], check=True, capture_output=True)
    files = subprocess.run(["dpkg-deb", "-c", str(out)], capture_output=True, text=True, check=True).stdout
    for f in ("./usr/bin/streaminc-tv", "./usr/lib/streaminc-tv/streaminc_tv/qml/Main.qml", "./usr/lib/streaminc-tv/streaminc_tv/player.py",
              "./usr/lib/systemd/system/streaminc-tv.service", "./usr/share/streaminc-tv/cec-keymap.toml",
              "./usr/lib/streaminc-tv/install-update", "./etc/sudoers.d/streaminc-tv", "./usr/lib/udev/rules.d/71-streaminc-cec.rules"):
        assert f in files, f
    assert "__pycache__" not in files and "tests/" not in files
    assert "-r--r----- root/root" in [l for l in files.splitlines() if "sudoers.d/streaminc-tv" in l][0]
    info = subprocess.run(["dpkg-deb", "-f", str(out), "Package", "Version", "Architecture", "Depends"], capture_output=True, text=True, check=True).stdout
    assert "streaminc-tv" in info and VERSION in info and "Architecture: all" in info
    assert "python3-pyside6.qtquick" in info and "python3-mpv" in info and "java" not in info.lower()
