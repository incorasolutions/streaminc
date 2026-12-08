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
    for name in ("cec-setup", "install-update", "os-update", "postinst", "prerm", "postrm"):
        subprocess.run(["sh", "-n", os.path.join(D, name)], check=True)


def test_purge_keeps_the_box_settings():
    for name in ("postrm", "prerm"):
        assert "rm -" not in open(os.path.join(D, name)).read()


def test_update_helper_only_installs_streaminc():
    s = open(os.path.join(D, "install-update")).read()
    assert '"streaminc-tv"' in s and "dpkg-deb -f" in s and '[ "$#" -eq 0 ]' in s
    rule = open(os.path.join(D, "sudoers")).read().strip().splitlines()[-1]
    assert rule == "streaminc ALL=(root) NOPASSWD: /usr/lib/streaminc-tv/install-update, /usr/bin/systemctl reboot, /usr/bin/systemctl poweroff"


def test_system_update_helper():
    s = open(os.path.join(D, "os-update")).read()
    assert '[ "$#" -eq 0 ]' in s and "streamincos update --menu" in s and "reboot" not in s.split("set -eu", 1)[1]
    rule = open(os.path.join(D, "sudoers-os")).read().strip().splitlines()[-1]
    assert rule == "streaminc ALL=(root) NOPASSWD: /usr/lib/streaminc-tv/os-update"


@pytest.mark.skipif(not shutil.which("dpkg-deb"), reason="needs dpkg-deb")
def test_package_contents(tmp_path):
    from streaminc_tv import VERSION
    out = tmp_path / "streaminc-tv.deb"
    subprocess.run([os.path.join(PI, "build-deb.sh"), VERSION, str(out)], check=True, capture_output=True)
    files = subprocess.run(["dpkg-deb", "-c", str(out)], capture_output=True, text=True, check=True).stdout
    for f in ("./usr/bin/streaminc-tv", "./usr/lib/streaminc-tv/streaminc_tv/qml/Main.qml", "./usr/lib/streaminc-tv/streaminc_tv/extplayer.py", "./usr/lib/streaminc-tv/streaminc_tv/mpv/movie.conf",
              "./usr/lib/streaminc-tv/streaminc_tv/mpv/live.conf", "./usr/lib/streaminc-tv/streaminc_tv/mpv/streaminc.lua",
              "./usr/lib/systemd/system/streaminc-tv.service", "./usr/share/streaminc-tv/cec-keymap.toml",
              "./usr/lib/streaminc-tv/install-update", "./etc/sudoers.d/streaminc-tv", "./usr/lib/streaminc-tv/os-update", "./etc/sudoers.d/streaminc-tv-os", "./usr/lib/udev/rules.d/71-streaminc-cec.rules", "./usr/sbin/streamincos",
              "./usr/share/plymouth/themes/streaminc/streaminc.plymouth", "./usr/share/plymouth/themes/streaminc/logo.png",
              "./usr/share/icons/streaminc-blank/cursors/default", "./usr/lib/streaminc-tv/cec-follower",
              "./usr/lib/systemd/system/streaminc-cec.service", "./usr/share/icons/streaminc-blank/index.theme",
              "./usr/lib/systemd/system/streamincos-clock.service", "./usr/lib/systemd/system/streamincos-clock-save.timer",
              "./usr/lib/systemd/system/streamincos-clock-save.service"):
        assert f in files, f
    assert "__pycache__" not in files and "tests/" not in files
    assert "-r--r----- root/root" in [l for l in files.splitlines() if "sudoers.d/streaminc-tv" in l][0]
    assert "-r--r----- root/root" in [l for l in files.splitlines() if "sudoers.d/streaminc-tv-os" in l][0]
    info = subprocess.run(["dpkg-deb", "-f", str(out), "Package", "Version", "Architecture", "Depends"], capture_output=True, text=True, check=True).stdout
    assert "streaminc-tv" in info and VERSION in info and "Architecture: all" in info
    assert "python3-pyside6.qtquick" in info and " mpv," in info and "cage" in info and "java" not in info.lower()
    svc = subprocess.run(["dpkg-deb", "--fsys-tarfile", str(out)], capture_output=True, check=True).stdout
    assert b"cage -d -- /usr/bin/streaminc-tv" in svc


def test_raspberry_pi_screen_at_1080p_once_with_backup(tmp_path):
    """On a 4K TV the Pi stuttered drawing video at 4K; like LibreELEC the screen runs at 1080p (the TV upscales)."""
    s = open(os.path.join(D, "postinst")).read()
    assert "video=HDMI-A-1:1920x1080@60" in s and 'grep -q "video=HDMI-A-" "$CMDLINE"' in s
    assert 'cp -n "$CMDLINE" "$CMDLINE.before-streaminc"' in s and "Raspberry Pi" in s
    # the same sed on a copy of a real cmdline.txt keeps it one line
    f = tmp_path / "cmdline.txt"
    f.write_text("console=tty1 root=PARTUUID=ed4ce559-02 rootwait\n")
    subprocess.run(["sed", "-i", "1 s/$/ video=HDMI-A-1:1920x1080@60 video=HDMI-A-2:1920x1080@60/", str(f)], check=True)
    assert f.read_text() == "console=tty1 root=PARTUUID=ed4ce559-02 rootwait video=HDMI-A-1:1920x1080@60 video=HDMI-A-2:1920x1080@60\n"


def test_reinstall_turns_autostart_back_on():
    """Remove + install left streaminc off (the text login on the TV): every install turns it on, without a desktop."""
    s = open(os.path.join(D, "postinst")).read()
    assert 'if [ -z "$2" ] && ! systemctl is-enabled' not in s
    assert "! systemctl is-enabled -q display-manager.service" in s and "no-autostart" in s


def test_boot_logo_stays_until_streaminc():
    """The logo stays on screen through the remote setup and hands over to streaminc (no dark gap before the app)."""
    svc = open(os.path.join(D, "streaminc-tv.service")).read()
    assert "Before=plymouth-quit.service plymouth-quit-wait.service" in svc and "After=plymouth-quit-wait" not in svc
    pre = [l for l in svc.splitlines() if l.startswith("ExecStartPre=")]
    assert pre == ["ExecStartPre=+/usr/lib/streaminc-tv/cec-setup", "ExecStartPre=-+/usr/bin/plymouth quit --retain-splash"]


def test_no_mouse_pointer_on_the_tv(tmp_path):
    """A pointer stayed in the middle of the screen after every reboot: an invisible pointer theme for cage."""
    import struct
    subprocess.run(["python3", os.path.join(D, "make-blank-cursor.py"), str(tmp_path / "t")], check=True)
    data = (tmp_path / "t" / "cursors" / "default").read_bytes()
    magic, hsize, version, ntoc = struct.unpack("<4sIII", data[:16])
    assert magic == b"Xcur" and ntoc == 1
    ctype, size, pos = struct.unpack("<III", data[16:28])
    w, h = struct.unpack("<II", data[pos + 16:pos + 24])
    assert (w, h) == (1, 1) and struct.unpack("<I", data[pos + 36:pos + 40])[0] == 0       # 1×1, fully transparent
    assert (tmp_path / "t" / "cursors" / "left_ptr").exists() and (tmp_path / "t" / "index.theme").exists()
    svc = open(os.path.join(D, "streaminc-tv.service")).read()
    assert "Environment=XCURSOR_THEME=streaminc-blank" in svc
    assert "setOverrideCursor(QCursor(_Qt.BlankCursor))" in open(os.path.join(PI, "streaminc_tv", "app.py")).read()


def test_fonts_for_every_symbol_on_the_screens():
    """A plain Raspberry Pi OS only has DejaVu: 🔥 🔊 ⏮ ⏭ ⏹ ⏻ showed as "NO GLYPH". The package brings Noto's
    symbols and colour emoji (also for the player's bar)."""
    control = open(os.path.join(D, "control.in")).read()
    assert "fonts-noto-color-emoji" in control
    fonts = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"]
    if not all(os.path.isfile(f) for f in fonts) or not shutil.which("fc-query"):
        pytest.skip("DejaVu / Noto Color Emoji not installed here")
    covered = []
    for f in fonts:
        for part in subprocess.run(["fc-query", "--format=%{charset}", f], capture_output=True, text=True).stdout.split():
            a, _, b = part.partition("-")
            covered.append((int(a, 16), int(b or a, 16)))
    missing = set()
    for root, _, files in os.walk(os.path.join(PI, "streaminc_tv")):
        for name in files:
            if name.endswith((".qml", ".py", ".lua")):
                for ch in open(os.path.join(root, name), encoding="utf-8").read():
                    if ord(ch) > 0x2000 and ord(ch) not in (0x200D, 0xFE0F) and not any(lo <= ord(ch) <= hi for lo, hi in covered):
                        missing.add(f"U+{ord(ch):04X} {ch} ({name})")
    assert not missing, sorted(missing)
