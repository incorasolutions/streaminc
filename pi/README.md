# streaminc on the TV box (streamincOS, phase 1)

streaminc for a **Raspberry Pi** (or any Debian box) plugged into the TV: it boots straight into streaminc and
the TV remote drives it over HDMI (CEC). It's the same streaminc as on your TV, phone, tablet and PCs: same bridge,
same profiles, and Continue watching / Watched carry over between devices.

**No Java.** It's Python + Qt Quick (PySide6) for the menus and the **mpv** player program for video, all from
Debian's own packages, so `apt` keeps them, and the rest of the system, up to date with Debian's security updates.
On the TV both run inside **cage**, a small kiosk display server: streaminc full screen, and mpv full screen on top
of it while a video plays (the way Pi media players play video).

## What it does

- **Pairing:** at home with the bridge's address + key, or with an **invite code**, also **from outside**
  (`https://your-name:8788` + code). After that the connection is the bridge's secure port, at home or away.
- **Who's watching:** profiles, Kids profiles (no downloads), the PIN when leaving a Kids profile.
- **Home:** Continue watching, Recently added, your movies and series, and the Discover rows.
- **Search** with an on-screen keyboard (a USB/Bluetooth keyboard works too).
- **Movie and series pages** with Cast & crew (actor pages), seasons and episodes.
- **Play / Resume / Download & play:** downloads start through the bridge (never a second copy of something
  already on the server or downloading) and playback starts by itself once it's ready.
- **Player (mpv):** your preferred dub is chosen automatically (Settings, or the bridge's household language);
  ↑ in the player: audio tracks, ↓: subtitles; the subtitle you choose (movie page → **Subtitles**, or **Menu** on
  an episode) is found and kept by the bridge; next episode. Video is decoded by the processor (H.264 and HEVC up
  to 1080p on a Pi 5; Settings → Hardware video decoding uses the Pi's decoder).
- **Live TV:** channels with now / next, CH+/CH− and the number keys, 16:9 picture by default (per channel:
  16:9, Zoom, As broadcast).
- **Updates** come from your bridge (Settings → Update), installed by apt: update the bridge with the newest
  `streaminc-source.zip` (or let it fetch apps from GitHub Releases), and the box offers the new version.
- Subtitle background (Dark box, Black box…) and size: the player's ⚙ menu.
- **Switch profile, Restart streaminc, Restart / Turn off the box**: the button at the top right (→ past Settings,
  or Menu).

## Install (Raspberry Pi OS Lite 64-bit, "trixie", or Debian 13+)

1. Flash **Raspberry Pi OS Lite (64-bit)** with Raspberry Pi Imager (set Wi-Fi/SSH there if you like), boot it.
2. Copy `Streaminc-pi.deb` to the Pi (or download it from your bridge: it is in the update zip, `android/` folder) and:

```bash
sudo apt install ./Streaminc-pi.deb
```

apt pulls in everything it needs. On a Pi without a desktop, streaminc starts right away and on every boot,
on the TV, instead of the text login. On a machine with a desktop it doesn't take over; start it with:

```bash
streaminc-tv --window
```

## streamincOS: make the Pi a streaminc box (phase 2)

On a fresh **Raspberry Pi OS Lite 64-bit** (Debian 13), after installing the package:

```bash
sudo streamincos setup
```

Safe to run again; every file it changes is backed up next to it (`*.before-streamincos`). It:

- updates the system, and turns on **automatic security updates** from Debian every night (a restart at 04:00 only
  when an update needs one);
- **quiet boot** like LibreELEC: no rainbow screen, no boot text or cursor; the screen at 1080p and 512 MB video memory;
- on an SD card, keeps the system log in memory (less wear; on an SSD/NVMe HAT it stays on disk), and turns on the
  Pi's **watchdog** (a hung Pi restarts by itself);
- shows the **streaminc logo** while the box starts, then boots straight into streaminc (a desktop, if any, no
  longer starts at boot).

Then `sudo reboot`. Everyday: `streamincos status`, `streamincos logs`, `sudo streamincos update`,
`sudo streamincos restart`. A fully read-only system comes with the ready-made image (phase 3), which can give your
settings their own partition.

## The remote

| TV remote (HDMI-CEC) / keyboard | in the menus | while a video plays | in Live TV |
|---|---|---|---|
| OK / Enter | choose | opens the bar (↺10 ▶ ↻10 · CC Audio ⚙ · Info Chapters); in the bar: press | the channel list |
| arrows | move | open the bar; in the bar: ←/→ move, ↓/↑ rows | ↑/↓: other channels; ←: audio; →: subtitles |
| Back (Exit) / Esc | back | hide the bar / menu; else stop (your place is saved) | leave |
| CH+ / CH− | | 10 min forward / back | other channels |
| Menu / Info | episode: subtitles | find more subtitles (over the playing movie) | picture: 16:9 / as broadcast |
| ⏯ ⏪ ⏩ ⏹ | | pause, 30 s back/forward, stop | |

Menus: ↑/↓ move, OK chooses, Back closes. **Find more subtitles…** (right under Off in the subtitles menu, or Menu)
searches every subtitle service set up on the bridge; the results open as a menu while the movie plays on.
Settings → Subtitles (e.g. Romanian) is shown by itself: the file's track, or the best one from the bridge.

CEC uses the kernel's own HDMI-CEC support (like LibreELEC, no libcec): at start streaminc introduces itself to
the TV as **streaminc**, asks the TV to switch to it, and loads its keymap
(`/usr/share/streaminc-tv/cec-keymap.toml`). If the TV's menu has "Anynet+ / SimpLink / Bravia Sync / HDMI-CEC",
turn it on. A USB or Bluetooth remote/keyboard works as well.

## Good to know

- This box's settings, its key and its certificate are in `/var/lib/streaminc` (only the `streaminc` user can
  read them). Removing or even purging the package keeps them.
- "Unpair this box" in Settings forgets the bridge **on this box only**; nothing on the server is touched.
- Logs: `/var/lib/streaminc/streaminc.log` (`sudo tail -100 /var/lib/streaminc/streaminc.log`); start/stop events:
  `journalctl -u streaminc-tv`. Restart: `sudo systemctl restart streaminc-tv`.
  Back to the text login: `sudo systemctl disable --now streaminc-tv`.
- On a Raspberry Pi the install sets the screen to 1080p (like LibreELEC; smooth on 4K TVs, the TV upscales):
  `video=HDMI-A-1:1920x1080@60` is added once to `/boot/firmware/cmdline.txt` (backup next to it); reboot once.
- Coming next: a ready `streamincOS.img` to flash (with a read-only system).

## For developers

```bash
python3 -m streaminc_tv --window        # from this folder, with PySide6, python-mpv, httpx, cryptography
python3 -m pytest -q tests               # the UI test needs xvfb-run, ffmpeg and libmpv
./build-deb.sh 0.38.0 ../android/Streaminc-pi.deb
```
