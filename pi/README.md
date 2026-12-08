# streaminc on the TV box (streamincOS)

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
  ↑ in the player: audio tracks, ↓: subtitles; the subtitle you choose (movie page → **Subtitles**, or **→** on
  an episode) is found and kept by the bridge; next episode. Video is decoded by the processor (H.264 and HEVC up
  to 1080p on a Pi 5; Settings → Hardware video decoding uses the Pi's decoder).
- **Live TV:** channels with now / next, CH+/CH− and the number keys, 16:9 picture by default (per channel:
  16:9, Zoom, As broadcast).
- **Updates** come from your bridge (Settings → Update), installed by apt: update the bridge with the newest
  `streaminc-source.zip` (or let it fetch apps from GitHub Releases), and the box offers the new version.
- Subtitle background (Dark box, Black box…) and size: the player's ⚙ menu.
- **Music** (when the bridge has the Music add-on): your library (Shuffle all, Search, Artists, albums, playlists),
  Now playing with synced lyrics, and with aurral **Discover** (Made for you, playlists, new releases, artist news,
  recommended / trending artists) and **Get new music** (find any artist or album, get it, follow artists).
  Music plays while you browse; a movie or Live TV replaces it.
- **What to watch**: everything, not only your server; movies or series, sorted, with genre / year / rating /
  streaming-service filters.
- On a title: a bigger **Cast & crew**, then **Trailers & extras** (YouTube, no account: played by mpv through
  yt-dlp, which streaminc keeps up to date), **More like this**, **More from this cast & crew**, the studio, the lead
  actor and the director, **Reviews** and the details.
- **Choose a release** to download (movie: the button; episode: →), this episode or the whole season.
- **Switch profile, Restart streaminc, Update the system, Restart / Turn off the box**: the button at the top right
  (→ past Settings, or Menu). **Update the system** runs `apt-get update` + `full-upgrade` (on the real system disk
  when it is protected) outside streaminc, shows the progress, and offers "Restart the box now" when an update needs
  a restart; the streaminc update from the bridge is offered there too.

## The easy way: flash streamincOS 1.0 (phase 3)

`streamincOS-1.0.0.img.xz` is Raspberry Pi OS Lite (64-bit, Debian 13) with streaminc already set up
(everything `streamincos setup` below does), plus a **protected system** like LibreELEC.

1. Raspberry Pi Imager → *Choose OS* → **Use custom** → pick `streamincOS-<version>.img.xz` → your SD card or SSD.
   In Imager's settings (⚙ / *Edit settings*) set a user name and password, Wi-Fi (if no network cable) and SSH.
   An 8 GB card or bigger.
2. Put it in the Pi and turn it on. The first start takes a minute longer and restarts once by itself
   (the data partition grows to the whole disk, the disk gets its own ID, protection turns on). Then streaminc
   opens: pair it with your bridge as usual.

**Protected system**: the system partition is read-only while the box runs; whatever changes it is kept in memory
and gone at the next start, so a power cut can't damage it. streaminc's settings, pairing and log are on their own
**data partition** (`/var/lib/streaminc`), which stays writable.

- **Updates**: streaminc updates from the bridge (Settings → Update) are written to the real system disk, then the
  box restarts. System and security updates run every night the same way, at 04:00 with a restart only if
  something changed, unless you choose otherwise on the bridge (setup page → **Control**: the time, install without
  restarting, or off); now: `sudo streamincos update`.
- **Changing the system yourself** (e.g. `apt install`, a new Wi-Fi network): on the bridge, Control →
  **Protected system: Off** (at the next restart, or right away), make the change, then set it back to **On**. Or on
  the box: `sudo streamincos protect off`, `sudo reboot`, make the change, then `sudo streamincos protect on` and
  `sudo reboot`. (Control's "Leave each box as it is" never touches what you set on the box.)
  `streamincos status` shows whether it is protected.

Build the image yourself (Linux, as root; on a PC also `qemu-user-static`):

```bash
sudo pi/image/build-image.sh 1.0.0 android/Streaminc-pi.deb ./out
```

## Install on your own Raspberry Pi OS (Raspberry Pi OS Lite 64-bit, "trixie", or Debian 13+)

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

- updates the system, and turns on **automatic system and security updates** every night (04:00, a restart only
  when an update needs one; the bridge's **Control** sets the time, or no restart, or off);
- **quiet boot** like LibreELEC: no rainbow screen, no boot text or cursor; the screen at 1080p and 512 MB video memory;
- on an SD card, keeps the system log in memory (less wear; on an SSD/NVMe HAT it stays on disk), and turns on the
  Pi's **watchdog** (a hung Pi restarts by itself);
- shows the **streaminc logo** while the box starts, then boots straight into streaminc (a desktop, if any, no
  longer starts at boot).

Then `sudo reboot`. Everyday: `streamincos status`, `streamincos logs`, `sudo streamincos update`,
`sudo streamincos restart`. The protected (read-only) system needs the data partition of the streamincOS image
(above).

## The remote

| TV remote (HDMI-CEC) / keyboard | in the menus | while a video plays | in Live TV |
|---|---|---|---|
| OK / Enter | choose | opens the bar (progress · ↺10 ▶ ↻10 · CC Audio ⚙ · Info Chapters); in the bar: press | the channel list |
| arrows | move (on a series: OK on a season opens its episodes; → on an episode: subtitles, or choose a release) | open the bar; in the bar: ←/→ move, ↓/↑ rows (↑ to the progress bar: ←/→ move the knob, it jumps there when you stop or on OK) | ↑/↓: other channels; ←: audio; →: subtitles |
| Back (Exit) / Esc | back | hide the bar / menu; else stop (your place is saved) | leave |
| CH+ / CH− | | 10 min forward / back | other channels |
| Menu / Info (Samsung keeps Menu for its e-Manual) | episode: as → | find more subtitles (over the playing movie) | picture: 16:9 / as broadcast |
| ⏯ ⏪ ⏩ ⏹ | | pause, 30 s back/forward, stop | |

Menus: ↑/↓ move, OK chooses, Back closes. **Find more subtitles…** (right under Off in the subtitles menu, or Menu)
searches every subtitle service set up on the bridge; the results open as a menu while the movie plays on.
Settings → Subtitles (e.g. Romanian) is shown by itself: the file's track, or the best one from the bridge.

CEC uses the kernel's own HDMI-CEC support (like LibreELEC, no libcec): at start streaminc introduces itself to
the TV as **streaminc**, asks the TV to switch to it, and loads its keymap
(`/usr/share/streaminc-tv/cec-keymap.toml`). If the TV's menu has "Anynet+ / SimpLink / Bravia Sync / HDMI-CEC",
turn it on. A USB or Bluetooth remote/keyboard works as well.

## Good to know

- **Control** (the bridge's setup page): when system updates run and whether the box may restart by itself, how
  often it retries when the bridge doesn't answer, and how much it keeps (pictures, details). The box picks it up
  when it connects and every 30 minutes, and reports what it did (connected, updates…) to the bridge's
  **activity log**.

- **Everything loads instantly**: pictures and information are kept on the box (`/var/lib/streaminc/cache`, on
  streamincOS the data partition): pictures once shown (up to 3 GB, the oldest go first), details for 3 days, and
  the whole library pre-loaded quietly after the box starts. If the bridge is slow or away, the box's copy shows.

- This box's settings, its key and its certificate are in `/var/lib/streaminc` (only the `streaminc` user can
  read them). Removing or even purging the package keeps them.
- "Unpair this box" in Settings forgets the bridge **on this box only**; nothing on the server is touched.
- Logs: `/var/lib/streaminc/streaminc.log` (`sudo tail -100 /var/lib/streaminc/streaminc.log`); start/stop events:
  `journalctl -u streaminc-tv`. Restart: `sudo systemctl restart streaminc-tv`.
  Back to the text login: `sudo systemctl disable --now streaminc-tv`.
- On a Raspberry Pi the install sets the screen to 1080p (like LibreELEC; smooth on 4K TVs, the TV upscales):
  `video=HDMI-A-1:1920x1080@60` is added once to `/boot/firmware/cmdline.txt` (backup next to it); reboot once.
  The bridge's **Control → TV picture** changes it on every box: 1080p, 4K (2160p), 720p or the TV's own
  resolution (from the next restart, or right away).

## For developers

```bash
python3 -m streaminc_tv --window        # from this folder, with PySide6, python-mpv, httpx, cryptography
python3 -m pytest -q tests               # the UI test needs xvfb-run, ffmpeg and libmpv
./build-deb.sh 0.38.0 ../android/Streaminc-pi.deb
```
