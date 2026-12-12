# Streaminc changelog

Every release has a git tag and a patch file in [`patches/`](patches/) with the exact changes since the previous
release. Apply a patch to your own copy with `git apply patches/<file>.patch`.

**Version numbers from streamincOS 1.0 on** (all apps, the bridge and the OS): **1.0** plus a counter per section,
raised by every release that changes that section (kept in [`VERSION.json`](VERSION.json); `tools/version.py`):

| | section |
|---|---|
| **v.** | movies / video |
| **s.** | series |
| **t.** | TV (Live TV) |
| **m.** | music |
| **b.** | base: settings and the shared interface |
| **os.** | the streamincOS system part |

Shown as `1.0 · v.0000 s.0000 t.0000 m.0000 b.0001 os.0000`; packages, tags and the update manifest use
`1.0-v0000.s0000.t0000.m0000.b0001.os0000` (it sorts after every 0.x version). The Windows installer, which takes
numbers only, is `1.0.N` (N = the counters added up).

**From v2.0 on** the bridge and the TV box carry one plain number: **2.0**, then **2.0.1, 2.0.2 …** for fixes and
**2.1** for the next bigger update (`python3 tools/version.py release 2.0.1`). The phone, tablet, TV and PC apps keep
their 1.0 numbers until they are rebuilt.

Before 1.0, releases were **0.x.y** (x = features, y = fixes); on 2026-11-21 the even earlier 1.0.0 … 2.4.0 were
renumbered to v0.1.0 … v0.11.0.

---

## v2.0 (2026-12-12): streamincOS v2.0

Bridge and TV box (streamincOS). The Android TV, phone, tablet and PC apps are unchanged. Every new TV box feature
can be switched off for all boxes in the setup page → Control → "streamincOS v2.0 features".

**Home**
- A calm line under the top bar: "Good evening, Ana · ↓ 2 downloading · 1 series has new episodes".
- New rows: **New episodes for you** (only series this profile watches), **Because you watched …** (the newest
  film you finished, a ♥♥ wins, "not for me" never counts) and **Start now, see when it ends** (each film's end time).
- ✓ (on your server) and ↓ (can be fetched) marks on posters.
- **Edit Home**: ☰ Menu on a row moves it up or down, hides it, or brings everything back. Kept per profile on the
  bridge, so every box shows the same Home.

**Details**
- "ends 22:41" beside the length (from where you left off), who at home has seen it (hidden from Kids profiles),
  "Where you left off" for a series, "Part of a collection · you have N of M".
- Versions and extras: the file's picture and sound (4K, HDR, Atmos, size, languages) and an **Extras on your server**
  row (making-of, deleted scenes… from the film's Extras / Featurettes / Behind The Scenes folders).
- **Rate** it yourself: 👍 I like it, ♥♥ love it, 👎 not for me (per profile).
- **⋯ More → Delete from the server** (owner only, asked twice, never from a Kids profile). The files go to Radarr's /
  Sonarr's **Recycle bin**; if the Recycle bin is off, nothing is deleted and the box says how to turn it on.
- A series page starts on its seasons again (↑ reaches Rate and More).

**Episodes**: an UP NEXT tag, no spoilers further on (no picture and no story for episodes you haven't reached),
"airs tomorrow / in 5 days".

**Player**
- Subtitles: Romanian first, the one **matched to this very file** (✓ this file, by the file's fingerprint) before
  "other release"; with no Romanian at all, the English one **translated on the fly** (needs a LibreTranslate server:
  setup page → Subtitle translation).
- ⚙: **Night sound** (loud scenes softer, voices clearer), **★ Save this moment**, **📱 Continue on another screen**
  (saves where you are; Resume on the phone or another box).
- The chapter's name beside the time; **Still watching?** after 3 episodes played in a row by themselves.

**Live TV**: channel **groups** (Tvheadend's channel tags; zapping stays in the group), a colour per kind of programme,
and a **programme card** (→ or ☰): Watch, ● Record this, ●● Record every time it's on, ● Record next, ■ Stop
recording. Recordings go to Tvheadend's DVR on your server.

**New: Downloads** in the top bar: what's downloading (progress, time left), your requests (OK opens the title) and
what the server is seeding (ratio, upload speed).

**Search, Person, What to watch**: recent searches, "You've seen N of these" and your server's titles first on a
person's page, 🎲 **Pick for me**.

**Look** (Control): a soft tap sound on each key (off by default; needs `alsa-utils`, now a dependency), the calm
tint, motion on/off, the welcome greeting. The "trailer behind the Home banner" option is gone: the box plays video
in mpv, full screen, never behind the banner.

**Bridge**: `/api/watch` keeps rates, moments and the Home layout per profile; `/api/watch/household`;
`POST /api/{movie|series}/{id}/delete`; `/api/live/record`; channel groups and programme kinds from Tvheadend;
subtitle file fingerprints; `?translate=ro` on subtitle files; `/api/movie/{id}/versions` and `/stream/extra/…`.
Music mixes (Daily Mix, Discover Weekly) from the earlier saved work are included.

---

## 1.0 · v.0013 (2026-12-11): Graphics-card transcoding removed

- **Transcoding is back to the processor only**, exactly as in v.0011: the graphics-card support of v.0012 (VAAPI /
  NVENC), its Control choice "Who does the work", the status line and the extra drivers in the bridge image are
  removed. Transcoding for slow connections itself is unchanged.
- If you added `/dev/dri` or `gpus: all` to your `docker-compose.override.yml` for v.0012, you can take it out again
  (it does no harm if left).

## 1.0 · v.0012 (2026-12-11): Transcoding on the graphics card

- **The bridge transcodes on the graphics chip** when it has one: Intel Quick Sync / AMD (VAAPI) or NVIDIA (NVENC),
  decoding there too. Almost no processor load, and several films at once. Without one, the processor does it as
  before.
- **Control > Streaming quality > Who does the work:** Automatic (default: tries the graphics chip once with a
  one-second test, else the processor), Intel / AMD, NVIDIA, or the processor only. The setup page shows what does
  the work now and how many films are transcoding.
- **Safe fallback:** if the graphics chip fails on a film, that piece is made again on the processor at once and the
  processor keeps the work until Control changes. Both are written to the activity log (kind "transcoding").
- **Setup:** the bridge image now has the Intel / AMD drivers. Give the container the chip in your
  `docker-compose.override.yml`: `devices: ["/dev/dri:/dev/dri"]` (Intel / AMD), or the NVIDIA Container Toolkit
  and `gpus: all` (see `docker-compose.override.example.yml`), then `docker compose up -d --build`.

## 1.0 · t.0001 (2026-12-11): Subtitles on live TV in the phone and tablet apps

- **CC on the live TV banner (phone and tablet):** the channel's subtitle tracks (DVB subtitles, and closed
  captions where the channel has them) with their language, and **Off**. The choice is remembered: the next channel's
  track in the same language comes on by itself, and so does the next time you watch. "CC ✓" shows they're on.
- Teletext subtitles aren't shown yet: Android's player can't draw teletext.

## 1.0 · v.0011 b.0018 (2026-12-09): Transcoding for slow connections

- **Streaming quality, in the bridge's Control → Streaming quality:** away from home (mobile data, a friend's Wi-Fi)
  and at home, choose between **the original file** and a smaller copy at **8 Mbit/s (1080p), 4 Mbit/s (1080p),
  2 Mbit/s (720p) or 1 Mbit/s (480p)**. The default is 4 Mbit/s away and the original at home.
- **What the copy is:** the bridge's ffmpeg makes it while you watch. It is HLS: H.264 video with stereo AAC sound, in
  6-second pieces. Seeking works anywhere, because the whole film is listed up front and a jump ahead restarts ffmpeg
  there.
- **What it keeps:** the copy uses your preferred audio language (the device's own choice, else the household's).
  HDR is tone-mapped to normal colours. Films still downloading and Watch & burn work too. The pieces are kept in a
  temporary folder, never next to your files, and deleted 90 seconds after nobody watches. At most 3 films transcode
  at once.
- **Every app follows it:** the TV box, TV, phone, tablet, Windows and Linux. Each knows whether it is connected at
  home or away.
- **The cost:** the bridge's processor works about one core per film at 1080p. Subtitles inside the file aren't
  carried into the copy; downloaded subtitles still work.

## 1.0 · v.0010 b.0017 (2026-12-09): The TV's refresh rate follows the film

- **Automatic frame rate on the TV box:** when a film, episode or live channel starts, the TV switches to the video's
  own refresh rate at the same resolution: 23.976, 24, 25, 50 or 59.94 Hz, or twice the video's rate (29.97 →
  59.94 Hz) when the TV has no exact one. Motion is smooth, with no judder from showing 24 frames a second at 60 Hz.
  23.976 and 24 are told apart. The player waits, paused, while the TV changes mode (at most 8 seconds). The TV's own
  rate comes back when playback stops. Trailers and YouTube leave the TV as it is. It uses `wlr-randr`, a new
  dependency apt installs with the update. In the bridge's **Control → TV boxes → TV refresh rate while a film,
  episode or channel plays** you can pick "Leave the TV as it is" instead.
- **HDR:** HDR films and series still play tone-mapped to normal colours (SDR). The kiosk display server (cage, on
  wlroots 0.18 in Debian 13) can't switch the TV into HDR yet; the setup page says so too.

## 1.0 · b.0016 (2026-12-09): Screensaver and sleep timer on the TV box; a lighter bridge

- **Screensaver** on the TV box: after a while without the remote, your films and series one by one, films and
  series taking turns. Each shows its big picture slowly moving, the poster, the title, year · genres · rating and a
  few lines of the story. It also shows the time, and the song when music plays. An empty library shows what's
  popular instead. The first key only closes it. It never shows over a film or series that is playing. Set it in
  the bridge's **Control → TV boxes → Screensaver after (minutes)**: 10 by default, 0 = off.
- **Sleep timer** in the box's player: ⚙ Settings → **Sleep timer**: 15, 30, 45 minutes, 1 hour, 1½ hours, or
  **At the end of this one** (no Up next). A ☾ note on the bar shows it, and a warning comes a minute before the end.
  When it ends, the box saves where you were, stops, and turns the TV off over HDMI-CEC. **Control → TV boxes → When
  the player's sleep timer ends** can make it only stop playing instead.
- **Fix: high CPU on the server since b.0014.** Since b.0014 the bridge asked Sonarr for its last 500 history records
  together with each record's whole series, which is heavy for Sonarr. When Sonarr was slow to answer, every Home
  and library load on every device asked again. Now the bridge asks only for the few series that got something new.
  A slow Sonarr is asked again after 2 minutes, and the collections row after 30 minutes, not on every load.

## 1.0 · v.0009 b.0015 (2026-12-08): Collections

- **Complete the collection** on Home: collections you've started (at least one film on your server) with films
  still missing, closest to complete first, e.g. *Mission: Impossible Collection · 5 of 8 on your server*.
  Which collections you have comes from Radarr; the films, posters and dates from TMDB (kept a week).
- **A collection's page** (TV, phone, tablet, Windows, Linux, TV box): every film in release order, which are on
  your server, which are still to come (*Coming 2027-05-21*), and **↓ Get the N missing**. Every missing film
  that's already out is added to Radarr and searched for, one request each (they show under your requests). Films
  not out yet are never asked for, and nothing is ever removed.
- **On a movie's page**: a row with the rest of its collection, led by *The whole collection* (*2 missing* /
  *✓ complete*), which opens the page.
- Who can use **Get the missing**: like any request (not Kids profiles, not watch-only accounts). Logged in the
  activity log.
- **Control → Home rows**: *Complete the collection* can be moved or hidden like the others.
- TV box tests: the remote-driven walk-through now runs to its end (it stopped at 90 s before), and checks the
  collection page too.

## 1.0 · b.0014 os.0007 (2026-12-08): Just arrived and This week on Home, NEW badges

- **Just arrived** (first on Home): episodes and movies that came to your server in the last 3 days, one card per
  series, marked **NEW**, e.g. *Severance · S02E04–E05 · Yesterday*. From Sonarr's history and Radarr's files.
- **This week**: episodes airing and movies coming out (digital, on disc, in cinemas) in the next 7 days, soonest
  first, e.g. *Andor · Today · S01E03* (marked **TODAY**). From Sonarr's and Radarr's calendars: nothing from the
  internet.
- **TV box**: when something new arrives while Home is open (checked every 10 minutes), a message says so:
  *"✨ Severance S02E05 is ready to watch"*.
- Badges and captions on every app's cards (TV, phone, tablet, Windows, Linux, TV box); your series also show
  *New · Season 3* where they got new episodes.
- **Control → Home rows**: both rows can be moved or hidden like the others. A saved order keeps them first;
  other new rows still join at the end.
- **Bridge page**: wider (1120 px), and table buttons such as **Revoke** no longer break over several lines.

## 1.0 · b.0013 os.0007 (2026-12-08): Pairing from outside in Control

- **Control → Pairing**: who can pair a new device from outside your home.
  - **Only invited people** (the default, as before): your own devices pair at home; invited people can redeem
    their code and pair from anywhere.
  - **Everyone**: your own devices can pair from outside too (with your key).
  - **Nobody**: every device pairs at home, and invite codes can only be redeemed at home.
- Devices already paired keep connecting from anywhere whatever you pick. Changes are written to the activity log.
- Bridge only: the apps are unchanged; the TV box package is rebuilt with the new version number only.

## 1.0 · b.0012 os.0007 (2026-12-08): Ports in Control

`1.0-v0008.s0008.t0000.m0001.b0012.os0007` — the bridge, every app (Android TV, phone, tablet, Windows, Linux) and the TV box.

- **Control → Ports**:
  - **Secure port your devices use at home** (8788): what the bridge tells devices. With Docker, change the
    left side of the mapping in `docker-compose.yml` (e.g. `"9443:8788"`) and set this to 9443.
  - **Secure port the bridge listens on** (8788, inside its container): the bridge moves to the new port at once,
    no restart. It can't be the plain port.
  - The **plain port** (the setup page, 8787 inside) belongs to Docker: the page shows the one you opened it on and
    the docker-compose line to change. The port from outside is still **Remote access → port forwarded on your
    router**.
- **Devices follow a new secure port by themselves.** Apps and TV boxes now learn it every time they connect, not
  only when they pair. When the old port doesn't answer at home, they ask the bridge on the plain address, take the
  new port and connect straight away. Nobody pairs again.
- The changes are in the activity log. Settings: `secure_port` (`SECURE_PORT`) and `secure_listen` (`TLS_PORT`).

## 1.0 · b.0011 os.0006 (2026-12-08): App updates source in Control

`1.0-v0008.s0008.t0000.m0001.b0011.os0006` — the bridge only; the apps and the TV box are unchanged.

- **Control → App updates for your devices come from**:
  - the bridge's update zip and GitHub Releases, the newest of the two (as before, the default);
  - only the bridge's update zip;
  - only GitHub Releases;
  - nowhere: no app updates are offered.
  With "only the update zip" or "nowhere", the 6-hourly GitHub check doesn't run either.
- **Hold back app updates for**: Android TV, phone, tablet, Windows (installer or zip), Linux, TV box. A
  held-back app isn't offered and its file can't be downloaded from the bridge until you untick it.
- The App updates section shows where updates come from and what is held back. Changes are in the activity log.
- Settings: `app_updates_source` (`APP_UPDATES_SOURCE`: both / bridge / github / off) and `app_updates_hold`
  (`APP_UPDATES_HOLD`, e.g. `pi,tv`).

## 1.0 · b.0010 os.0006 (2026-12-08): TV picture resolution in Control

`1.0-v0008.s0008.t0000.m0001.b0010.os0006` — the bridge and the TV box (streamincOS); the apps are unchanged.

- **Control → TV picture**, for the TV boxes:
  - **Leave each box as it is** (the default; 1080p from the install).
  - **1080p**: smooth on 4K TVs too, the TV upscales.
  - **4K (2160p, 60 Hz)**: a Pi 4 or 5 and a 4K TV.
  - **720p**.
  - **The TV's own resolution**: no fixed mode.
- It takes effect the same way as the protected system: at the box's next restart, or right away (the box
  restarts by itself only when it is needed). That setting is now called "A protection or screen change takes
  effect".
- The box changes `video=` in `/boot/firmware/cmdline.txt` (still one line, backed up once) within 15 minutes.
  Installing the package or running `streamincos setup` again no longer puts 1080p back over the bridge's choice.
- The activity log shows each box's picture, e.g. "TV picture: 1080p now, 2160p from the next restart", under the
  new "screen" filter.

## 1.0 · b.0009 os.0005 (2026-12-08): Protected system in Control

`1.0-v0008.s0008.t0000.m0001.b0009.os0005` — the bridge and the TV box (streamincOS); the apps are unchanged.

- **Control → Protected system**, for the TV boxes:
  - **Leave each box as it is** (the default): what you set on the box with `streamincos protect` stays.
  - **On**: the system is read-only while the box runs, so a power cut can't damage it. Only on the
    streamincOS image, which has the data partition; elsewhere the box refuses and says why in the log.
  - **Off**: so you can change the system yourself, for example over SSH.
- **When it takes effect**: at the box's next restart (you choose when), or right away (the box restarts by
  itself, which stops what is playing). It only restarts when the change needs one.
- The box applies the setting within 15 minutes of picking it up. This is done by streamincos's own timer (as
  root); no new rights were given to the streaminc app.
- The activity log shows each box's state, e.g. "Protected system: on now, off from the next restart". A box
  that can't follow the setting shows a warning with the reason.

## 1.0 · b.0008 os.0004 (2026-12-08): Home rows in Control

`1.0-v0008.s0008.t0000.m0001.b0008.os0004` — the bridge only; the apps and the TV box are unchanged (they show the new order by themselves).

- **Control → Home rows**: the Discover rows on Home, for every app and everyone.
  - Put them in any order (↑ ↓) and show or hide each one (the checkbox).
  - **Back to the default order** resets the list.
  - Rows that come several times move and hide together: the 3 streaming services, the 3 movie genres, the 2
    series genres, the 2 "Because you watched".
  - Your own rows (Continue watching, Recently added, your library) always come first, in each app.
- Shows at once after Save settings (applied on every request; nothing is rebuilt). Rows added in later
  versions appear in their usual place until you move them.
- The change is in the activity log. Setting: `home_rows` (`HOME_ROWS`), e.g. `gems,providers,-top10`
  (`-` = hidden).

## 1.0 · b.0007 os.0004 (2026-12-08): Control and the activity log

`1.0-v0008.s0008.t0000.m0001.b0007.os0004` — the bridge and the TV box (streamincOS); the apps are unchanged.

**Control** (setup page): what the bridge and the TV boxes do by themselves, in one place. It applies after
Save settings, without a restart.
- **Certificates**: the lifetime of new certificates (1–10 years, 10 by default) and how long before its end the
  bridge renews its own certificate (365 days).
- **Bridge**:
  - how often the intro/credits pass checks the whole library (12 hours; 0 = off);
  - the daily library scan time (03:30, or off);
  - filling missing posters and plots from TMDB (on/off);
  - the 6-hourly GitHub check for new apps (on/off; **Check** still works by hand).
- **TV boxes**:
  - system and security updates: install and restart when needed (default), install without ever restarting by
    itself (the box's menu offers the restart), or off (only from the box's menu);
  - the time, 04:00 by default; a box that was off then still updates within 3 hours;
  - how often the box retries when the bridge doesn't answer (15 s);
  - pictures kept on the box (3 GB) and details (3 days).
  - Boxes pick the settings up when they connect and every 30 minutes.
  - The updates now run from streamincOS's own timer on every box, protected or not, instead of apt's nightly
    one. A box set up before this is switched over when this version installs.

**Activity log** (under Control), newest first, filtered by source, kind or level:
- **Bridge**: starts, certificate renewals, certificates signed from a request, devices paired / revoked /
  restored, users revoked / restored, settings saved (names only for keys and passwords), intro/credits passes,
  library scans, app update checks.
- **TV boxes**: started and connected (secure or not, the address, and how many tries failed first, with the last
  error), and every system update's result (from the menu or scheduled).
- Kept in `/config/activity.jsonl` (the newest 5000 entries), never anything secret.
- API (bridge key): `GET /api/log`; devices report with `POST /api/log`.

## 1.0 · b.0006 os.0003 (2026-12-08): The box reconnects by itself after a restart; certificates you control

`1.0-v0008.s0008.t0000.m0001.b0006.os0003` — the bridge and the TV box (streamincOS); the apps are unchanged.

**TV box: no more "Can't reach your bridge" after a restart.**
- Cause: the Raspberry Pi has no clock battery. Right after it starts, its clock is behind until it reaches the
  internet, so the bridge's certificate looked "not valid yet". The box then fell back to the home-only address
  (`http://…:8787`), which doesn't answer from outside, and showed that address.
- The box now checks the bridge against the CA it pinned when pairing, without the date (it is your own CA). It
  connects at once, whatever the clock says.
- The box also keeps its clock across restarts (saved every hour and at shutdown on the data partition, restored
  early at boot), so it starts close to the right time even before the network is up.
- The pairing is never lost. The box retries quietly for 90 seconds and then every 15 seconds by itself; when the
  bridge answers, streaminc opens. The error names the secure address (`https://…:8788`), and **Change bridge**
  pre-fills it.

**Certificates (bridge).** Everything stays local: the bridge's own certificate authority, nothing sent to the internet.
- **Renewed by themselves**: the bridge's certificate and its revocation list last 10 years. With less than a year
  left they are renewed at start and checked daily; the names are kept. Paired devices notice nothing (they trust
  the CA, which lasts 20 years).
- A paired device stays in until you **Revoke** it: its certificate's end date (or a device with a wrong clock)
  doesn't lock it out. Revoking still works at once.
- **Sign a certificate request (CSR)**: in the setup page, under Secure connection. Paste a request made on your
  own machine (the private key never leaves it), choose **Client** (passes the secure port; the bridge key or a
  user's key is still needed behind it) or **Server** (for one of your own services, with extra names / IPs), and
  the validity (up to 10 years). The certificate + CA downloads at once. It is listed with the devices: Revoke /
  Restore. **Download the CA certificate** to trust them elsewhere.
  API: `POST /api/certificates/sign`, `GET /api/certificates/ca.pem` (bridge key).

## 1.0 · b.0005 os.0002 (2026-12-08): Update the system from the box's menu

`1.0-v0008.s0008.t0000.m0001.b0005.os0002` — the TV box (streamincOS) only; the bridge and the apps are unchanged.

- **Box menu → Update the system** (the button at the top right, or Menu): runs the system and security updates now
  — `apt-get update` and `full-upgrade`, on the real system disk when the system is protected — in the background,
  outside streaminc, so you can keep watching. The page shows the progress ("Installing 12 updates…") and the result.
- **Restart only if needed**: when an update needs a restart (a new kernel, or a protected system), "Restart the box
  now" appears with the focus on it — one OK restarts. Nothing restarts by itself from the menu; the nightly 04:00
  update still restarts on its own only when it has to.
- The streaminc update from the bridge is offered on the same page when there is one.
- Safe by design: the box may only start that one helper (`/usr/lib/streaminc-tv/os-update`, no arguments, its own
  sudoers file so upgrading keeps your existing one); a second update while one runs is refused.

## 1.0 · v.0008 s.0008 (2026-12-08): intros skipped and Up next on the TV box, the whole library analyzed by itself

`1.0-v0008.s0008.t0000.m0001.b0004.os0001` — the bridge and the TV box; the apps are unchanged (they get the better detection from the bridge).

- **TV box: intros and recaps are skipped** — the box now uses what the bridge knows (the file's chapters, your
  markers, automatic detection); before, it didn't ask at all. Settings → Intros, credits & next episode: skipped by
  themselves (default, "Intro skipped" shows), a Skip button (OK to skip, 10 s), or always played. Go back into an
  intro on purpose and it plays.
- **TV box: Up next at the credits** — a card with a 10-second countdown and the next episode's name; OK plays it
  now, Back keeps watching the credits. The episode you leave counts as watched. A file the bridge hadn't analyzed
  yet is asked about again half way, so the credits work on the first watch too.
- **Detection works with any ffmpeg** (bridge): without Chromaprint (most ffmpeg builds outside the Docker image,
  e.g. in an LXC) detection used to switch itself off silently. Now a built-in fingerprint (numpy only, matched at
  4 sub-phases so frames of different files line up) is used instead; tested on lossy MP3 copies too.
- **The whole library, automatically** (bridge): 5 minutes after start and then twice a day every season and movie
  is queued; what you start watching jumps ahead, new downloads within 3 hours, the rest at the lowest priority.
  Settings → Intros… → "Find intros & credits for the whole library now" does it at once.
- **Short seasons**: a season with one or two episodes is compared with the episodes of the seasons next to it.
- **Movies get their credits** (the long dark ending, last 15 minutes, keyframes only so it's quick).
- **Shows what's wrong**: the TV box page shows the bridge's progress (files known, what it's working on, waiting)
  and a warning when the bridge can't open your files (e.g. a missing path mapping) instead of failing silently.

## 1.0 · v.0007 s.0007 b.0004 (2026-12-07): a new TV box home — what's hot first, what's coming, no empty tiles

`1.0-v0007.s0007.t0000.m0001.b0004.os0001` — the bridge and the TV box; the apps are unchanged (they get the new
rows, pictures and IMDb search from the bridge).

- **TV box home, redesigned**: a big banner on top that cycles through today's hot titles every 9 s (◀ ▶ to flip,
  OK to open, a dot per title), labelled 🔥 HOT RIGHT NOW, ✓ ON YOUR SERVER or ⏳ COMING <date>. Under it the hot
  rows come first — Trending today, New episodes today, In cinemas now, New on streaming this week, Trending series
  today, Trending series this week, New series, Most anticipated movies, Upcoming series, Coming soon to cinemas —
  then "Recently added on your server", the other discovery rows, and your movies / series at the bottom.
- **What's coming** (bridge, every device): two new home rows, **Most anticipated movies** and **Upcoming series**
  — the most awaited titles out in the next 12 months, worldwide (not only the cinema release in your region), so
  far-off titles show up. Add them now; they download when they're out. Cards now carry the release date.
- **Search by IMDb**: type or paste an IMDb id or link (`tt…`) in search and you get exactly that title.
- **No more empty tiles** (bridge, every device): any movie or series — on your server, in search or on a details
  page — that Radarr / Sonarr has no poster, backdrop or plot for gets them from TMDB (by TMDB, TVDB or IMDb id),
  kept in the bridge's metadata folder. The library never waits more than a few seconds for this; whatever is left
  fills in the background and is there next time.

## 1.0 · v.0006 s.0006 (2026-12-07): subtitles grouped by service, Romanian first, the last one remembered

`1.0-v0006.s0006.t0000.m0001.b0003.os0001` — the bridge and the TV box; the apps are unchanged (they get the new
order from the bridge).

- **Grouped by service** (bridge, every device): by language (yours first), then by service — Subs.ro, Titrari.ro,
  RegieLive, Subtitrari-noi.ro, OpenSubtitles, then the others — best match to the file first inside each.
- **TV box subtitles page**: a header per group ("Română · Subs.ro"), ✓ on the one in use (the list opens on it).
  In the player's list the service comes first.
- **Remembered**: the automatic subtitle (the first of the best service, no longer "the first in the list") is now
  saved, and so is any bridge subtitle you switch to in the player — stop and come back to the same movie / episode
  and the same subtitle is loaded.
- **Romanian first by default** (TV box): Settings → Subtitles starts at "ro,en" (Romanian, then English).

## 1.0 · v.0005 s.0005 (2026-12-03): Watch & burn — ⚡ Fastest, slow indexers out, a downloaded burn shows as there

`1.0-v0005.s0005.t0000.m0001.b0003.os0001` — the bridge (every app gets it from there) and the TV box; the apps are
unchanged.

- **A downloaded burn shows as there**: the movie / episode page asked only Radarr / Sonarr, so a burn that had
  downloaded looked "not on the server". Now its status is the burn's (downloading / ready, **Play**), on every
  device, and the usual stream plays it. Watching it to the end in any app (or marking it watched) burns it.
- **⚡ Fastest** (first in the Watch & burn list, every device): the best 3 releases download at once; after 45 s, or
  as soon as one has enough to start, the one that got furthest is kept and the others are deleted (only the burn's
  own downloads). Playing settles it at once.
- **Slow indexers and dead torrents leave the list**: the bridge remembers how each burning indexer's downloads did
  (races and single picks; `/config/burn-indexers.json`). An indexer that was slow 3 times without ever being fast
  enough is left out, and so are torrents with no seeders, as long as there's anything better. Indexers that did
  well rank higher.
- **Waiting screen (TV box)**: download speed, seeds and peers (and "trying 3 releases" during a race), as in
  Kodi's Torrenter.
- Inspired by Torrenter (Kodi): its own streaming engine isn't needed (the bridge already plays while downloading);
  its buffering screen and its "pick the best source" idea are what streaminc took.

## 1.0 · b.0003 (2026-12-03): YouTube on the TV box

`1.0-v0004.s0004.t0000.m0001.b0003.os0001` — the TV box; the bridge only carries the version; the apps are unchanged.

- **YouTube** in the top bar (between Music and Settings): search with the on-screen keyboard, results as
  thumbnails (title, channel, views, length), OK plays the video in the player (its bar for seeking, Back stops).
  No account and no API key: yt-dlp on the box (the same weekly-updated copy as the trailers). Opens on your last
  search.
- Its own page and its own play call: the trailers (TrailerPage, playTrailer) are unchanged; a test checks it.
- **Not shown on Kids profiles** (YouTube isn't filtered for children). Settings → "YouTube in the top bar" hides it
  for everyone.

## 1.0 · v.0004 s.0004 m.0001 (2026-12-03): the search keyboard works with the remote; menus don't run away

`1.0-v0004.s0004.t0000.m0001.b0002.os0001` — the TV box; the bridge only carries the version; the apps are unchanged.

- **Search keyboard (movies & series, music)**: → / ← now move between the keys (they used to jump straight to the
  results, or do nothing), ↑ moves up a row and only leaves for the top bar from the top row, ↓ on the bottom row
  stays on the keyboard, so **Search** (bottom right) can be reached. → past the right edge goes to the results.
- **Player menus (subtitles, audio, settings…) and the bar no longer run away**: over HDMI-CEC the TV's "button
  released" can come late and the key was repeated ~40 times a second. Now a held key steps once, then (after 0.6 s)
  at most 5 times a second, in the player and in every screen; OK / Back / Menu never repeat.

## 1.0 · v.0003 s.0003 (2026-12-01): Watch & burn with Transmission

`1.0-v0003.s0003.t0000.m0000.b0002.os0001` — the bridge (and the TV box package, same version); the apps are unchanged.

- **Transmission** is now a burn download client (setup page → Watch & burn → "Download client for burns":
  Transmission, Deluge or the bridge's qBittorrent; address like `http://192.168.1.10:9091`, user / password if
  Transmission has them, **Test Transmission**). The bridge adds the release itself (its default download folder),
  downloads it in playback order (Transmission 4.1+), turns seeding off (ratio 0), plays it while it downloads and
  removes it with its data after you've watched it — only its own burns, as before.
- The label / category is optional with Transmission too (Transmission 3+ labels).

## 1.0 · v.0002 s.0002 (2026-12-01): Watch & burn fixes — the bridge adds the release to Deluge itself

`1.0-v0002.s0002.t0000.m0000.b0002.os0001` — the bridge (and the TV box package, same version); the TV / phone /
tablet / PC apps are unchanged (`…b0002.os0000`).

- **"Prowlarr2 /search → 500: Unknown method (DelugeProxy)"**: Prowlarr2's own Deluge client calls Deluge's Label
  plugin, which answers "Unknown method" when the plugin is off. The bridge now downloads the release from Prowlarr2
  (a .torrent or a magnet link) and adds it to Deluge (or qBittorrent) itself, into its default download folder, and
  knows its hash right away. The label is set only when the Label plugin is on. Prowlarr2's own grab stays as the
  fallback.
- **Only releases of this title**: indexers answer a text search with look-alikes ("Boston Blue S02E02" for The Rookie
  S02E02). The list now shows only releases whose name spells the title as whole words.
- `tools/version.py bump … --server`: raise sections for a bridge / TV box-only change without offering app updates.

## 1.0 · os.0001 (2026-12-01): every symbol shows on the TV box ("NO GLYPH" gone)

`1.0-v0001.s0001.t0000.m0000.b0002.os0001` — the TV box (Pi) and the bridge; the TV / phone / tablet / PC apps stay
`…os0000` (unchanged).

- **TV box**: 🔥 (Watch & burn), 🔊, ⏮ ⏭ ⏹ and a few others showed as a "NO GLYPH" box: a plain Raspberry Pi OS
  only has the DejaVu fonts. The package now brings **Noto Color Emoji**, and the three symbols neither font has
  (⌕ ⏻ ＋) are replaced (🔍 ☰ +). A test checks every symbol on the box's screens is covered.
- `tools/version.py`: an **os.**-only release keeps the apps on the version they were built with (no update offered
  for an app that didn't change).

## 1.0 · v.0001 s.0001 b.0002 (2026-12-01): 🔥 Watch & burn on every device

`1.0-v0001.s0001.t0000.m0000.b0002.os0000` — all apps and the bridge.

- **🔥 Watch & burn** (movies **v.**, series **s.**): watch a movie or just one episode straight from a release,
  without keeping it — not added to your library, **never seeding**, and **deleted afterwards**: as soon as you've
  watched it (credits / 95%), or 48 hours after you last played it if you stopped halfway (so you can resume).
  - Every device: **Choose a release** has a **🔥 Watch & burn** tab (episodes: This episode · Whole season ·
    Watch & burn; movies: Download · Watch & burn), and movies have a **🔥 Watch & burn** button. Pick a release:
    it plays as soon as the beginning is there.
  - The releases come from **Prowlarr2** (your burning indexers). Prowlarr2 grabs it with its **own download
    client — Deluge** (or the bridge's qBittorrent); the bridge logs in to Deluge's Web UI, finds the download (by
    its hash, or the newest with the burn label), plays it in order while it downloads (first and last pieces
    first), turns seeding off (stop at ratio 0) and removes it with its data when it's burned.
  - Safety: the bridge only ever deletes its **own burns** — never a download Radarr or Sonarr handles, never one
    with another label/category; your library and your seeding torrents are never touched. The list of burns is kept
    in `/config/burn.json`, so a restart doesn't forget what to clean up.
- **Bridge setup page** (**b.**): a **Watch & burn (Prowlarr2)** section — Prowlarr2's address and API key, the
  download client for burns (**Deluge**: Web UI address and password; or qBittorrent) and an optional label, with
  **Test Prowlarr2** and **Test Deluge**. Deluge must see the same download folder as the bridge. Watch & burn shows on the devices only when it's set
  up (and for invited users who may download).

## 1.0 · b.0001 (2026-12-01): every app gets its pictures from the bridge; the new version numbers

`1.0-v0000.s0000.t0000.m0000.b0001.os0000` — all apps and the bridge.

- **The TV, phone, tablet and PC apps get their pictures from the bridge** (its metadata folder, Emby-style) instead
  of the internet, like the TV box: posters, backgrounds, cast photos, episode stills — over your home network,
  with the device's key and secure connection. Older bridges ignore the request and the apps load from the internet
  as before.
- **New version numbers** (above): 1.0 plus a counter per section — v. movies, s. series, t. TV, m. music,
  b. base and settings, os. streamincOS. This release is a base change: **b.0001**.
- The bridge is now `1.0-v0000.s0000.t0000.m0000.b0001.os0000` (update it with the zip as usual); every app and
  the TV box package carry the same version. streamincOS 1.0.0 boxes get it through Settings → Update.

## v0.50.0 (2026-12-01): the library's metadata kept on the bridge, like Emby (bridge + Pi)

- **Bridge: a metadata folder like Emby's** (`/config/metadata`, next to settings.json): every TMDB answer (details,
  cast, ratings, More like this, reviews, people…) and every picture (posters, backgrounds, cast photos, episode
  stills from TMDB / TheTVDB) is kept on the server. TMDB answers survive bridge restarts and are still used when
  TMDB is slow or away; pictures are fetched from the internet once and then served by the bridge (`/img/…`).
- **Library scan**: a minute after the bridge starts and every night at about 03:30 the bridge goes through every
  movie and series and fetches all of it, a little at a time (a lot of data the first time, then only what's new).
  The setup page has a **Library metadata** section with the progress and **Scan now**.
- **The TV box gets its pictures from the bridge** (asked with a header; on top of the box's own copy). The TV,
  phone, tablet and PC apps keep the internet addresses for now; they get the faster, saved TMDB answers.
- The bridge program is now 0.50.0 (update it with the zip as usual); the phone, tablet, TV and PC apps stay 0.40.1.

## v0.49.1 (2026-12-01): pictures fast again; All episodes opens the series' page (Pi)

- **Pictures load fast again**: in 0.49.0 every new internet picture went one by one through the box's relay, and
  the library pre-loading started right when Home was loading its own pictures. Internet pictures are fetched by the
  screen directly again (as before) and a copy is saved in the background; pre-loading starts a minute after the
  box starts and only works while you aren't browsing. Pictures already on the box stay instant.
- **All episodes** (on an episode from Continue watching) opens the series' page — seasons, cast and all — with that
  episode's season selected; OK opens its episodes with the remote on your episode.
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.49.0 (2026-12-01): everything kept on the box, loads instantly; the bottom of pages fully visible (Pi)

- **Pictures and information kept on the box** (`/var/lib/streaminc/cache`; on streamincOS the data partition, kept
  across restarts and updates): posters, backgrounds, photos and covers (the bridge's and the internet's) are saved
  the first time they show and then load from the box (up to 3 GB, the oldest go first). Cast, ratings, More like
  this, reviews, people and albums come from the box for 3 days; the library, Home's rows and title pages ask the
  bridge first and use the box's copy when the bridge is slow or away.
- **The library is pre-loaded**: after the box starts it quietly fetches every title's poster, background and
  details, a little at a time, so even titles never opened load instantly.
- **Bottom of pages**: the episode page (from Continue watching) has the series' Details at the end and scrolls all
  the way down on its last row; Home, Music and the searches have room under their last row, so it shows whole.
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.48.0 (2026-12-01): ratings everywhere; a richer episode page; All episodes lands on the episode (Pi)

- **Ratings**: IMDb, Rotten Tomatoes, Metacritic, Letterboxd… (the bridge's MDBList key) and TMDB as badges — on the
  home page for the title you're on (loaded once you stop moving, remembered), on movie and series pages, and on
  the episode page.
- **The episode page (from Continue watching) looks like a title's page**: the series' poster, year · network ·
  genres · rating, a darker shade so the text reads well over the episode picture, and below: **the season's
  episodes** (the one you're watching marked; OK on another opens it the same way), **Cast & crew** and
  **More like this**.
- **All episodes** opens the series straight on that season's list, with the remote on the episode
  (e.g. S07E15).
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.47.0 (2026-12-01): episodes from Continue watching open first; the top bar keeps the remote; smoother What to watch (Pi)

- **Continue watching: an episode opens like a movie** instead of starting to play: the episode (season, number,
  name, overview, how far you got) with **▶ Resume** at your place, **Play from start** (fell asleep?),
  **Subtitles** and **All episodes**.
- **The top bar keeps the remote**: opening Home, What to watch, Live TV or Music leaves the remote on that top-bar
  button; ↓ goes into the page (on Home: its first row). Back from a title still returns to where you were.
  Live TV also no longer pulls the remote into the channel list every minute.
- **What to watch is smoother**: new titles are added to the end of the grid without touching the posters already
  shown (no reloading pictures, no moving page), and they load three rows ahead of you.
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.46.0 (2026-12-01): episodes on their own page, names under posters, no lost remote on title pages (Pi)

- **Series**: a season's episodes are on their own page (**OK on a season**), so the series page stays short:
  seasons, then ↓ straight to Cast & crew, More like this and the rest. On the episodes page OK plays (or downloads
  and plays: back on the series page it starts by itself), → chooses a release / subtitles, as before.
- **Names under posters**: the title first, then the year (or role) underneath, like Plex.
- **Title pages: the remote no longer gets stuck.** The rows below Cast & crew arrive one by one and were rebuilt
  each time, taking the remote's place away when you were on one; it now stays on the same row. If the place is
  ever lost, the next arrow / OK brings it back to the top. A series without buttons (already on the server)
  stopped at the seasons with its title out of view; the seasons now count as the page's top.
- **What to watch**: going down the grid loaded more titles and jumped back to the top; you now stay where you are.
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.45.2 (2026-12-01): the progress bar can be selected; a title's page scrolls back to its top (Pi)

- **Player**: the progress bar in the bar can now be selected: **↑** from the buttons. **←/→** move the knob (10 s;
  held: 30 s, then 1 min) and show the time it points at; the video jumps there when you stop pressing (under a
  second) or on **OK** (OK without moving: pause / play). **↓** back to the buttons.
- **Title page**: going back up from the rows stopped at the buttons with the title, year and overview still
  scrolled out of view. Any of the top buttons focused now scrolls the page to its top.
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.45.1 (2026-11-30): a title's Details fully visible at the end of the page (Pi)

- **Pi**: the Details at the bottom of a movie or series page (released, studio, IMDb…) were cut off. On the last
  row (or Reviews) the page now scrolls to its end, with room under the details.
- `pi/image/build-image.sh` writes the streaminc version into the image too (`/etc/streamincos-release`);
  streamincOS has its own version (the first image is **streamincOS 1.0.0**).
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.45.0 (2026-11-30): Music, What to watch, trailers and the rows after Cast & crew (Pi)

- **Music on the Pi**, like the other apps: your library (Shuffle all, Search, Artists, albums, your playlists),
  **Now playing** with synced lyrics (⏮ ⏯ ⏭ −15 +30 Stop), plays counted on the music server. With aurral also
  **Discover** (Made for you and playlists with **Get playlist**, recent & upcoming releases (OK = get), artist news,
  recommended, trending and genre artists, what you requested) and **Get new music** (find any artist or album, get
  it, follow artists for new releases). Music plays while you browse; a movie or Live TV replaces it.
- **What to watch** in the top bar: everything, not only your server; movies or series, sorted, with genre / year /
  rating / streaming-service filters.
- **On a title's page**: a bigger **Cast & crew** (director / creator first), then **Trailers & extras**,
  **More like this**, **More from this cast & crew**, **More from** the studio, **More with** the lead actor,
  **More from** the director / creator, **Reviews** (OK reads the whole review) and the details.
- **Trailers** play on the box from YouTube **without an account**: mpv plays them through yt-dlp, which streaminc
  keeps up to date by itself (weekly, from yt-dlp's releases; Debian's yt-dlp is the fallback).
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.44.2 (2026-11-30): → instead of Menu on episodes (Samsung keeps Menu for its e-Manual) (Pi)

- **Pi**: on a Samsung TV the remote's Menu button opens the TV's e-Manual and never reaches streaminc, so
  "Menu: choose a release" and "Menu: subtitles" on episodes did nothing. Now **→** on an episode does it:
  **choose a release** when it isn't on the server, **subtitles** when it is. Menu still works on remotes that send it.
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.44.1 (2026-11-30): the TV remote keeps working after switching TV inputs (Pi)

- **Pi**: after switching the TV to another input (or its own channels) and back, the remote did nothing. The box
  now answers the TV over HDMI-CEC like a real player: "I am the active source" when the TV shows its input again,
  "menu active" and "on" when the TV asks (some TVs only send the remote's buttons after these answers).
  It runs next to streaminc (`streaminc-cec`; what it answered: `journalctl -u streaminc-cec`).
- Only the Pi package and the bridge's app folder change; the bridge program stays 0.44.0, the other apps 0.40.1.

## v0.44.0 (2026-11-30): choose a release on the Pi; whole-season search fixed; streamincOS protected system (Pi)

- **Bridge: "Search failed: Sonarr unreachable:"** when choosing a release for a whole season. Sonarr asks every
  indexer and that can take over a minute; the bridge gave up after 60 seconds (with an empty message). It now waits
  up to 170 seconds for release searches and says "took too long to answer" if even that isn't enough.
- **Choose a release on the Pi**, like on the TV app: **Choose a release** on a movie, and **Menu** on an episode
  that isn't on the server: **This episode** or **Whole season** (season packs first), OK downloads it.
- **streamincOS protected system** (for the ready-to-flash image, coming next): `pi/image/build-image.sh` builds
  Raspberry Pi OS Lite with streaminc set up, a read-only system like LibreELEC and a data partition for streaminc's
  settings. `sudo streamincos protect on|off|status`; streaminc updates and nightly (04:00) system updates are
  written to the real disk, then the box restarts. Boxes set up by hand keep working exactly as before.
- The bridge program is now 0.44.0 (update it with the zip as usual); the phone, tablet, TV and PC apps stay 0.40.1.

## v0.43.2 (2026-11-30): no mouse pointer on the TV (Pi)

- **Pi**: a mouse pointer sat in the middle of the screen after every reboot. The display server now uses an
  invisible pointer, and streaminc hides the pointer over its own screens on the box. A plugged-in mouse still
  works, you just don't see the pointer. Running streaminc in a window on a desktop keeps the normal pointer.
- Only the Pi package and the bridge's app folder change; the other apps and the bridge program stay 0.40.1.

## v0.43.1 (2026-11-30): the box menu keeps ↑/↓; the boot logo stays until streaminc (Pi)

- **Pi**: in the top-right menu (Switch profile, Restart, Turn off) ↓ went down to the movies instead of moving in
  the menu; ↑/↓ now stay in the menu while it is open.
- **The boot logo stays up all along**: it is kept through the TV-remote setup and handed over to streaminc
  (keeping its picture), and streaminc's first screen shows the same logo in the same place, so there is no dark gap.
- Only the Pi package and the bridge's app folder change; the other apps and the bridge program stay 0.40.1.

## v0.43.0 (2026-11-30): restart and turn off from the menu (Pi)

- **Pi**: the profile at the top right is now a button (→ past Settings, or Menu on the remote): **Switch profile,
  Restart streaminc, Restart the box, Turn off the box** (the last two ask for OK twice). Restarting and turning
  off are allowed for streaminc by a narrow sudo rule (only those two commands), shown only on the TV box itself.
- Only the Pi package and the bridge's app folder change; the other apps and the bridge program stay 0.40.1.

## v0.42.0 (2026-11-30): subtitle background, the streaminc boot logo, updates through the bridge again (Pi)

- **Subtitle background and size** in the player's **⚙**: Outline, Shadow, **Dark box** or **Black box** behind
  the subtitles, and Small / Medium / Large / Huge. Remembered on the box for every movie, episode and channel.
- **The streaminc logo while the box starts** (a Plymouth boot theme in the app's colours): `sudo streamincos setup`
  installs and turns it on; streaminc takes over the screen right after it.
- **Updating through the bridge again**: the bridge's update zip now carries the newest Pi package; after the bridge
  is updated, the box offers it in Settings → Update. Settings also says what the bridge offers when there's
  nothing newer (or that the bridge needs updating).
- Only the Pi package and the bridge's app folder change; the other apps and the bridge program stay 0.40.1.

## v0.41.0 (2026-11-30): streamincOS phase 2: one command makes a Pi a streaminc box (Pi only)

- **`sudo streamincos setup`** (comes with the Pi package): on Raspberry Pi OS Lite 64-bit (Debian 13), it
  - updates the system and turns on **automatic security updates** from Debian every night (a restart at 04:00 only
    when an update needs one);
  - gives a **quiet boot** like LibreELEC: no rainbow screen, no boot text or cursor; the screen at 1080p and
    512 MB video memory;
  - on an SD card keeps the system log in memory (less wear); on an **SSD / NVMe HAT** it stays on disk;
  - turns on the Pi's **watchdog** (a hung Pi restarts by itself) and makes it boot straight into streaminc.
  Safe to run again; every changed file is backed up next to it (`*.before-streamincos`).
- Everyday: `streamincos status`, `streamincos logs`, `sudo streamincos update`, `sudo streamincos restart`.
- A fully read-only system comes with the ready-made image (phase 3), which can give the settings their own partition.
- Only the Pi package changes (0.41.0); the other apps and the bridge stay 0.40.1.

## v0.40.3 (2026-11-30): the Pi's bar opens with any arrow (Pi only)

- **Pi**: any arrow (or OK) now opens the player bar with the focus on ▶; while it is up ←/→ move between
  ↺10 ▶ ↻10 CC Audio ⚙, ↓/↑ go to Info/Chapters and back, OK presses, Back hides it. Before, the arrows only did
  their old jobs (audio, subtitles, jumping) unless OK was pressed first, so the bar's buttons couldn't be reached.
  Jumping: ↺10/↻10 in the bar, or ⏪/⏩ on the remote.
- Only the Pi package changes (0.40.3); the other apps and the bridge stay 0.40.1.

## v0.40.2 (2026-11-30): the Pi's player bar, subtitles found inside the player, full volume (Pi only)

- **Pi: a new player bar**, like big streaming apps: year, title, a thin progress line with a marker, elapsed time,
  "−remaining / end time", **↺10 ▶ ↻10** and **CC · Audio · ⚙**, and **Info · Chapters** below. OK shows it (focus
  on ▶); ←/→ move, OK presses, ↓/↑ switch rows, Back hides it. Without the bar ←/→ still jump 10 s.
  **⚙**: aspect ratio, speed, subtitle sync, stats. **Info**: the overview. **Chapters**: jump to a chapter.
- **Find more subtitles** no longer stops the movie or opens a full screen: the bridge's services search, and the
  results appear as a menu over the playing movie; the one you choose is added at once and kept for every device.
- Menus: the bar's keys no longer steal ↑/↓ from an open menu.
- **Full volume**: PipeWire starts a new sound output at 40%; streaminc sets it to 100% before each video.
- Reinstalling (or remove + install) turns streaminc's start on the TV back on (it stayed on the text login).
- Only the Pi package changes (0.40.2); the other apps and the bridge stay 0.40.1.

## v0.40.1 (2026-11-30): the Pi player made for the remote: info bar, audio and subtitle menus

- **Pi**: streaminc's own overlay inside mpv, made for a TV remote (mpv's bar needs a mouse, so on a TV it flashed
  and vanished): **title, progress bar and time** on any key, kept while paused, fading 4 s after playback goes on.
- **↑ = audio menu, ↓ = subtitles menu**: a list you move through with ↑/↓, choose with OK, close with Back. The
  subtitles menu has Off, the file's and downloaded subtitles, and **Find more subtitles…** (streaminc's search
  through the bridge; playback goes on at the same place with the one you choose). OK pauses and plays (with the
  bar); ⏯ ⏪ ⏩ work too.
- The menus **scroll** (at most 10 rows on screen, ▲/▼ when there are more): a file with dozens of subtitle tracks
  no longer runs off the screen. **Find more subtitles…** sits right under Off, always in view; it searches every
  subtitle service the bridge has (OpenSubtitles, RegieLive, Titrari, Subtitrari-noi, Subs.ro, Stremio add-ons).
- **Your subtitle language by itself** (Settings → Subtitles, e.g. Romanian): the file's track in that language is
  shown; when the file has none, the best one from the bridge's services is loaded by itself (as on the TV app).
  A subtitle you chose for that title, or Off, always wins.
- **Live TV**: OK opens the **channel list** (streaminc's own), ← audio menu, → subtitles menu (DVB/teletext).
- Other apps and bridge: version 0.40.1, no other changes.

## v0.40.0 (2026-11-30): the Pi plays video with the mpv player program; app updates straight from GitHub

- **Pi (`Streaminc-pi.deb`)**: streaminc restarted itself a few seconds into a movie. The video was drawn inside
  streaminc's own screen, which the Pi 5's graphics driver doesn't handle (`MESA: error: Export failed`, then a
  crash). Now video plays in **mpv**, the ordinary player program, full screen on top of streaminc, the way Pi media
  players work; both run in **cage**, a small kiosk display server (installed with the package). The remote goes to
  mpv while it plays: OK pause/play, ←/→ 10 s, ↑ next audio track, ↓ next subtitle (or off), **Menu: find
  subtitles** (streaminc's search through the bridge; playback goes on at the same place with it), Back stop (your
  place is saved for every device). Every key shows the bar with the time. In Live TV ↑/↓ and CH+/CH− change
  channel, OK shows the channel list, ← switches audio, → the channel's subtitles (DVB/teletext), Menu switches
  16:9 / as broadcast. Your preferred dub, the saved subtitle,
  resume and next episode work as before.
- Pi: **smooth video on 4K TVs**: like LibreELEC, the Pi's screen runs at 1080p (set once on install, with a backup
  of `/boot/firmware/cmdline.txt`; reboot to apply) and the TV upscales; mpv uses light settings (OpenGL, simple
  scaling, all cores).
- Pi: **Subtitles** button on the movie page (and **Menu** on an episode): find and choose a subtitle through the
  bridge; it is kept for every device.
- Pi: video is decoded by the processor (720p/1080p easily); Settings → Hardware video decoding uses the Pi's
  decoder. The log is in `/var/lib/streaminc/streaminc.log`. (v0.39.1 was a Pi-only test build.)
- **Bridge: app updates from GitHub Releases.** Every 6 hours the bridge looks at the latest release on
  `incorasolutions/streaminc` and downloads apps that are newer than the ones it has, so your TVs, phones, tablets,
  PCs and streaminc boxes get app updates **even when the bridge itself wasn't updated**. Setup page → **App
  updates** (repository, Check now, what each device is offered). A release needs `versions.json` next to the app
  files.
- **`update-streaminc.sh`** works for everyone: on the first install it asks where Streaminc goes and where your
  folders are (nothing built in); it remembers the install folder in `update-streaminc.conf`. Existing installs
  in `/mnt/docker/streaminc` are found by themselves.
- Other apps: version 0.40.0, no other changes.

## v0.39.0 (2026-11-30): one user, one invite code, all their devices; the Pi player no longer crashes

- **Users & invites (bridge setup page)**: **Add user** makes a person with **one invite code for all their
  devices** (TV, phone, tablet, PC, streaminc box). Every device that uses the code joins that same user, so
  profiles, Continue watching and Watched are the same on all of them. The code keeps working for new devices;
  **New code** stops the old one (devices already in keep working). The same name can't be added twice.
- **Merge into…**: a person who ended up as several users (one per device, the old way) is merged into one: their
  devices, profiles, Continue watching and Watched move over (newest wins). Nothing is deleted: the merged user is
  kept, hidden, with their files. Users from older invites get **Make invite code** to add more devices.
- The users list shows each user's devices by name (no more `okhttp/4.12.0`).
- **Pi (`Streaminc-pi.deb`)**: the app could crash (restart) while a movie played. Two memory bugs between Qt, mpv
  and Python are fixed (the video frame buffer was freed twice; the player was torn down out of order). The app
  now keeps one video player for its whole life. If it ever stops during a video again, it turns hardware video
  decoding off by itself next time and says so (Settings → Hardware video decoding), and the journal shows where
  it happened (`journalctl -u streaminc-tv`).
- streaminc is now under the **MIT license** (`LICENSE`).
- Other apps: version 0.39.0, no other changes.

## v0.38.2 (2026-11-30): smooth video on the Raspberry Pi

- **Pi (`Streaminc-pi.deb`)**: the player tried every kind of graphics-card video decoding (NVIDIA, Vulkan, VDPAU…)
  that a Raspberry Pi doesn't have, which flooded the log with `MESA: error: Export failed`. It now uses what the
  Pi 5 really has: the hardware decoder for HEVC (H.265), the processor for everything else.
  (`STREAMINC_HWDEC=no` turns hardware decoding off, e.g. on other boxes.)
- Pi: no more desktop-theme warnings when started from a desktop.
- Other apps and bridge: version 0.38.2, no other changes.

## v0.38.1 (2026-11-30): the TV remote's OK button works on the Raspberry Pi

- **Pi (`Streaminc-pi.deb`)**: OK on the TV remote did nothing (the arrows worked). Over HDMI-CEC many TVs send OK
  as a key Qt has no name for (Linux `KEY_OK` / `KEY_SELECT`); streaminc now recognises it, and Back/Exit,
  CH+/CH−, Info/Menu/Guide, play/pause/stop and the number keys the same way, even when the CEC keymap couldn't
  be loaded. The CEC setup now says in the log what it did (`journalctl -u streaminc-tv`).
- Other apps and bridge: version 0.38.1, no other changes.

## v0.38.0 (2026-11-30): streaminc on the TV box (streamincOS, phase 1) — Raspberry Pi, no Java

- **New: `Streaminc-pi.deb`** (`streaminc-tv`), streaminc for a Raspberry Pi (or any Debian 13 box) on the TV.
  Install it on Raspberry Pi OS Lite 64-bit with `sudo apt install ./Streaminc-pi.deb`: the Pi boots straight
  into streaminc, full screen on the GPU (no desktop), and the **TV remote works over HDMI-CEC** through the
  kernel's own CEC support, as on LibreELEC (OK, Back, arrows, digits, play/pause, CH+/CH−). The box introduces
  itself to the TV as *streaminc* and asks the TV to switch to it.
- **No Java**: Python + Qt Quick (PySide6) + the **mpv** player, all from Debian's packages, so Debian's security
  updates (apt) keep the system and everything streaminc uses up to date.
- Everything from the other apps that matters on a TV: pairing at home, **invite codes also from outside**
  (`https://name:8788`), **Who's watching** with Kids profiles and the PIN, **Home** (Continue watching, Recently
  added, your movies and series, Discover rows), **Search** with an on-screen keyboard, **movie and series pages
  with Cast & crew**, **Play / Resume / Download & play** (never a second copy; playback starts by itself when
  ready), the player with your **preferred dub picked automatically**, audio and subtitle choice (subtitles
  downloaded through the bridge are remembered), next episode, and **Live TV** (16:9 by default, per channel
  16:9 / Zoom / As broadcast, CH+/CH− and number keys). Continue watching / Watched are shared with all devices.
- **Updates from your bridge**: Settings → Update downloads the new package over the secure connection, checks its
  SHA-256 and lets apt install it. The bridge now offers it in `/api/apps` (`pi`).
- The box's settings and pairing live in `/var/lib/streaminc` and are never removed (not even on purge).
- Next phases: a script that makes a fresh Pi into streamincOS (read-only system, quiet boot), then a ready image.
- Other apps and bridge: version 0.38.0, no other changes.

## v0.37.1 (2026-11-28): profiles stay in step on every device; steadier secure port (all apps + bridge)

- **Profiles added or changed on one device show up on the others** without restarting them: the apps get the
  list fresh from the bridge when you open *Switch profile* or Settings, and when you come back to the app (a TV
  keeps apps open for days). Profiles belong to the account: a device connected with an invite code is that
  invited user, with their own profiles; connect it with your owner key to share yours.
- **Secure port (8788)**: starts and restarts happen one at a time, and when the port is busy (e.g. an older bridge
  still stopping during an update) the bridge keeps trying every 30 seconds by itself; the setup page says what
  to check.

## v0.37.0 (2026-11-28): profiles with Kids mode (all apps + bridge)

- **Who's watching?** Each account (you, and each invited user) can have up to 8 profiles, the same on every device.
  When there is more than one, the apps ask at start; switch any time in Settings → Profile → Switch.
- **Each profile has its own Watched ✓ and Continue watching** (synced between devices). The first profile keeps
  the history you have now.
- **Kids profiles** see only family titles and the kids libraries (like Kids invites), can't download or request
  anything, and can't open owner pages or change profiles.
- **PIN** (4–8 digits, stored hashed on the bridge): asked to leave a Kids profile for a grown-up one and to add or
  change profiles. On the TV: a PIN pad (arrows + OK, or the remote's number keys). 5 wrong PINs = wait 10 minutes.
- **Manage profiles** (Settings → Profile → Manage): add one (name, colour, Kids), rename, Kids on/off, remove, PIN.
  Removing only hides a profile: its history stays on the bridge.

## v0.36.0 (2026-11-28): preferred audio language, e.g. Russian dubbed (all apps + bridge)

- **Bridge setup page → Download quality → Preferred audio (dubbed) language** (Russian, Romanian, Ukrainian,
  English, German, French, Spanish, Italian, Portuguese, Polish, Hungarian, Turkish, Czech, Bulgarian).
- **Downloads choose the dub**: Play / Download & play and the next episode fetched ahead pick a release that has
  that audio when one exists (within the quality limit; e.g. RUS, MVO / DVO voice-over, DUB, Dublaj in the name, or
  Radarr/Sonarr's own language detection); otherwise the best other release, as before.
- **Choose release** shows each release's audio (*🔊 Russian, English · dub / voice-over*); the ones in your language
  come first, marked *★ your audio language*. Still never a second copy of something already on the server.
- **The players start in that language** on the TV, phone, tablet, Windows and Linux when the file has it (a device's
  own Audio choice, and the TV's per-series choice, still win).
- There is no separate database of dubbed audio tracks to add to a movie you already have: the dub has to be in
  the release. For a movie already on the server, delete it in Radarr and choose a dubbed release.

## v0.35.0 (2026-11-28): join from outside the home with an invite code (all apps + bridge)

- **Invited people can join from anywhere**: in any streaminc app (TV, phone, tablet, Windows, Linux) enter the public
  address, e.g. **https://myhome.example.com:8788**, and the invite code, then Connect. The device redeems the code,
  pairs itself and from then on connects securely, at home and away. Before, an invite only worked at home.
- **What the bridge allows without pairing**: on the secure port, a device without a certificate can make only two
  requests: redeem an invite code, and pair itself with the key that code just gave it (one request per connection).
  Everything else answers "not paired". Your own devices (owner key) still pair only at home. Codes keep their
  limits (number of uses, expiry date; 10 wrong tries per address in 10 minutes).
- **The apps check it's really your bridge**: the certificate the bridge shows must come from the bridge's own
  certificate authority, which the device then keeps (pinned) like every paired device.
- The setup page shows, under each open invite, the address to use from outside (when remote access is set up).
- Entering the secure port (…:8788) without an invite code now explains what to do instead of
  "unexpected end of stream".
- **Windows / Linux: posters and pictures again.** Once the PC was paired, every picture from TMDB was refused:
  desktop Java's default name check for other websites always says no (Android's doesn't). Other sites' names are
  now checked normally on every device; the bridge stays pinned to its own certificate authority.

## v0.34.0 (2026-11-28): streaminc for Linux (Zorin OS, Ubuntu, Mint, Debian) (new app, bridge)

- **New: `Streaminc-linux.deb`**, the same app as on Windows (Home, Search, Discover, movies & series, player with
  VLC, Music, Live TV, updates). Double-click it in Zorin OS: Software Install installs it (with Java and VLC if they
  aren't there); then start **streaminc** from the app menu. Pairs once at home like the other apps.
- **Updates from the bridge**: *Update available* → *Update now* saves the new package in Downloads and opens it in
  Software Install. The package comes in the update zip, so nothing extra to copy.
- Windows: the same version number (0.34.0); only texts changed.

## v0.33.0 (2026-11-26): get new music from the phone, tablet and Windows (aurral)

- **Get new music** (Music page, *＋ Get*, once the aurral API key is set on the bridge): search aurral's whole
  catalogue for any artist or album. **Get album** downloads it with aurral (*Get the rest* when you have part of
  it); an artist opens their page with **Follow** (new releases download by themselves) and their albums.
- Searching your own music offers **＋ Get new music: "…"** with the same words, for what isn't in your library.
- **Requested** row on the Music page: the albums and artists you asked for, with their progress
  (… waiting, ↓ downloading, ✓ ready, ★ following), refreshed every 30 seconds.
- **Windows** gets aurral's Discover too (Made for you, Playlists, Releases, Artist news, Recommended, Trending,
  Because you like …, aurral playlists with Get playlist, artist pages with Follow / Get album), like the TV,
  phone and tablet.
- The TV app had all of this already (stays 0.32.0).

## v0.32.0 (2026-11-26): every Live TV channel in 16:9 (all apps)

- **4:3 channels now fill the 16:9 screen**: Live TV pictures are *Stretch to 16:9* by default, for every channel,
  on the TV, phone, tablet and Windows (they used to show the whole 4:3 picture with black bars on the sides).
- **Settings → Live TV picture** chooses it for all channels: *Stretch to 16:9*, *Zoom* (fills the screen, the
  edges are cut) or *Fit* (the whole picture, with bars).
- **One channel only**: while watching, Menu / Zoom on the TV remote, or the **▭** button on the phone, tablet and
  Windows, switches just that channel (remembered).

## v0.31.0 (2026-11-25): aurral Discover on phone & tablet, cast & crew everywhere, one name: streaminc (all apps + bridge)

- **aurral's Discover on the phone and tablet** (Music tab, once the aurral API key is set), like on the TV:
  *Made for you* (New to You, New Releases, Deep Cuts, aurral's mixes), *Playlists* (Deezer: 10s Pop, Pop Workout,
  lofi hip-hop…), *Recent & upcoming releases* (tap = get the album; not out yet = the artist page, to follow them),
  *Artist news* (tap = the story's summary), *Recommended*, *Trending artists* and *Because you like …* (tap = the
  artist page with **Follow** and **Get album**). aurral playlists open with their songs and **Get playlist**.
  Your own library rows still show and don't wait for aurral; your library playlists are now called
  *Your playlists*. A row aurral can't provide is simply left out.
- **Cast & crew on every movie and series** on the phone, tablet and Windows (the TV already had it):
  *Directed by / Created by*, *Starring*, and the cast & crew with photos; tap a person for their page (photo,
  biography, known for).
- **One name everywhere: streaminc**, all lowercase, "stream" in light text and "inc" in blue: on the TV (Home and
  the welcome screen), phone, tablet and Windows. The app is called *streaminc* on every device (the tablet app was
  "Streaminc Tablet"), also in the Windows Start menu and Settings > Apps.
- **TV app updates show up by themselves**: the TV looked for a new version only when the app was started from
  scratch (a TV keeps apps open for days). It now also checks when you come back to it and every 6 hours, and Home
  shows **Install now / Later** (Later = asked again for the next version).
- **Windows: posters and pictures on the tiles** were missing on the secure connection (the picture loader kept the
  connection from before pairing). Pictures now always use the current, paired connection.

## v0.30.0 (2026-11-24): Streaminc Tablet, a separate app for big screens (tablet, bridge)

- **New app: Streaminc Tablet** (`Streaminc-tablet.apk`, `com.streaminc.tablet`): everything the phone app does
  (Home, Search, Discover, movies and series, Choose release, player, Music, Live TV, updates, watched sync), laid out
  for tablets: a navigation rail on the left, bigger posters and more per row, wide headers, readable page widths,
  bigger episode pictures, and Now playing with the lyrics next to the cover.
- It's its own app: installs next to the phone and TV apps, pairs once like they do, and updates itself from the
  bridge. **The phone app is unchanged.**

## v0.29.0 (2026-11-24): Windows installer, Streaminc-Setup.exe (Windows, bridge)

- **Streaminc-Setup.exe**: a normal Windows installer. Installs for your Windows user (no administrator needed)
  into `%LOCALAPPDATA%\Programs\Streaminc`, with a Start menu and desktop icon and an entry in Settings > Apps to
  uninstall it. **Java is included** (Eclipse Temurin 21): only VLC (64-bit) is still needed for video.
- **Streaminc.exe** starts the app directly: Streaminc's own icon, no black console window.
- **Updates**: the installed app updates itself from the bridge with the new installer (quietly: it closes,
  installs, starts again). Put `Streaminc-Setup.exe` next to `streaminc-source.zip`; the update script copies it.
  The portable zip is still there (older Windows apps update with it, then can switch to the installer).
- Settings and pairing (`%APPDATA%\Streaminc`) are never touched by installing, updating or uninstalling.
- The installer isn't code-signed: the first time, Windows may say *Windows protected your PC*: *More info* →
  *Run anyway*.
- Built on Linux (NSIS + MinGW): `gradlew :desktop:windowsInstaller`.

## v0.28.3 (2026-11-24): never a second copy: no "Choose release" for what's already there (all apps + bridge)

- **Choose release / Choose stream only shows while a title isn't there yet.** A movie or episode that is on your
  server, downloading, or being searched for no longer offers it (TV, phone, Windows), so you can't end up with
  2, 3 or more versions filling the disk.
- **The bridge refuses it too, always**: the release list and the download are refused (with "Already on your
  server." / "Already downloading…") for such titles, also from older apps that used to offer *Download anyway*
  (that button is gone). A *whole-season pack* is refused when some episodes of that season are already there or
  downloading: choose single episodes instead.
- The TV no longer offers *Choose another stream* while a download is running or when a file on the server fails
  to play (that also started a second copy).
- To really replace a file (e.g. a bad copy), delete it in Radarr/Sonarr first; then the title can be chosen again.

## v0.28.2 (2026-11-24): phone player turns with the phone; "Couldn't download" after choosing a release (phone)

- **Movies, episodes and Live TV start the way you hold the phone** (upright stays upright) and turn to landscape
  when you turn the phone, and back, even when auto-rotate is off. Full screen, the screen stays on.
- Live TV's channel list fits an upright phone too.
- Choosing a release could show *Couldn't download: Method setCurrentState must be called on the main thread*
  although the download had started: opening the waiting screen now always happens on the right thread.

## v0.28.1 (2026-11-24): phone Live TV channel list closes again (phone)

- The channel list over a live channel on the phone covered its own *Channels* button and stayed open. It now
  closes when you pick a channel, tap the picture, press Back or ✕, or after 15 seconds without touching it.

## v0.28.0 (2026-11-24): Music and Live TV on the phone and Windows (phone, Windows, bridge)

- **Music on the phone and Windows** (when Music is set up on the bridge): a *Music* tab with search, playlists,
  Recently added, Most played, Recently played and Discover rows, Artists, albums and playlists with Play / Shuffle,
  *Shuffle all*. A mini player stays at the bottom while you browse; *Now playing* has synced lyrics and the queue.
  - Phone: keeps playing with the screen off or in another app, with controls on the lock screen and in the
    notification; pauses when headphones are unplugged.
  - Windows: plays through VLC (no picture), like the videos.
- **Live TV on the phone and Windows** (when Tvheadend is set up): a *Live TV* tab with every channel and what's on
  now / next, then full screen with ‹ CH ›, the channel list and the channel's schedule. On the phone, channels it
  can't decode switch to Tvheadend's conversion profile by themselves (remembered per channel, like on the TV).
- Videos and Live TV pause the music. The tabs only appear for users who are allowed Music / Live TV.
- The TV app is unchanged (stays 0.27.0). Phone and Windows update themselves from the bridge.

## v0.27.1 (2026-11-24): movies that played only a minute: Radarr pointed at the sample (bridge only)

- **Found the "plays only 1 minute" cause**: for some movies Radarr lists the release's *sample* as the movie file
  (e.g. `Wanted (2008) 720p DTS-sample.mkv`, 71 MB, 1:08), while the real file sits next to it. The bridge now
  plays the real file instead: the one with the same name without "sample" (episodes: only that one) or, for a
  movie, the largest video in its folder. Nothing on disk is changed or deleted. Same for Sonarr episodes.
  The apps don't need updating (still 0.27.0).

## v0.27.0 (2026-11-24): app updates from the bridge, watched sync, movies stopping after a minute (DTS), subtitle order (all)

- **App updates from your bridge**: after you update the bridge, the TV, phone and Windows apps say *Update
  available: Streaminc 0.27.x* (Home and Settings). One press downloads it through the secure connection, checks
  it (SHA-256) and installs it: on Android, Android's installer opens (allow Streaminc to install apps once); on
  Windows, Streaminc closes, updates itself and starts again. Settings and pairing stay.
  The TV and phone apps come in the update zip; for Windows, put `Streaminc-windows.zip` next to
  `streaminc-source.zip` (the update script copies it). `docker-compose.yml` now shows the apps folder to the bridge.
- **Watched ✓ and Continue watching are the same on every device**: what you watch or mark on the TV shows on the
  phone and Windows (and back), per account (invited users have their own). Newest change wins. The first time,
  each device uploads its history.
- **Movies stopping after about a minute (TV, phone, Windows)**: the likely cause was **DTS audio** (e.g. *Wanted (2008)
  720p DTS*): the TV sent DTS as-is to the TV/soundbar ("passthrough"), and when that doesn't really work the player's
  clock stalls and the movie stops. DTS, TrueHD and Dolby audio are now decoded by Streaminc itself (5.1 stays 5.1).
  If you have an amplifier that decodes DTS, turn on *Settings → Audio → Send DTS / Dolby audio to the amplifier
  as-is*. Also: the bridge now sends a movie's real size on disk
  instead of Radarr/Sonarr's recorded one (a smaller recorded size made players think the movie ended after a minute,
  and the TV then marked it watched). The players also no longer treat an early stop as the end: they continue from
  the same spot (after two tries without the subtitle, in case that file is the problem). The phone keeps up to
  3 minutes buffered, like the TV.
- **Playback log** (bridge setup page → *Show playback log*): for each stream, the file, Radarr/Sonarr's size and the
  size on disk, how much was sent and how it ended, plus what the TV/phone/Windows app reported when playback
  stopped early. If a movie still stops, press it right after and send a screenshot.
- **Subtitles on the phone and Windows**: grouped by language, **Romanian first, English second**, then the others
  by name; inside each language the best match for your file stays first.

## v0.26.0 (2026-11-24): download quality 720p–1080p, Choose release on phone & Windows (all apps + bridge)

- **Download quality limit** (setup page → *Download quality*, default **720p to 1080p**; also *up to 1080p*,
  *1080p only*, *720p only*, *any*), for every source:
  - Release lists (TV *Choose stream*, phone/Windows *Choose release*) show only releases within the limit and
    say how many were hidden.
  - **Play / Download & play**, whole-season downloads and the next episode fetched ahead no longer let
    Radarr/Sonarr pick with their own profile (which may be 4K): the bridge searches, keeps 720p–1080p and grabs
    the best one (approved by your profile, well seeded, highest picture). If nothing fits, the waiting screen
    says so ("No 720p–1080p release found").
  - Radarr/Sonarr's own automatic upgrades/RSS still follow their quality profiles: to stop 4K there too, set
    their profiles to 1080p (Settings → Profiles in Radarr/Sonarr).
- **Choose release** on the phone and Windows apps (like *Choose stream* on the TV): a movie's page and every
  episode (☰), *This episode* / *Whole season*, size, seeders, source; already downloading/on disk asks first.
- Settings in the TV, phone and Windows apps no longer show the bridge certificate or the public name:
  just *🔒 Secure connection at home / from outside*.

## v0.25.1 (2026-11-24): your own DDNS for remote access (bridge)

- Setup page → **Remote access**: clearer that **Public name of your home** takes **your own DDNS name** (any
  provider or your own domain), not only DuckDNS. If your router keeps the name up to date, that's all.
- New optional **update link** for your own DDNS provider (No-IP, Dynu, FreeDNS/afraid.org, Strato, … and any
  link that updates by being opened): the bridge calls it every 5 minutes, `{ip}` becomes your home's public
  address, a `user:password@` in the link is sent as a proper login. Stored as a secret, like the keys.
  **Check remote access** shows whether the last update worked (and the provider's answer, e.g. *good*/*badauth*).
- Only the bridge changed (the apps stay v0.25.0).

## v0.25.0 (2026-11-24): Streaminc for Windows (new app)

- **New: `Streaminc-windows.zip`**, Streaminc for Windows (64-bit):
  - Unzip, install **VLC media player (64-bit)** and **Java 17+** (e.g. Temurin JRE from adoptium.net), then
    double-click `Streaminc.bat`. Or build a real installer with Java included: `android\desktop\build-installer.bat`
    on a PC with a Java 17+ JDK (makes `Streaminc-0.25.0.msi` with a Start menu shortcut).
  - **Connect** once at home (address + key or **invite code**): the PC pairs itself and then works securely
    at home and away, like the TV and phone apps (same shared code).
  - **Home, Search, Discover** (What to watch), **movie and series pages** with Play / Resume, Download & play,
    seasons and episodes, and **Settings** (connection, Pair again).
  - **Player with VLC**: plays MKV, HEVC, Dolby/DTS audio; resume, progress saved, the subtitle chosen for
    each title comes back (CC to pick another), seek bar, ±10/30 s, volume, full screen (F / Esc).
  - VLC can't show the device certificate itself, so the app hands it a private address on this PC only
    (127.0.0.1 + a secret) and fetches the video from the bridge over the secure connection.
  - Settings are kept in `%APPDATA%\Streaminc\settings.properties`.
- **Shared core is now plain Kotlin/Java** (no Android parts), used by the TV, phone and Windows apps.
- Building on a PC without the Android tools only builds the Windows app (the Android apps need the Android SDK).

## v0.24.0 (2026-11-24): Streaminc for Android phones (new app) + shared core

- **New: `Streaminc-phone.apk`**, Streaminc for Android phones (installs next to the TV app):
  - **Connect** once at home with the bridge address and your key or an **invite code**; the phone pairs itself
    (its own device certificate, the bridge's CA pinned) and then works securely **at home and away** (remote
    access), switching by itself.
  - **Home**: banner, Continue watching, Recently added, your movies and series, the discovery rows.
  - **Search**, **Discover** (What to watch: movies/series, popular/new…, genre, "popular on" a service).
  - **Movie and series pages**: Play / Resume, **Download & play** (waits and starts as soon as it can),
    seasons and episodes (ready, downloading, or get it), add a series to your server.
  - **Player**: full screen, touch controls, resumes where you stopped, remembers the subtitle chosen for each
    title (CC to pick another, downloaded once and kept on the bridge).
  - **Settings**: connection (*🔒 at home / from outside*), *Pair again*, change bridge or key.
  - Watch-only and Kids accounts get the same limits as on the TV.
- **Shared core**: the bridge client, models, settings, pairing and the secure connection are now one module used
  by both apps, so they always behave the same.
- The TV and phone apps no longer allow Android backups of their data (the device key stays on the device).
- Music, Live TV and Users & invites management aren't in the phone app yet.

## v0.23.0 (2026-11-24): remote access, only through the secure connection (app + bridge)

- Setup page → **Remote access** (optional): your home's **public name** (e.g. `myhome.duckdns.org`) and the port
  your router forwards to the bridge's secure port **8788**. Never forward 8787: the plain port stays at home.
- **DuckDNS built in** (optional): enter your free DuckDNS name and token and the bridge keeps the name pointing at
  your home (every 5 minutes).
- **Check remote access**: does the name exist → does it point at your home → does *your* bridge answer on the
  public port (its certificate is checked)? Each step says what to fix. If your router can't reach its own
  public address from inside, test from a phone on mobile data.
- **The TV app finds its way by itself**: at home it uses the bridge's address, away it uses the public name
  (whichever worked last is tried first), and it checks again when the app comes back to the foreground.
  Settings shows *🔒 Secure connection at home* / *from outside (name)*. Always pinned to your bridge's CA, always
  with the device certificate: from outside, only paired devices get in.
- Pair each device **once at home** (pairing uses the plain port, which isn't reachable from outside).

## v0.22.0 (2026-11-24): secure connection between the apps and the bridge (app + bridge)

- **The bridge has its own certificate authority** (made on first start in `/config/tls`, known only to your
  Streaminc apps; nothing is bought or registered anywhere).
- **Each device gets its own certificate**: the TV app makes a key on the device (it never leaves it), pairs by
  itself with the bridge key or its invite, and from then on talks to the bridge over **HTTPS on port 8788**.
- **Only paired devices get in**: the secure port refuses any connection without a valid device certificate,
  before anything else. The app **pins** the bridge's authority: it won't talk to anything pretending to be it.
- Setup page → **Secure connection**: paired devices, **Revoke / Restore** (instant; nothing deleted), and the
  certificate fingerprint to compare with the TV (Settings shows *🔒 Secure connection* and the same fingerprint).
  Revoking an invited user also revokes their devices.
- The plain port 8787 keeps working at home (setup page, phone request page, and as a fallback if 8788 isn't
  reachable). Remote access comes next (v0.23).
- **Update note**: `docker-compose.yml` now also publishes port **8788** (the update script brings it).

## v0.21.1 (2026-11-23): subtitles downloaded once per title; finished phone requests (app + bridge)

- **Subtitles are downloaded once**: the subtitle you pick for a movie or episode (and its sync adjustment) is
  remembered on the bridge, which keeps its own copy in `/config/subtitles` (small text files). Stop and play
  again, 10 times: the same subtitle comes back at once, no new search or download. Choosing *Off* or the file's
  own subtitles is remembered too. Your media folders aren't touched (they stay read-only for the bridge).
- **Requested from your phone**: a finished request now shows **✓ Available** for a day (OK plays it), then leaves
  the row. Requests removed from Radarr/Sonarr disappear. The row refreshes every minute while Home is open.

## v0.21.0 (2026-11-23): What to watch (JustWatch-style), Top 10 without numbers (app + bridge)

- **What to watch**: a new screen (compass icon at the top right, or the menu) to browse *everything*, not only
  what's on your server, like JustWatch: **Movies / Series**, sorted by **Popular, Trending this week, Newest,
  Top rated, Hidden gems**, filtered by **genre, decade, rating** and **Popular on** a streaming service in your
  region (Netflix, Disney+, Prime Video, Max…). Titles on your server are marked *● on disk*; OK opens a title,
  where it downloads like any other. More results load as you scroll.
- Home: new rows **New on streaming this week** (movies just out to stream or rent in your region) and
  **New series** (started in the last weeks).
- **Top 10** rows on Home are plain posters now (no big numbers).
- Kids accounts only see family titles in What to watch too.

## v0.20.1 (2026-11-22): fix "Something went wrong · The coroutine scope left the composition" on Home (app)

- Coming back to Home could show **Something went wrong: The coroutine scope left the composition** (before
  v0.20 the same thing left Home stuck on *Loading…*). A load that Android cancels is no longer treated as an
  error: if the screen is still open, it simply loads again. Reproduced in a test first (it fails on v0.20.0).
- Home shows the cached screen instantly when you come back (within 15 minutes), without waiting at all.
- Only the app changed: install the new APK; the bridge stays v0.20.0.

## v0.20.0 (2026-11-22): Users & invites (optional add-on; app + bridge)

- **Invite family and friends**: setup page → *Users & invites* → **Create invite**. You get a short code
  (e.g. `K7Q2-9MXA`, no look-alike letters) and a link. Choose: **Standard** or **Kids** account, **Download &
  request** allowed or not, **Live TV**, **Music**, how many devices can use the code, how long the code works,
  and optionally when the access ends.
- **On a TV**: first screen → bridge address + **I have an invite code** → Save & test. The TV gets its own key.
  Settings shows *Signed in as …*.
- **On a phone**: the invite link opens a page that joins the phone and goes straight to the request page.
- **Kids accounts** see only the kids libraries (e.g. Kids movies / Kids series) and only family titles in search,
  discover, similar and cast pages.
- **Watch-only accounts** don't get download buttons (*Not on the server yet*); the bridge refuses their downloads
  and requests too. Live TV / Music appear only if the invite allows them.
- Only the owner (the bridge API key) can open the setup page, change settings, manage users and move titles.
- **Nobody is ever deleted**: *Revoke* stops a key working, *Restore* brings it back; access can be changed any time.
  Keys are stored only as hashes in `/config/users.json`. Wrong codes are limited to 10 per 10 minutes.
- Without any invites nothing changes: one bridge key (or none) with full access, as before.

## v0.19.0 (2026-11-22): aurral's Discover on the TV; Live TV & Music in the top bar (app + bridge)

- **aurral's "For you" page inside Streaminc** (with the aurral API key): the Music page now also shows
  **Made for you** (New to You, New Releases, Deep Cuts, mixes), aurral's **Playlists** (Deezer editorial),
  **Recent & upcoming releases** (OK = get the album; not out yet → artist page to follow), **Artist news**
  (OK = summary), **Recommended**, **Trending artists** and **Because you like …** rows. Artists open the artist
  page (Follow + Get album). Any part aurral can't give is simply left out; the library rows don't wait for it.
- **Playlists play on the TV**: songs already in your library play in full, the others as 30-second previews
  (marked *preview*). **Get playlist** asks aurral to keep the playlist and download the missing songs (with the
  download sources set up in aurral, e.g. yt-dlp / Soulseek). Lyrics for these songs come from LRCLIB.
- Audio and pictures go through the bridge: the aurral key never leaves it, and Deezer previews are fetched by the
  bridge without any key.
- **Live TV and Music icons** next to Search and the menu (top right), shown only when those add-ons are set up.
- Library playlists on the Music page are now called *Your playlists*.

## v0.18.3 (2026-11-22): Lidarr removed; music requests only via aurral (app + bridge)

- **Lidarr support removed from the bridge**: aurral (with its API key) handles Get album / Follow artist itself, so
  the Lidarr section, its four settings and its test button are gone from the setup page. Lidarr values left in
  `settings.json` are simply ignored (nothing is deleted). Lidarr itself is not touched.
- Without an aurral API key, music *requests* are off (the Get new music button is hidden); listening still works
  with the aurral username/password.
- TV wording: *Requested … aurral is fetching it*, *aurral downloads it*, *aurral will get their new releases*.

## v0.18.2 (2026-11-22): aurral API key: music requests go to aurral (app + bridge)

- Setup page → Music: new **aurral API key** field (aurral → Settings → Profile → API access, your *personal* key;
  aurral refuses the admin key for requests made on a user's behalf). With it, **Get new music** uses aurral itself:
  search, **Get album** (`POST /api/library/albums/request`), **Follow artist** for new releases only, and live status
  (*3 of 10 tracks*, *Queued in aurral*…). aurral downloads with the sources set up in aurral; Lidarr is then not needed
  (still used when no aurral key is set). **Test aurral key** button.
- Pictures aurral serves behind its login are relayed by the bridge, so the key never leaves it.
- The music *player* still logs in with the aurral username and password: aurral's Subsonic API (used for listening)
  only accepts those, not API keys.

## v0.18.1 (2026-11-22): Live TV fixes: stays on your channel, picture size, SD channels (app + bridge)

- **Fix: Live TV jumped back to the first channel** about a minute after you changed channel. The now/next refresh
  (every 60 s) restored the channel Live TV had been opened with instead of the one you were watching. Reproduced in a
  test first (it fails on v0.18.0).
- **Picture size per channel** (for 4:3 channels and 16:9 programmes broadcast in a 4:3 frame): press **Menu** (or a
  Zoom key) to cycle **Fit** (whole picture) → **Zoom** (fill the screen, crops the edges) → **Stretch**. Remembered
  for each channel.
- **Channels the TV can't decode** (typically SD channels in MPEG-2 on a Raspberry Pi; they may show only sound over a
  black picture, or an error): Live TV switches that channel to a **Tvheadend transcoding profile** by itself and
  remembers it. The bridge picks one from your Tvheadend's stream profiles (H.264 preferred), or use the new setup
  field (a profile name, or "off"). **Test** now lists your stream profiles and which one would be used.
- Bridge: `GET /api/live/channels` → `fallbackProfile`; uses Tvheadend's `api/profile/list`.

## v0.18.0 (2026-11-22): Music requests, SoulSync-style (optional; app + bridge)

Ideas taken from SoulSync (MIT), built the Streaminc way: **Lidarr** finds and downloads music through your indexers
and torrent client (so it keeps seeding like everything else, nothing is ever deleted), into the folder your music
server (aurral, Navidrome…) reads.
- **Get new music** (TV: Music → ＋ Get new music; phone page: new **Music** tab): search any artist or album
  (MusicBrainz via Lidarr); results say **In your library**, **Following** or **Requested**.
- **Get album**: one press. Lidarr adds the album (only that album) and searches; already complete → "Already in your
  library", already downloading → "Already downloading": never twice.
- **Follow an artist**: Lidarr watches for new releases and downloads them by themselves (existing albums untouched).
- **Requested** row on Music home and in the phone list, with live status (*Waiting for a release*, *Downloading 40 %*,
  *4 of 10 tracks*, *All 10 tracks ready*, *Following*).
- **Synced lyrics from LRCLIB** (free, public) when the music server has none.
- Setup page → Music → **Music requests (Lidarr)**: address, API key, root folder, quality profile (e.g. Lossless),
  **Test**. Optional; without it Music still plays everything you have.
- Bridge: `/api/music/catalog`, `/api/music/catalog/artist/{id}`, `POST /api/music/request`, `/api/music/requests`;
  `features.musicRequests`.

## v0.17.0 (2026-11-22): Music add-on (optional; app + bridge)

- **Music on the TV** from any **Subsonic-compatible server**: **aurral**, Navidrome, Gonic, Airsonic… Optional: the
  gear menu shows **Music** only once it's set up on the bridge.
  - **Music home**: ⇄ *Shuffle all*, Search, Artists, and rows *Recently added*, *Most played*, *Recently played*,
    *Random picks*, *Playlists*.
  - **Album / playlist pages**: ▶ Play, ⇄ Shuffle, the track list (OK plays from that song), "More by <artist>".
  - **Artist pages**, an **Artists** grid, **Search** (artists, albums, songs).
  - **Now playing**: big cover, progress, ⏮ ▶/❚❚ ⏭ −15 +30, "Song 3 of 9 · Next: …", and **synced lyrics** that follow
    the song (when the server has them; aurral does).
  - Music **keeps playing while you browse** the app (a ♪ icon at the top right opens *Now playing*); movies and
    Live TV pause it. Remote media keys (also HDMI-CEC) control it. Finished songs count as plays on the server.
- **Bridge setup page → Music**: server address (aurral e.g. port 3001), username, password, **Test**. Logs in with the
  Subsonic salted token (the password itself is never sent); songs and cover art are relayed by the bridge with
  seeking support, so the TV never needs the music server's password.
- Bridge: `/api/music/home|artists|artist/{id}|album/{id}|playlist/{id}|search|random|lyrics/{id}`,
  `POST /api/music/played/{id}`, `/music/stream/{id}`, `/music/cover/{id}`; `/api/health` → `features.music`.

## v0.16.1 (2026-11-22): Optional add-ons stay out of the way (app + bridge)

- Live TV (and the coming Music and Users & invites) are **optional add-ons**: the bridge and the app work fully
  without them. The gear menu now shows **Live TV only once Tvheadend is set up** on the bridge; the setup page marks
  the section as optional. The bridge reports which add-ons are on (`/api/health` → `features`).

## v0.16.0 (2026-11-22): Live TV from Tvheadend (app + bridge)

- **Live TV**, behaving like a television (gear menu → **Live TV**):
  - **CH+ / CH−** (and ▲/▼) change channel; **number keys** tune a channel number (e.g. 1, 2 → 12); the
    **last-channel** key goes back to the previous one. Remote keys over **HDMI-CEC** work the same way.
  - **Info banner** on every change (and with ◀/▶/Info): number, name, logo, programme now with progress, next.
  - **OK**: channel list with what's on each channel, and the **schedule** of the highlighted channel beside it.
  - Remembers the channel you watched last; quick zapping waits a moment before starting a stream, so Tvheadend's
    tuners aren't all taken by channels you skipped past.
  - Full screen (no margins), like the movie player.
- **Bridge setup page → Live TV (Tvheadend)**: address (e.g. `http://192.168.1.20:9981`), **username, password**,
  stream profile (`pass` = original stream; a transcoding profile such as `webtv-h264-aac-mpegts` if the TV can't
  play a channel), **Test** button. Digest and Basic login are both supported. Streams and logos go through the
  bridge, so the password never leaves it.
- Bridge: `GET /api/live/channels`, `GET /api/live/schedule/{id}`, `GET /live/stream/{id}`, `GET /live/logo/…`.
- Roadmap trimmed to the three big items from the research: Live TV, Music, Users & invites.

## v0.15.1 (2026-11-22): "Move to …" says when it's done (app + bridge)

- **Fix: after *Move to Movies / Kids movies* the page kept saying "Moving to …" forever.** Radarr/Sonarr move the
  files in the background and the TV never checked again. Now it follows the move every few seconds and shows
  **✓ Moved to Kids movies**, or **✗ Move failed: <Radarr/Sonarr's reason>**; very large moves (over ~10 min) say
  that Radarr/Sonarr is still finishing in the background.
- Bridge: `GET /api/{movie|series}/{id}/location?root=…` (done / failed).

## v0.15.0 (2026-11-22): More ratings, new seasons in Recently added, fast seeking (app + bridge)

**More ratings (MDBList)**
- Movie and series pages show **🍅 Rotten Tomatoes** (critics), **🍿 audience score**, **Metacritic** and
  **Letterboxd** next to IMDb and TMDB, on their own line. Series pages now get an IMDb rating too.
- Setup page → **More ratings (MDBList)**: paste a free key (mdblist.com → Preferences → API) and press *Test*.
  Ratings are cached for a day (the free daily limit is plenty); without a key nothing changes.

**Recently added**
- Movies and series are now sorted **together by when they last got something new**. A series you already had moves
  to the front when a **new season or new episodes** arrive, with a badge like **"New · Season 3"** (episodes
  imported in the last 14 days). Uses Sonarr's import history (one call, cached 5 min).

**Fast seeking**
- **Hold ◀/▶** (controls hidden): steps grow the longer you hold (30 s → 1 min → 3 min → 5 min) with a preview bar
  ("⏩ 1:23:45 / 1:58:02"); it **jumps once when you let go**, so a torrent stream doesn't restart at every step.
  A 2-hour film is crossed in about 10 seconds. Tapping still skips −10 s / +30 s.
- **⏩ / ⏪ keys** (CEC / Bluetooth remotes): pressing again quickly **doubles** the jump (30 s, 1, 2, 4, 8 min);
  it jumps once you stop pressing.
- **Seek bar** (controls open): holding ◀/▶ speeds up the same way and jumps when you let go (taps still wait for OK).

Update the bridge too (v0.15.0).

## v0.14.2 (2026-11-22): Folder check without false alarms (bridge only)

- **Fix: setup page → Folders showed ✗ "has other content … but not this file"** for a torrent that had just been
  added. The check used the 3 most recently *added* torrents; a torrent that is queued, fetching metadata or just
  started has no file on disk yet, so it looked like a folder problem. It now uses the most recently *completed*
  downloads (unfinished ones only if nothing has finished yet, and only once they've written data).
- The TV app is unchanged (stays v0.14.1).

## v0.14.1 (2026-11-22): Home never hangs on "Loading…" (app + bridge)

- **Fix: back on the home screen (e.g. after a movie) it could stay on "Loading…" for minutes.** Since v0.12 the home
  screen waited, before showing anything, for extra answers from the bridge (Up next for finished series, phone
  requests), one after another, each allowed up to 90 s.
  - Coming back, home now appears **immediately** from memory; Up next and phone requests refresh in the background
    (8–10 s limit) and slot in when ready.
  - First load: only your library is required; the discovery rows give up after 20 s (your library still shows).
  - Bridge calls now have real time limits (30 s normally, 60 s to start a download, 3 min for indexer searches) and
    are truly cancelled when a screen gives up.
  - If loading still takes more than 8 s, the screen says so and offers **⟳ Retry**.
  - Reproduced with a fake bridge that never answers those extras: v0.14.0 stays on "Loading…", v0.14.1 shows home.
- Bridge: the phone-requests list caps each Radarr/Sonarr status check at 6 s.

## v0.14.0 (2026-11-22): Automatic intro & credits detection (app + bridge)

- **Skip intro without chapters or markers.** The bridge compares the sound of a season's episodes (Chromaprint
  audio fingerprints via ffmpeg): the stretch that sounds the same in neighbouring episodes (15 s – 2.5 min, within
  the first minutes) is the intro, wherever it starts. Credits: the same comparison over the last minutes (shared
  end-credits music), or else a long mostly-black stretch at the end (credits on black).
  Same principle as Jellyfin's Intro Skipper plugin, implemented from scratch for Streaminc.
- **When it runs**: in the background at low priority, (1) for the season you start watching, and (2) every 3 hours
  for seasons that got new episodes in the last 3 days, so intros are usually known before you watch. Needs at least
  two downloaded episodes of the season; results are saved in `config/detections.json` (re-done when a file changes).
- **Priority**: chapters in the file → your own markers → automatic detection.
- TV: the *⏭ Intro & credits* panel says when something was found automatically and has
  **Detect this season again**.
- Setup page → **Skip intro**: switch automatic detection on/off (on by default).
- Tested on generated episodes with the intro at different positions: intro and credits found within 1–2 s; unrelated
  audio gives no false intro; a 10-minute comparison takes under a second.
- **Bridge image is bigger** (adds ffmpeg, ~250 MB; numpy). Update the bridge too (v0.14.0).

## v0.13.0 (2026-11-21): No duplicate downloads, shorter Skip button (app + bridge)

- **No accidental duplicate downloads.** If a movie or episode is already downloading (or already on the server):
  - *Choose stream* shows it at the top ("↓ Already downloading (40 %): <release>" with **▶ Watch it**).
  - Picking a release anyway is refused the first time with an explanation; **press it again** to really download
    that one too. For a title already on the server, the message warns that Radarr/Sonarr would replace the file.
  - **Play** / **★ Best match** / requests from the phone don't start a second search; they use what is there.
- **Skip intro / Skip recap** now disappears after **2 seconds** if you don't press it. Press ▲/▼ during the intro
  (shows the controls) to bring it back, then OK.
- Bridge: `GET /api/{movie|episode}/{id}/existing`; `grab` answers 409 for duplicates unless `force=true`.

## v0.12.1 (2026-11-21): One-command install & update (bridge only)

- **`update-streaminc.sh`**: copies the new zip, unpacks it, keeps your settings and folders, rebuilds and restarts
  the bridge, then checks it answers. Run `bash update-streaminc.sh` (paths and folders at the top of the script).
- Your media folders moved from `docker-compose.yml` to **`docker-compose.override.yml`** (Docker Compose reads it
  automatically). Updates never overwrite it, so no more editing after each release. The script creates it the first
  time from the folders listed at its top; `docker-compose.override.example.yml` shows the format.
- The TV app is unchanged (stays v0.12.0).

## v0.12.0 (2026-11-21): Up next fixes, smarter chapters, Skip recap (app + bridge)

**Fixes**
- **The app closed when *Up next* moved on to the next episode** (by itself or with *Play now*). Each player registered
  the remote-control session under the same name; the next episode's player started while the old one was still
  closing, and Android stopped the app ("Session ID must be unique"). Each player now has its own session, and the
  closing player no longer switches off the remote keys of the new one. Reproduced in an automated test first.
- **Continue watching didn't offer the next episode** after you finished one (e.g. when the app had closed). The app
  now remembers the last finished episode of every series; each time you open the home screen it asks the bridge for
  the next one and shows it as **▶ Up next** (if aired and not watched). Opening it plays it, or starts the download
  and waits if it isn't on the server yet.

**Smarter chapters, Skip recap**
- Chapter names are recognised much better, following the rules the Intro Skipper project
  (github.com/intro-skipper) documents, written fresh for Streaminc: *Intro*, *Opening Credits*, *OP2*,
  *Main Titles*, *Abertura*, *End Credits*, *ED*, *Outro*, *Abspann*, *Cast List*… while *Opening Night*,
  *Photo Op*, *Happy Ending*, *Ed Gein* or *Intro End* are not mistaken for intros/credits.
- **⏭ Skip recap** for "Previously on…" / *Recap* / *Summary* chapters (OK on the remote, or automatically with
  Settings → Series → *Skip intros and recaps automatically*).
- *Up next* uses the first credits chapter after the intro (a post-credits scene may follow; *Cancel* keeps watching).

**Versions** are now 0.x (see the note at the top). Update the bridge too.

## v0.11.0 (2026-11-20): Request from your phone (app + bridge)

- **📱 Phone page** at `http://<bridge>:8787/request` (also linked on the setup page and shown in TV Settings):
  search movies and series, choose the library folder (e.g. *Kids movies*) and, for series, **first / latest / all
  seasons**, then tap **Request**. Your name is optional and shown on the TV. Uses the bridge key if you set one
  (asked once, remembered on the phone).
- Requests are **normal full downloads** through Radarr/Sonarr (your quality profile, kept for seeding): movies are
  added and searched; series get the chosen seasons monitored and searched. A movie already on the server is not
  searched again. Nothing is ever removed.
- The phone page lists recent requests with live status (*Waiting for a release*, *Downloading 42 %*,
  *3 of 10 episodes ready*, *Ready*), refreshing every 15 s.
- **TV**: a **Requested from your phone** row at the top of the home screen (status badge, who asked, when), and a
  short "📱 New request from Ana: Dune" notice for new ones. The row is refreshed every time you return home.
- Bridge: `POST/GET /api/requests`, `GET /api/roots`, page `/request`; requests are kept in `config/requests.json`.
  Update the bridge too (v0.11.0).

## v0.10.0 (2026-11-20): Skip intro & credits (app + bridge)

- **⏭ Skip intro**: while the intro plays, a *Skip intro* button appears in the bottom right; press **OK** on the
  remote (◀/▶ still seek). Or turn on Settings → Series → **Skip intros automatically**.
- **Where intros come from**
  - **Chapters inside the file**: many releases name them ("Intro", "Opening", "Opening Credits", "OP"…). Read by
    the bridge directly from MKV files (no extra software), also while the file is still downloading.
  - **Your markers, once per series**: in the player, *⏭ Intro & credits* → pause where the intro starts / ends
    (◀/▶ move 5 s) → *Intro starts here* / *Intro ends here*. Every episode of that series then gets *Skip intro*.
    Saved on the bridge, so every TV shares them.
- **Up next at the credits**: when the credits start is known (chapters such as "End Credits", or *Credits start
  here*, saved as "the last N minutes"), *Up next* appears right when the credits begin instead of 30 s before
  the end.
- Note: series whose cold open has a different length in every episode work best with chapters; a series marker
  uses the same times for every episode.
- Bridge: `GET /api/{movie|episode}/{id}/segments`, `PUT /api/markers/series/{tvdbId}` (null clears).
  Markers are stored in `config/markers.json`. Update the bridge too (v0.10.0).

## v0.9.0 (2026-11-20): Binge-watching (app + bridge)

**Up next**
- 30 seconds before an episode ends, an **Up next** card shows the next episode with a **10-second countdown**:
  *▶ Play now* or *Cancel* (Back also cancels). At the end it continues automatically. Works across seasons;
  specials are skipped; an episode that hasn't aired yet is shown but never auto-played.
- Finished an episode and stopped? The next one appears first in **Continue watching** as **▶ Up next**.
- Settings → **Series**: *Play the next episode automatically* (on by default).

**Next episode downloads while you watch**
- After 2 minutes of an episode, the bridge makes sure the **next episode is downloading** (Sonarr's normal
  automatic search with your quality profile), so it is ready when the countdown ends. Already on disk,
  already downloading or not aired yet → nothing is done; each episode is searched at most once every 6 hours.
- Settings → **Series**: *Download the next episode while you watch* (on by default).

**Audio & subtitles remembered per series**
- Choose Romanian subtitles (or *Off*, or an audio language) once in an episode: every episode of that series
  starts the same way, including online subtitles. Other series and movies keep your general settings.

**Watched ✓**
- Finishing a movie or episode (92 %+) marks it **watched**: ✓ on posters and episode cards, "✓ Watched" captions,
  progress bars on movie posters you've started.
- **✓ Mark season watched / ↺ unwatched** next to the season tabs, **○ Mark watched** on movie pages.
- *Play* on a series page now continues **after the last episode you watched**.

**Bridge**
- `GET /api/episode/{id}/next`, `POST /api/episode/{id}/prefetch-next`. Update the bridge too (v0.9.0).

## v0.8.6 (2026-11-20): Connect screen reachable with the remote (app only)

- **Fix: on the first "Welcome / connect to the bridge" screen (and Settings), ▼ could not leave the text
  fields**, so *Save & test* could not be reached. ▲/▼ now move between the address, the API key and the buttons;
  *Next* / *Done* on the on-screen keyboard also jump to the next field / to *Save & test*.
- All text fields share the same fix (the Search box already had it). New automated test for the setup screen.

## v0.8.5 (2026-11-19): ▲ / ▼ no longer skip rows (app only)

- **Fix: ▼ jumped from *More like this* straight to *Details*, and ▲ from *Reviews* straight back to the episodes**,
  skipping *More from this cast & crew*, *More from <studio / network>*, *More with…*, *More from…*.
  Those rows loaded their posters only when they came on screen and forgot them when they scrolled off, so when the
  D-pad arrived they were still empty and the TV jumped over them.
  Now every row of a movie/series page starts loading as soon as the page opens and keeps its posters while
  you are on the page, so each ▼/▲ stops on the next row. *⟳ Refresh* still reloads everything.
- Tests now simulate a real network (rows answer after a delay); the old version fails them, this one passes.

## v0.8.4 (2026-11-19): ▲ / ▼ move one row at a time again (app only)

- **Fix (from v0.8.2): ▲ jumped from the bottom straight to the buttons**, skipping *More from…*, *More with…* and
  *Reviews*, and ▼/▲ felt "stuck" at the ends. v0.8.2 took over the arrow keys itself; that is removed.
- Instead, the information blocks without buttons (**Details**, "No reviews on TMDB yet") can now be selected,
  with a soft outline. So normal TV navigation reaches the very bottom of every movie and series page and walks
  back up row by row.
- New automated test: ▼ to the bottom, then ▲ must land on *Reviews*, then *More with…* (it fails on v0.8.3).

## v0.8.3 (2026-11-19): Video is full screen again (app only)

- **Fix: movies played inside a blue frame.** The *Screen margins* setting (v0.8.1) also shrank the video player.
  Margins now apply only to menus and pages; the video always uses the whole screen. The player's own controls
  already keep a safe distance from the edges.
- Only the TV app changed; the bridge stays at v2.1.1.

## v0.8.2 (2026-11-19): Never stuck at the bottom of a page (app only)

- **Fix: ▼ got stuck before the end of movie / series / actor pages** when the last part (e.g. *Details*) has nothing
  selectable. Now, when ▼ has nowhere to go but the page continues, it scrolls to the very end so everything is
  shown; ▲ likewise scrolls back to the top. Covered by an automated test that presses ▼ on a TV-sized screen and
  checks the *Details* panel becomes visible (it fails without the fix).
- Only the TV app changed; the bridge stays at v2.1.1.

## v0.8.1 (2026-11-19): Bottom edge, cast & crew tiles, refresh

- **Fix: the bottom of pages was cut off.** Pages now scroll so the focused row always ends well above the bottom
  edge, and there is a new **Settings → Screen margins** (None / Small / **Medium** / Large) for TVs that crop the
  picture edges (overscan). It shrinks the whole interface into the visible area and applies immediately.
- Movie & series pages: Plex-style tiles with **title and year** under each poster, and these rows:
  **More from this cast & crew** (director + main actors combined), **More from \<studio / network\>**,
  **More with \<lead actor\>**, **More from \<director / creator\>**, **Reviews** (shown even when there are none yet).
- **⟳ Refresh** on movie and series pages: Radarr/Sonarr re-read the title, cached TMDB data is dropped and the page
  reloads with fresh metadata.
- The home screen tells you when the **bridge is older than the app** (newer rows need the newer bridge).
- Bridge: `POST /api/movie/{tmdbId}/refresh`, `POST /api/series/{tvdbId}/refresh`.

## v0.8.0 (2026-11-19): More to discover, easier to move around

**Movie & series pages**
- New rows: **More from <studio / TV network>**, **More with <lead actor>**, **More from <director>**, and
  **Reviews** (reader reviews from TMDB, your language first; OK opens the full review, ▲/▼ scroll it).
- **＋ My list** button on every movie and series; *My list* row on the home screen and a *My list* page.
- **Fix: stuck on the buttons.** Moving up to the first buttons now always scrolls back to the very top of the
  page (movies, series and people), so the title and description are visible again.
- People pages: "Read more" only when there is more to read; otherwise focus starts on *Known for*.

**Choose stream**
- Episodes: **This episode | Whole season** switch. If nobody uploaded the single episode, pick a **season pack**
  (marked 📦) or "Best season pack"; the episode streams from inside the pack. Sonarr monitors the whole season so it
  imports every episode.

**Search**
- **Fix: ▼ did nothing in the search box.** ▲/▼ now leave the text field.
- Searches **people** too (actors, directors) — open their page and filmography.
- **Recent searches** as quick buttons; results update while you type; **🎤 Voice** search (if the TV has speech
  recognition); results stay when you come back.

**Home & navigation**
- **Back returns where you were**: the home screen keeps its position and the selected card (no reload).
- **Top 10 series today** row. Gear menu: **All movies**, **All series**, **My list** — poster grids with sorting
  (Recently added, A–Z, Year, Rating, On your server first) and library filters (e.g. Kids movies).
- More space at the bottom of every page, so nothing sits on the TV's edge.

**Bridge**
- `GET /api/reviews/{movie|tv}/{tmdbId}`, `GET /api/more/company/{movie|tv}/{id}`, people in `/api/search`,
  `scope=season` for episode releases / grab / auto (SeasonSearch), studios & networks in metadata.

## v0.7.5 (2026-11-18): Subtitle downloads fixed (HTTP 422)

- **Fix (bridge): every online subtitle failed with HTTP 422.** The download address
  `/api/subtitles/file/<id>` was being matched by the subtitle *search* address (`/api/subtitles/<kind>/<id>`),
  which expects a number, so every download was rejected. This was also the underlying reason online subtitles
  never appeared in earlier versions. The routes are now ordered correctly and covered by an HTTP-level test.
- TV app: shows the bridge's real error text for rejected requests instead of a bare status code.

## v0.7.4 (2026-11-18): Romanian subtitle sites, fixes from TV testing

**Subtitles**
- **New built-in Romanian sources: RegieLive, Titrari.ro, Subtitrari-noi.ro** (no account needed), plus
  **Subs.ro** through its official API (free key from your subs.ro account). All sources are searched at once.
  How these sites are queried was learned from the GPL-2 Kodi add-ons by *Sarsailă*; this is an independent
  implementation. Tested against the real sites: e.g. *The Matrix* → 26 RegieLive + 8 Titrari.ro subtitles,
  *Breaking Bad S01E03* → 17 RegieLive + 6 Titrari.ro.
- Results are matched by **IMDb id** (Titrari.ro, Subtitrari-noi.ro, Subs.ro) or title + year (RegieLive).
- **RAR / 7z archives** supported (bridge image now includes `bsdtar`); **season packs**: the right episode is
  taken from the archive; **multi-film packs**: the right film is chosen by year and file name.
- **MicroDVD** (`{100}{290}…`) subtitles are converted to SRT.
- Setup page: checkboxes per Romanian site, Subs.ro key, **Test sources** (shows how many subtitles each source
  finds, from your server).
- **Fix: "Could not download … HTTP 402".** Services answer 402/429 when your connection hit their daily download
  limit. The TV now automatically tries up to 3 other subtitles in the same language (other services first), explains
  the limit, and the bridge marks that service "daily limit reached" for an hour.

**TV app**
- **Fix: movie/series pages opened scrolled down** with the title hidden (Android TV's default scrolling keeps the
  focused button 30 % down the screen). Detail pages now scroll only when needed.
- **Fix: clipped edges** on focused cards; the focused row now also shows its title. Content keeps a safer distance
  from the screen edges for TVs that crop (overscan).
- **"Exit Streaminc?"** confirmation when pressing Back on the home screen (Stay is pre-selected).

**Bridge**
- Kids folders named like **kmovies / kseries / k_tv** are recognised (label "Kids movies").

## v0.7.3 (2026-11-17): Clean interface

**TV app**
- **Side rail removed.** Screens use the full width again.
- Two quiet icons at the top right, faded until you move up to them:
  - **Search**: the magnifying glass.
  - **Gear**: a small menu with **Downloads & seeding** and **Settings**.
  - On other pages, a **Home** icon appears next to them.

## v0.7.2 (2026-11-17): Streaming starts in seconds again

**Bridge**
- **Fix: "Play" kept loading until ~70-80 % was downloaded.** qBittorrent's API can only *toggle* sequential
  download, and its info can lag a moment; the bridge checked every 2 s and could toggle twice, which switched
  sequential download **off** again. Downloads then came in random order, so the start of the film was only
  complete near the end. Now each setting is toggled at most once per torrent (locked, with a cooldown).
- Readiness now counts only data **continuous from the start** of the file (what the player can actually play):
  playback starts once ~20 MB (or 1 % of the file) is ready.
- Seeding safety on the setup page also checks Radarr/Sonarr's **Sequential Order** and **First and Last First**
  options, so new downloads are streamable from the first second.

**TV app**
- The waiting screen shows how much is ready and warns when qBittorrent isn't downloading in order.

## v0.7.1 (2026-11-17): Subtitles fixed, pluggable subtitle services

**TV app**
- **Fix: online subtitles didn't appear.** Picking one only reloaded the video. Online subtitles are now downloaded
  as text and **drawn by the app** over the video: no reload, and if a download fails the reason is shown on screen.
- **Instant subtitle sync**: the ±0.25 s buttons apply immediately (no rebuffering).
- Online subtitles follow the Style settings (size, outline/shadow/box, colour, position) and move up while the
  controls are visible.

**Bridge**
- Subtitle services are now **providers**: Stremio add-ons from the setup page (no code), or your own service in
  one Python file (`bridge/app/providers/example_provider.py` is a ready template). One failing service no longer
  hides the others.

**Docs**
- README: "Adding subtitle services" and "More indexers with Prowlarr".

## v0.7.0 (2026-11-17): Plex-style redesign

**TV app**
- **Home**: Plex-style layout with a slim **side rail** (Home, Search, Downloads, Settings) that widens on focus,
  and a **spotlight panel** that shows the focused title (artwork, rating, genres, overview).
  Rows now **scroll smoothly**: the focused row always settles at the same height and each row remembers where you were.
- **More to watch**: new rows *Popular movies*, *Popular series*, two daily TV-genre rows, a rotating
  *Best of the 80s/90s/…* row and *Recently added* from your server, on top of the existing rows.
- **Detail pages** (movies & series): IMDb + TMDB ratings, age rating, **file badges** (4K, HDR10, HEVC, Atmos…),
  tagline, director and stars, buttons **Play / Resume / From start / Trailer / Choose stream**, then
  **Cast & crew** (photos), **Trailers & extras** (YouTube), **More like this** and a **Details** panel
  (studio, release, collection, IMDb id, file, size, release group, audio and subtitle languages).
- **Series**: *Play / Resume SxxEyy* (next episode), season chips and **episode cards in a row** with the focused
  episode's summary below.
- **Actor pages**: photo, biography, birth date/place, IMDb id and **Known for** filmography (open any title).
- **Trailers** open in the YouTube app (or SmartTube / browser).
- **Player**: new Plex-style controls (seek bar with scrubbing, ⟲10 / play / 30⟳, Subtitles, Audio, Style).
  - **Subtitles menu**: Off, tracks inside the file, online subtitles **grouped by language** with
    "★ matches your file", and **sync** (±0.25 s steps) for online subtitles.
  - **Audio menu**: every track with language, codec and channels; commentary tracks are labelled.
  - **Style**: size, outline/shadow/box background, white/yellow, bottom/raised. Saved for all videos.
- **Fix: commentary audio was chosen by default.** The player now skips commentary/audio-description tracks and
  picks your preferred audio language → the file's default track → most channels.
- **Settings**: preferred audio language; app and bridge versions shown.

**Bridge**
- `GET /api/meta/{movie|tv}/{tmdbId}`: cast, crew, trailers, tagline, certification, IMDb id.
- `GET /api/person/{id}`: actor/director page with filmography (library titles marked).
- Movie details include **file info** (resolution, codec, HDR, audio, size, release group) and the IMDb rating.
- Subtitle downloads accept `?offset=ms` (sync).
- New home rows (popular, TV genres, decades). Health shows the bridge version.

## v0.6.0: Hardlinks & disks
- Hardlink clean-up tool (`tools/dedupe_hardlinks.py`): replaces identical library copies with hardlinks to the
  seeding torrent files; dry run by default, never deletes, detects separate mount points.
- Seeding safety: same-disk check uses the real Radarr/Sonarr root folders and qBittorrent save path.

## v0.5.0: Kids libraries
- Several Radarr/Sonarr root folders (e.g. Movies + Kids movies): automatic kids suggestion, "Save to" and
  "Move to" on detail pages, one home row per library, folder check per root folder.

## v0.4.0: Remote control & subtitles
- HDMI-CEC / IR media keys (play, pause, stop, FF, rewind) via MediaSession.
- Progress bar always reachable with the D-pad.
- Online subtitles (OpenSubtitles v3 + any Stremio subtitle add-on), auto-download in your language,
  UTF-8 conversion and Romanian diacritics fix.

## v0.3.0: Setup page & diagnostics
- Bridge web setup page with per-service tests, settings saved in `/config/settings.json`.
- Folder check with plain-language fixes; seeding-safety check (hardlinks, Remove Completed, seeding limits).

## v0.2.0: Navy redesign
- Navy theme, Netflix-style home with TMDB rows, More like this, qBittorrent API-key auth, Android 6/7 crash fix.

## v0.1.0: First release
- Android TV app + bridge for Radarr, Sonarr and qBittorrent: search, choose streams, stream while downloading,
  never deletes, keeps seeding.
