# streaminc on the TV box (streamincOS, phase 1)

streaminc for a **Raspberry Pi** (or any Debian box) plugged into the TV: it boots straight into streaminc and
the TV remote drives it over HDMI (CEC). It's the same streaminc as on your TV, phone, tablet and PCs: same bridge,
same profiles, and Continue watching / Watched carry over between devices.

**No Java.** It's Python + Qt Quick (PySide6) and the mpv player, all from Debian's own packages, so `apt`
keeps them, and the rest of the system, up to date with Debian's security updates.

## What it does

- **Pairing:** at home with the bridge's address + key, or with an **invite code**, also **from outside**
  (`https://your-name:8788` + code). After that the connection is the bridge's secure port, at home or away.
- **Who's watching:** profiles, Kids profiles (no downloads), the PIN when leaving a Kids profile.
- **Home:** Continue watching, Recently added, your movies and series, and the Discover rows.
- **Search** with an on-screen keyboard (a USB/Bluetooth keyboard works too).
- **Movie and series pages** with Cast & crew (actor pages), seasons and episodes.
- **Play / Resume / Download & play:** downloads start through the bridge (never a second copy of something
  already on the server or downloading) and playback starts by itself once it's ready.
- **Player (mpv):** your preferred dub is chosen automatically (Settings, or the bridge's household language), audio
  tracks, subtitles (the file's own, or downloaded through the bridge and remembered), next episode.
- **Live TV:** channels with now / next, CH+/CH− and the number keys, 16:9 picture by default (per channel:
  16:9, Zoom, As broadcast).
- **Updates** come from your bridge (Settings → Update), installed by apt.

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

## The remote

| TV remote (HDMI-CEC) / keyboard | streaminc |
|---|---|
| arrows | move |
| OK / Enter | choose; in the player: pause / play |
| Back (Exit) / Esc | back; in the player: stop (where you were is saved) |
| ← / → in the player | 10 s back / forward (hold: 30 s) |
| ↑ or Menu in the player | audio & subtitles |
| CH+ / CH−, ↑ / ↓ in Live TV | other channels; digits: a channel number |
| OK in Live TV | channel list; Menu / Info / → : picture (16:9 · Zoom · As broadcast) |
| play / pause / stop, ⏪ ⏩ | as expected |

CEC uses the kernel's own HDMI-CEC support (like LibreELEC, no libcec): at start streaminc introduces itself to
the TV as **streaminc**, asks the TV to switch to it, and loads its keymap
(`/usr/share/streaminc-tv/cec-keymap.toml`). If the TV's menu has "Anynet+ / SimpLink / Bravia Sync / HDMI-CEC",
turn it on. A USB or Bluetooth remote/keyboard works as well.

## Good to know

- This box's settings, its key and its certificate are in `/var/lib/streaminc` (only the `streaminc` user can
  read them). Removing or even purging the package keeps them.
- "Unpair this box" in Settings forgets the bridge **on this box only**; nothing on the server is touched.
- Logs: `journalctl -u streaminc-tv`. Restart: `sudo systemctl restart streaminc-tv`.
  Back to the text login: `sudo systemctl disable --now streaminc-tv`.
- Coming next: a script that turns a fresh Pi into streamincOS (read-only system, quiet boot), then a ready
  `streamincOS.img` to flash.

## For developers

```bash
python3 -m streaminc_tv --window        # from this folder, with PySide6, python-mpv, httpx, cryptography
python3 -m pytest -q tests               # the UI test needs xvfb-run, ffmpeg and libmpv
./build-deb.sh 0.38.0 ../android/Streaminc-pi.deb
```
