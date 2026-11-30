# streaminc

Self-hosted streaming for your own server: one **bridge** over Radarr, Sonarr, qBittorrent, Tvheadend and
Subsonic, with apps for **Android TV**, **phones**, **tablets**, **Windows**, **Linux** and a **Raspberry Pi TV box**
(streamincOS).

**Downloads:** the ready-built apps are on the [Releases](https://github.com/incorasolutions/streaminc/releases) page
(`Streaminc.apk` TV, `Streaminc-phone.apk`, `Streaminc-tablet.apk`, `Streaminc-Setup.exe` Windows,
`Streaminc-linux.deb`, `Streaminc-pi.deb` Raspberry Pi). The bridge runs from this source with Docker (below).

What it does:

* Home, Discover, Search, movie and series pages with cast, profiles (Who's watching, Kids, PIN), Continue watching
  and Watched shared on every device, users with their own invite code, Live TV and music.
* Search and discovery go through **Radarr** (movies) and **Sonarr** (series), which already search your indexers.
* Streams play in an **embedded player** (ExoPlayer/Media3 with FFmpeg audio). They can start while the torrent is still downloading.
* The video is read **directly from the Radarr/Sonarr/qBittorrent folders**. Nothing is copied to a cache and **nothing is ever deleted**: torrents keep seeding until *you* remove them in Radarr, Sonarr or qBittorrent.

```
 Android TV app ──HTTP (LAN)──► Streaminc bridge (Docker) ──► Radarr / Sonarr   (search, grab, import)
  (Compose for TV,                     │                   └─► qBittorrent      (piece progress, sequential)
   ExoPlayer)                          └── reads files (read-only mount) from your download + media folders
```

## Why a bridge?

The TV can't read your server's disks, and a file that is still downloading has holes in it.
The bridge is a small Python service that:

1. serves files over HTTP with seeking (Range requests),
2. **only sends a byte once qBittorrent reports its piece as downloaded**. The player buffers instead of reading garbage, so playback can start after a few MB, like Stremio,
3. makes sure the torrent downloads in order: it only *turns on* sequential mode and first/last-piece priority, and never turns them off. It also raises the wanted episode inside a season pack. This changes download **order** only; every file still downloads and seeds,
4. has **no delete endpoint at all**, and the compose example mounts your folders **read-only**.

## 1. Run the bridge

1. Copy the `bridge/` folder to your server.
2. In [`bridge/docker-compose.yml`](bridge/docker-compose.yml), change only the **left side of the folder lines**
   (your real download / movies / TV folders). No credentials go in this file.
3. Inside the `bridge` folder:

   ```bash
   docker compose up -d --build
   ```

4. Open **`http://YOUR-SERVER-IP:8787`** in a browser. On the setup page:
   * enter the Radarr, Sonarr and qBittorrent addresses and keys, and press **Test** on each,
   * optionally add a free **TMDB key** and pick your **country**. This enables the Netflix-style home screen,
   * press **Save settings**. The page then runs **Check folders**, which confirms the bridge can read real files
     from Radarr/Sonarr/qBittorrent. If it can't, it shows which path it looked at, so you can fix the folder mapping.

Settings are stored in `bridge/config/settings.json` and survive rebuilds and updates.
Changes apply immediately, with no restart. Environment variables (`RADARR_URL`, `QBIT_API_KEY`, …) still work
as starting values if you prefer them.

### Home screen (TMDB)

With a TMDB key (free at themoviedb.org → Settings → API), the TV home screen shows:

* a large **Pick of the day** banner that rotates,
* **Top 10 today**, **In cinemas now** and **Coming soon to cinemas** for your country,
* **Popular on Netflix / Disney+ / Prime Video / Max / Apple TV+ / …**: three services per day, rotating,
* **Because you watched …**, built from what's in your library,
* daily-rotating **genre rows**, **Hidden gems**, **New episodes today** and **Binge-worthy classics**,
* **More like this** on every movie and series page.

Rows change every day. Without a TMDB key you still get **Radarr recommends** and your own library.

## 2. Make sure the *arr stack keeps seeding

These are settings in your existing apps. The bridge never deletes anything, but Radarr/Sonarr can, so check:

* **Radarr and Sonarr → Settings → Download Clients → your qBittorrent → "Remove Completed": OFF.**
  (On = they delete the torrent after import once seeding limits are met.)
* **Settings → Media Management → "Use Hardlinks instead of Copy": ON.** The imported library file and the seeding torrent file are then the same data on disk, with no double space usage. Downloads and media must be on the same filesystem.
* **qBittorrent → Options → BitTorrent → Seeding limits:** none, or "Pause torrent" (not "Remove torrent").

## 3. Install the TV app

The ready-built APK is `android/Streaminc.apk`. Install it one of these ways:

* `adb connect TV_IP` then `adb install -r Streaminc.apk` (enable *Developer options → USB/Network debugging* on the TV), or
* copy it to a USB stick / use the "Send files to TV" app and open it with a file manager.

On first launch, enter the bridge address, e.g. `http://192.168.1.10:8787`.

To build it yourself: open `android/` in Android Studio (or run `./gradlew assembleRelease`). The output is `app/build/outputs/apk/release/app-release.apk`.

### Or a Raspberry Pi on the TV (streamincOS)

`android/Streaminc-pi.deb` is streaminc for a Raspberry Pi with Raspberry Pi OS Lite 64-bit (or any Debian 13 box):
`sudo apt install ./Streaminc-pi.deb`, and the Pi boots straight into streaminc, driven by the TV remote over
HDMI-CEC. No Java: Python, Qt Quick and mpv from Debian. See [`pi/README.md`](pi/README.md).

## How it plays

| Situation | What happens |
|---|---|
| File already imported by Radarr/Sonarr | **Play** starts instantly from the library file |
| Not downloaded | **Play (best match)** asks Radarr/Sonarr to search and grab using your quality profile. **Choose stream** lists every release your indexers return (quality, size, seeders) and you pick one, like Stremio |
| Downloading | Playback starts once ~5% of the first 32 MB is ready. While watching, it waits for pieces as needed |
| Finished | Radarr/Sonarr import it as usual (hardlink). The torrent keeps seeding. The app plays the library file from then on |

Series: opening a series that isn't in Sonarr shows **Show episodes**. This adds it to Sonarr with *monitor: none*, so nothing downloads until you pick an episode. Picking one monitors only that episode.

**Downloads** shows Radarr/Sonarr queues with progress, plus everything qBittorrent is seeding with ratio.

## Several libraries (e.g. Movies + Kids movies)

Every Radarr/Sonarr **root folder** is a library: for example `/movies` + `/kids-movies` and `/tv` + `/kids-tv`.

* The home screen shows one row per folder (Movies, Kids movies, Series, Kids series).
* When you add something new, the detail page shows **Save to: Movies | Kids movies**. Family titles (Animation or
  Family genre, or ratings like G, PG, TV-Y, TV-G) are pre-selected for the folder whose name contains
  *kids / children / copii / family / desene / animation*. Downloads are imported by Radarr/Sonarr into that folder.
* Titles already in a library get **Move to …** (press twice to confirm). Radarr/Sonarr move the files; on the same
  disk this is a rename, so the hardlinked torrent keeps seeding.
* Mount every root folder into the bridge (one volume line each); **Check folders** tests a file from each one.

## Clean up duplicates (hardlink tool)

If your Movies/Series folders contain **copies** of files that are also in the torrent downloads folder,
[`tools/dedupe_hardlinks.py`](tools/dedupe_hardlinks.py) replaces each copy with a hardlink to the torrent file,
so the file is stored once, qBittorrent keeps seeding it, and Radarr/Sonarr see no change (same path, same name).

* Dry run by default; nothing changes without `--apply`.
* Only files that are identical byte for byte are linked; nothing is deleted.
* Different releases of the same title are only reported, never touched.
* Needs downloads and media on the **same disk** (otherwise it tells you).

Run it on the server, or with Docker, mounting the **common parent folder once** (hardlinks fail across two
separate volume mounts, even on the same disk):

```bash
docker run --rm -it -v /mnt/media:/mnt/media -v "$PWD/tools:/tools:ro" python:3.13-slim \
  python /tools/dedupe_hardlinks.py --downloads /mnt/media/downloads \
  --library /mnt/media/movies --library /mnt/media/series
```

Use your own folders: `/mnt/media` is the common parent of your downloads and libraries, and each library
folder gets its own `--library` (e.g. `--library "/mnt/media/kids movies"`). Quote paths that contain spaces.

Read the summary, then run the same command with `--apply` at the end.

## Adding subtitle services

**Built in:** OpenSubtitles v3, and the Romanian sites **RegieLive**, **Titrari.ro**, **Subtitrari-noi.ro**
(tick them on the setup page) and **Subs.ro** (paste your free API key). Press **Test sources** to see what each
finds from your server. The Romanian site support is based on how the GPL-2 Kodi add-ons by *Sarsailă*
(repository.sarsaila) query those sites. Thanks!

**Without code:** any *Stremio subtitle add-on* works. Open the bridge setup page
(`http://SERVER:8787`) → **Subtitles** box → paste the add-on's `manifest.json` URL, one per line → Save.
OpenSubtitles v3 is there by default; for Romanian, the community "Subs.ro Subtitles" add-on (free subs.ro API key)
is a good extra.

**With code (your own site or API):**

1. Copy `bridge/app/providers/example_provider.py` to e.g. `bridge/app/providers/my_site.py`.
2. Implement `search(q)`. You get the IMDb id, season/episode, title, year, video file name and wanted languages,
   and you return `Found(url, lang, label)` items. Override `download()` only if a plain GET isn't enough.
3. Register it in `bridge/app/providers/__init__.py`: `CUSTOM_PROVIDERS = [MySiteProvider]`.
4. `docker compose up -d --build`.

The bridge handles zip files, Windows-1250 → UTF-8, the Romanian ș/ț fix, caching and sorting
(your language first, best filename match first). The TV app needs no change.

## Fast stream start

For "Play" to start within seconds of a new download, qBittorrent must download **in order**:

* Radarr and Sonarr → Settings → Download Clients → qBittorrent (Show Advanced) → **Sequential Order: ON** and
  **First and Last First: ON**. (The setup page's *Seeding safety* check tells you if they're off.)
* Pick releases with plenty of seeders in *Choose stream*. Speed is limited by the swarm.

## More indexers with Prowlarr

Streaminc searches through Radarr and Sonarr, so indexers added in **Prowlarr** appear automatically in
*Choose stream* and *Play*. In Prowlarr: **Settings → Apps** → add Radarr and Sonarr with **Sync Level: Full Sync**.
No change in Streaminc is needed.

## Remote control

Works with IR, Bluetooth and **HDMI-CEC** remotes (the player registers a media session, so CEC play/pause/stop reach it).

| Key | While playing |
|---|---|
| Play / Pause / Play-Pause | play or pause |
| Stop | save position and go back |
| Fast-forward / Rewind | +30 s / −10 s |
| OK (controls hidden) | pause/resume and show the progress bar |
| ◀ / ▶ (controls hidden) | −10 s / +30 s and show the progress bar |
| ▲ / ▼ | show the progress bar |
| Menu or Captions, or the CC button | subtitles |

## Subtitles

The CC button opens a panel with **Off**, the subtitle tracks **inside the video file**, and **online subtitles**.
Online subtitles come from Stremio subtitle add-ons. **OpenSubtitles v3** is built in and needs no account; it also
carries many RegieLive Romanian uploads. Add more add-ons on the bridge setup page, for example the
"Subs.ro Subtitles" add-on (free subs.ro API key). Downloads are converted to UTF-8 SRT (Romanian diacritics fixed)
and cached in `bridge/config/subtitles`.

In the TV app go to **Settings → Subtitles**, choose your language (e.g. Română), and leave
**Download subtitles automatically** on. When a video has no subtitles in your language, the best online match
loads by itself.

RegieLive itself has no API and blocks automated access, so it can't be queried directly.

## Limitations

* **Streaming while downloading needs qBittorrent.** It's the client whose API exposes piece progress. With another client, or Usenet, titles play once imported.
* Seeking far ahead during a download waits until qBittorrent reaches that point. qBittorrent downloads sequentially and can't prioritise an arbitrary position.
* Video decoding is done by the TV's hardware. If a stream won't play (some TVs and HEVC/10-bit/Dolby Vision), choose another release. Audio formats like DTS/TrueHD are decoded in software via FFmpeg.
* Built for a trusted home network: plain HTTP, optional shared key.

## Development

```bash
cd bridge && pip install -r requirements.txt pytest pytest-asyncio && pytest -q
```

The bridge tests cover path mapping, episode matching inside season packs, piece-gated Range streaming, timeouts, the API flows, and that no DELETE route exists.

## License

MIT, see [LICENSE](LICENSE).
