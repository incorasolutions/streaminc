"""streamincOS setup on a pretend Pi (real Raspberry Pi OS boot files), commands printed instead of run: what it
changes, that it backs up, and that running it twice changes nothing more."""
import os
import shutil
import subprocess

import pytest

PI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(PI, "debian", "streamincos")

CMDLINE = ("console=serial0,115200 console=tty1 root=PARTUUID=ed4ce559-02 rootfstype=ext4 fsck.repair=yes rootwait "
           "cfg80211.ieee80211_regdom=RO ds=nocloud;i=rpi-imager-1796036153967\n")
CONFIG = """# For more options and information see http://rptl.io/configtxt
dtparam=audio=on
camera_auto_detect=1
display_auto_detect=1
auto_initramfs=1
dtoverlay=vc4-kms-v3d
max_framebuffers=2
disable_fw_kms_setup=1
arm_64bit=1
disable_overscan=1
arm_boost=1

[cm4]
otg_mode=1

[all]
"""
FSTAB = """proc            /proc           proc    defaults          0       0
PARTUUID=ed4ce559-01  /boot/firmware  vfat    defaults          0       2
PARTUUID=ed4ce559-02  /               ext4    defaults          0       1
"""


def pretend_pi(tmp_path):
    root = tmp_path / "pi"
    (root / "boot/firmware").mkdir(parents=True)
    (root / "etc").mkdir()
    (root / "boot/firmware/cmdline.txt").write_text(CMDLINE)
    (root / "boot/firmware/config.txt").write_text(CONFIG)
    (root / "etc/fstab").write_text(FSTAB)
    return root


def run(root, *args, dev="/dev/mmcblk0p2"):
    return subprocess.run(["bash", TOOL, *args], env={**os.environ, "STREAMINCOS_ROOT": str(root), "STREAMINCOS_DRY": "1",
                                                     "STREAMINCOS_ROOTDEV": dev},
                          capture_output=True, text=True, check=True).stdout


def test_setup_changes_backs_up_and_repeats_safely(tmp_path):
    root = pretend_pi(tmp_path)
    out = run(root, "setup")
    cmd = (root / "boot/firmware/cmdline.txt").read_text()
    assert cmd.count("\n") == 1 and cmd.startswith(CMDLINE.strip())                    # still one line, nothing lost
    for word in ("video=HDMI-A-1:1920x1080@60", "video=HDMI-A-2:1920x1080@60", "quiet", "loglevel=3",
                 "logo.nologo", "vt.global_cursor_default=0", "consoleblank=0"):
        assert f" {word}" in cmd, word
    cfg = (root / "boot/firmware/config.txt").read_text()
    assert "dtoverlay=vc4-kms-v3d,cma-512" in cfg and "\ndtoverlay=vc4-kms-v3d\n" not in cfg
    assert "disable_splash=1" in cfg and cfg.count("disable_overscan=1") == 1            # an existing line is kept once
    assert "[cm4]\notg_mode=1" in cfg                                                    # the rest untouched
    fstab = (root / "etc/fstab").read_text()
    assert "/               ext4    defaults,noatime" in fstab and "vfat    defaults          0" in fstab
    for f in ("boot/firmware/cmdline.txt", "boot/firmware/config.txt", "etc/fstab"):    # originals kept
        assert (root / (f + ".before-streamincos")).read_text() == {"boot/firmware/cmdline.txt": CMDLINE,
                                                                    "boot/firmware/config.txt": CONFIG, "etc/fstab": FSTAB}[f]
    assert "Storage=volatile" in (root / "etc/systemd/journald.conf.d/streamincos.conf").read_text()
    assert "RuntimeWatchdogSec=15" in (root / "etc/systemd/system.conf.d/streamincos-watchdog.conf").read_text()
    upg = (root / "etc/apt/apt.conf.d/52streamincos-unattended").read_text()
    assert "Debian-Security" in upg and 'Automatic-Reboot-Time "04:00"' in upg
    assert "RUN: systemctl enable streaminc-tv.service" in out and "full-upgrade" in out
    assert "RUN: systemctl set-default multi-user.target" in out
    assert "RUN: plymouth-set-default-theme -R streaminc" in out and "install -y -q plymouth" in out   # boot logo
    assert " splash" in cmd and "plymouth.ignore-serial-consoles" in cmd
    assert (root / "var/lib/streaminc/streamincos-setup").exists()
    # again: nothing new, the first backups stay the originals
    before = {f: (root / f).read_text() for f in ("boot/firmware/cmdline.txt", "boot/firmware/config.txt", "etc/fstab")}
    run(root, "setup")
    assert {f: (root / f).read_text() for f in before} == before
    assert (root / "boot/firmware/cmdline.txt.before-streamincos").read_text() == CMDLINE


def test_a_video_line_the_owner_set_is_kept(tmp_path):
    root = pretend_pi(tmp_path)
    (root / "boot/firmware/cmdline.txt").write_text(CMDLINE.strip() + " video=HDMI-A-1:3840x2160@30\n")
    run(root, "setup")
    cmd = (root / "boot/firmware/cmdline.txt").read_text()
    assert "video=HDMI-A-1:3840x2160@30" in cmd and "video=HDMI-A-1:1920x1080@60" not in cmd


def test_help_and_shell_check():
    r = subprocess.run(["bash", TOOL], capture_output=True, text=True)
    assert r.returncode == 1 and "sudo streamincos setup" in r.stdout
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", "-S", "warning", TOOL], check=True)
    else:
        pytest.skip("shellcheck not installed")


def test_on_an_ssd_the_log_stays_on_disk(tmp_path):
    """A Pi on an NVMe SSD HAT: no wear worry, the system log is kept (useful after a restart)."""
    root = pretend_pi(tmp_path)
    out = run(root, "setup", dev="/dev/nvme0n1p2")
    assert "SSD" in out and not (root / "etc/systemd/journald.conf.d/streamincos.conf").exists()
    assert "dtoverlay=vc4-kms-v3d,cma-512" in (root / "boot/firmware/config.txt").read_text()   # the rest as on an SD card


def test_protect_on_and_off(tmp_path):
    """streamincOS image: the system disk is read-only while it runs (overlayroot), the data partition is not."""
    root = pretend_pi(tmp_path)
    out = run(root, "protect", "on")
    cmd = (root / "boot/firmware/cmdline.txt").read_text()
    assert cmd.startswith("overlayroot=tmpfs:recurse=0 ") and cmd.count("\n") == 1     # recurse=0: data stays writable
    assert "RUN: systemctl enable streamincos-update.timer" in out
    assert 'Unattended-Upgrade "0"' in (root / "etc/apt/apt.conf.d/53streamincos-protected").read_text()
    run(root, "protect", "on")
    assert (root / "boot/firmware/cmdline.txt").read_text().count("overlayroot=") == 1   # twice changes nothing
    assert "from the next start: protected" in run(root, "protect", "status")
    out = run(root, "protect", "off")
    assert (root / "boot/firmware/cmdline.txt").read_text() == CMDLINE
    assert not (root / "etc/apt/apt.conf.d/53streamincos-protected").exists()
    assert "disable streamincos-update.timer" not in out     # updates go on (the bridge's Control says when)


def test_image_build_keeps_the_log_in_memory(tmp_path):
    root = pretend_pi(tmp_path)
    subprocess.run(["bash", TOOL, "setup"], env={**os.environ, "STREAMINCOS_ROOT": str(root), "STREAMINCOS_DRY": "1",
                                                "STREAMINCOS_ROOTDEV": "/dev/loop0", "STREAMINCOS_IMAGE": "1"},
                   capture_output=True, text=True, check=True)
    assert "Storage=volatile" in (root / "etc/systemd/journald.conf.d/streamincos.conf").read_text()


def test_updates_from_the_bridge_go_to_the_real_disk_when_protected():
    s = open(os.path.join(PI, "debian", "install-update")).read()
    assert "/media/root-ro" in s and "streamincos install-deb /run/streaminc-update.deb" in s
    units = os.path.join(PI, "debian")
    assert "OnCalendar=*:0/15" in open(os.path.join(units, "streamincos-update.timer")).read()
    fb = open(os.path.join(units, "streamincos-firstboot.service")).read()
    assert "Before=streaminc-tv.service" in fb and "ConditionPathExists=!/var/lib/streaminc/streamincos-firstboot" in fb


def test_update_from_the_menu_writes_its_progress(tmp_path):
    import json
    root = pretend_pi(tmp_path)
    out = run(root, "update", "--menu")
    assert "apt-get update" in out and "apt-get full-upgrade" in out and "systemctl reboot" not in out
    st = json.loads((root / "var/lib/streaminc/os-update.json").read_text())
    assert st["state"] == "done" and st["restart"] is False and st["message"] == "Everything is up to date."
    (root / "run").mkdir()
    (root / "run/reboot-required").write_text("")
    run(root, "update", "--menu")
    st = json.loads((root / "var/lib/streaminc/os-update.json").read_text())
    assert st["restart"] is True and "needs a restart" in st["message"]


def test_nightly_update_writes_no_menu_status(tmp_path):
    root = pretend_pi(tmp_path)
    run(root, "update", "--nightly")
    assert not (root / "var/lib/streaminc/os-update.json").exists()


def test_clock_kept_across_restarts(tmp_path):
    import time
    root = pretend_pi(tmp_path)
    run(root, "clock", "save")
    saved = int((root / "var/lib/streaminc/clock").read_text())
    assert abs(saved - time.time()) < 5
    assert "date -u -s" not in run(root, "clock", "restore")          # the clock is fine: left alone
    (root / "var/lib/streaminc/clock").write_text(str(int(time.time()) + 400 * 86400))
    out = run(root, "clock", "restore")                               # the box woke up in the past: moved forward
    assert "RUN: date -u -s @" in out and "last known time" in out
    (root / "var/lib/streaminc/clock").write_text("garbage")
    assert "date -u -s" not in run(root, "clock", "restore")


def test_system_updates_follow_the_bridges_control(tmp_path):
    """The timer looks every 15 minutes; the update runs once a day from the chosen time (bridge → Control)."""
    import datetime as dt
    import json
    root = pretend_pi(tmp_path)
    data = root / "var/lib/streaminc"
    data.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now()
    soon = (now - dt.timedelta(minutes=5)).strftime("%H:%M")
    later = (now + dt.timedelta(hours=5)).strftime("%H:%M")
    (data / "os-updates.conf").write_text(f"mode=off\ntime={soon}\n")
    assert "off" in run(root, "update", "--scheduled")
    (data / "os-updates.conf").write_text(f"mode=install\ntime={later}\n")
    assert "apt-get" not in run(root, "update", "--scheduled")                  # not its time yet
    (data / "os-updates.conf").write_text(f"mode=install\ntime={soon}\n")
    out = run(root, "update", "--scheduled")
    assert "apt-get update" in out and "reboot" not in out.replace("sudo reboot", "")
    last = json.loads((data / "os-update-last.json").read_text())
    assert last["state"] == "done" and last["how"] == "scheduled"
    assert "apt-get" not in run(root, "update", "--scheduled")                  # once a day
    (data / "os-update-day").write_text("2000-01-01")
    (data / "os-updates.conf").write_text(f"mode=restart; rm -rf /\ntime={soon}\n")   # anything odd: the default
    out = run(root, "update", "--scheduled")
    assert "apt-get update" in out and "rm -rf" not in out


def test_apt_timer_left_to_streamincos(tmp_path):
    root = pretend_pi(tmp_path)
    out = run(root, "setup")
    conf = (root / "etc/apt/apt.conf.d/52streamincos-unattended").read_text()
    assert 'APT::Periodic::Unattended-Upgrade "0";' in conf and "streamincos-update.timer" in out
    timer = open(os.path.join(os.path.dirname(TOOL), "streamincos-update.timer")).read()
    assert "OnCalendar=*:0/15" in timer
    assert "--scheduled" in open(os.path.join(os.path.dirname(TOOL), "streamincos-update.service")).read()


def test_protection_follows_the_bridges_control(tmp_path):
    import json
    root = pretend_pi(tmp_path)
    data = root / "var/lib/streaminc"
    data.mkdir(parents=True, exist_ok=True)
    (data / "os-update-day").write_text("2999-01-01")                  # no update now, only the protection check
    cmd = root / "boot/firmware/cmdline.txt"
    (data / "os-updates.conf").write_text("mode=restart\ntime=04:00\nprotect=keep\n")
    run(root, "update", "--scheduled")
    st = json.loads((data / "os-protect.json").read_text())
    assert (st["now"], st["next"], st["wanted"]) == ("off", "off", "keep") and "overlayroot" not in cmd.read_text()
    (data / "os-updates.conf").write_text("mode=off\nprotect=on\nprotect_restart=next\n")
    out = run(root, "update", "--scheduled")                         # also when updates are off
    assert "overlayroot=tmpfs" in cmd.read_text() and "reboot" not in out
    assert json.loads((data / "os-protect.json").read_text())["next"] == "on"
    run(root, "update", "--scheduled")                                # already on: nothing changes twice
    assert cmd.read_text().count("overlayroot=") == 1
    (data / "os-updates.conf").write_text("protect=off\nprotect_restart=now\n")
    out = run(root, "update", "--scheduled")                         # running unprotected already: no restart needed
    assert "overlayroot" not in cmd.read_text() and "reboot" not in out
    (data / "os-updates.conf").write_text("protect=on\nprotect_restart=now\n")
    out = run(root, "update", "--scheduled")                         # "right away": the box restarts into it
    assert "overlayroot=tmpfs" in cmd.read_text() and "RUN: systemctl reboot" in out
    (data / "os-updates.conf").write_text("protect=on; reboot\n")       # anything odd: keep
    run(root, "update", "--scheduled")
    assert json.loads((data / "os-protect.json").read_text())["wanted"] == "keep"


def test_screen_follows_the_bridges_control(tmp_path):
    import json
    root = pretend_pi(tmp_path)
    data = root / "var/lib/streaminc"
    data.mkdir(parents=True, exist_ok=True)
    (data / "os-update-day").write_text("2999-01-01")
    cmd = root / "boot/firmware/cmdline.txt"
    run(root, "setup")
    proc = tmp_path / "proc-cmdline"
    proc.write_text(cmd.read_text())                                  # this start used 1080p

    def sched():
        return subprocess.run(["bash", TOOL, "update", "--scheduled"], env={**os.environ, "STREAMINCOS_ROOT": str(root),
                              "STREAMINCOS_DRY": "1", "STREAMINCOS_ROOTDEV": "/dev/mmcblk0p2",
                              "STREAMINCOS_PROC_CMDLINE": str(proc)}, capture_output=True, text=True, check=True).stdout
    (data / "os-updates.conf").write_text("mode=off\nscreen=keep\n")
    sched()
    st = json.loads((data / "os-screen.json").read_text())
    assert (st["now"], st["next"]) == ("1080p", "1080p")
    (data / "os-updates.conf").write_text("mode=off\nscreen=2160p\nprotect_restart=next\n")
    out = sched()
    line = cmd.read_text()
    assert line.count("\n") == 1 and "video=HDMI-A-1:3840x2160@60 video=HDMI-A-2:3840x2160@60" in line
    assert "1920x1080" not in line and "quiet" in line and "reboot" not in out
    st = json.loads((data / "os-screen.json").read_text())
    assert (st["now"], st["next"]) == ("1080p", "2160p")
    (data / "os-updates.conf").write_text("mode=off\nscreen=auto\nprotect_restart=now\n")
    out = sched()
    assert "video=" not in cmd.read_text() and "RUN: systemctl reboot" in out and "screen auto" in out
    run(root, "setup")                                               # setup again: the bridge's choice stays
    assert "video=" not in cmd.read_text()
