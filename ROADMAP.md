# Streaminc roadmap

The feature list chosen on 2026-11-20 (numbers as in the original proposal). Done items move to the CHANGELOG.

## v0.9.0 (done)
- [x] **1. Continue watching + Up Next autoplay**: "Up next" entries after finishing an episode, 10-second countdown at the end.
- [x] **2. Download the next episode ahead**: while an episode plays, Sonarr fetches the next one.
- [x] **7. Remember audio & subtitle choices per series.**
- [x] **9. Watched ticks ✓ and progress bars**, mark season / movie as watched.

## v0.10.0 (done)
- [x] **3. Skip intro / skip credits**: chapter names in the file + per-series markers. *Later idea*: automatic
  detection by comparing the audio of episodes (needs the whole season on disk).

## v0.11.0 (done)
- [x] **13. Request from your phone**: `/request` page on the bridge; "Requested from your phone" row on the TV.

## v0.12.0 (done)
- [x] Smarter chapter names + Skip recap (rules learned from Intro Skipper's documentation).

## v0.14.0 (done)
- [x] **Automatic intro & credits detection in the bridge** (no Jellyfin needed): compare the audio of a season's
  episodes to find the shared intro; find credits from black / plain-card frames at the end. Runs in the background
  once a season is on the server.

## v0.15.0 (done)
- [x] **12. Rotten Tomatoes / Metacritic / Letterboxd scores** via MDBList (free key).
- [x] New seasons in *Recently added*; fast seeking (hold ◀/▶, repeated ⏩).

## v0.21.0 (done)
- [x] **What to watch** (JustWatch-style explorer with filters), more discovery rows on Home, Top 10 without numbers.

## v0.22.0 (done)
- [x] **Secure connection**: own CA, device certificates at pairing, TLS gate (mutual TLS) on 8788, CA pinning.

## Next releases (agreed, not started)
- [x] **0.23 Remote access** (done): public name + DuckDNS, outside-access check, apps switch home/away by
  themselves. (A VPN such as WireGuard/Tailscale also works: use the home address through the VPN.)
- [x] **0.24 Shared core + Android phone app** (done). Phone later: Music, Live TV, downloads for offline.
- [x] **0.25 Windows app** (done): Compose Desktop + VLC on the shared core; portable zip + MSI build script.
- [x] **0.28 Music & Live TV on the phone and Windows** (done).
- [x] **0.29 Windows installer** (Streaminc-Setup.exe, Java included) (done).
- [x] **0.30 Streaminc Tablet** (separate app, the phone app laid out for big screens) (done).
- [ ] **Full-screen "10-foot" mode on Windows** (inspired by Plex Home Theater: big artwork, keyboard/remote driven).
- [x] **0.33 Music requests (aurral) on phone, tablet and Windows** (done).
- [x] **0.34 streaminc for Linux** (.deb for Zorin OS / Ubuntu) (done).
- [ ] Later: transcoding for slow connections; phone downloads for offline.
- [ ] **Plex-style player & home** (from Plex Media Player / Plex for Kodi): library filters (unwatched, genre,
  year, resolution), post-play screen, theme music on series pages, background-art screensaver, sleep timer.
- [ ] **4. Trakt sync**: history + watchlist both ways, "Up next from Trakt", optional auto-request from the watchlist.
- [x] **5. Profiles with Kids mode** (0.37): "Who's watching?", Kids profiles, PIN to leave, own history per profile.
- [ ] **6. Automatic frame rate & HDR switching** (Settings → Playback, on/off).
- [ ] **8. Calendar + "new episode ready"**: "This week" row from Sonarr's calendar, NEW badges.
- [ ] **14. Collections**: "Complete the collection" rows and "request the missing ones".
- [ ] **15. Your year in Streaminc**: hours watched, top genres, favourite actor.

## Ideas from the *arr ecosystem (researched 2026-11-22; kept: Live TV, Music, Users & invites)
Sources: lklynet/aurral (MIT), wizarrrr/wizarr (MIT), Dispatcharr/Dispatcharr (AGPL-3.0) read from GitHub; the
community-scripts "arr" list read from its GitHub scripts (the website itself was not reachable from the build machine).
Streaminc only *talks* to these apps over their APIs; no code is copied.

### Big features ("one place for everything"), all **optional add-ons**
Each one is off until it is set up on the bridge's setup page; the bridge and the TV app work fully without them,
and the TV only shows an add-on once it is configured.
- [x] **Live TV, part 1 (v0.16.0)**: Tvheadend channels, CH+/CH−/numbers/last channel, now & next, channel list
  with schedule. Still to do: full guide grid, recordings (Tvheadend DVR), Dispatcharr (M3U/XMLTV), home row.
- [ ] **Live TV (Tvheadend / Dispatcharr)**: a real-TV experience on the Raspberry Pi. Channel list + EPG guide grid,
  **CH+ / CH− and number keys on the remote (also via HDMI-CEC)**, "last channel", info banner with now/next.
  Reads the standard **M3U playlist + XMLTV guide** that both Tvheadend and Dispatcharr export (Dispatcharr also offers
  Xtream Codes / HDHomeRun; Tvheadend's own HTTP API as an option). Bridge relays the lists and the stream.
  Later: recordings (Tvheadend DVR / Dispatcharr DVR), catch-up.
- [x] **Music, part 1 (v0.17.0)**: browse & listen (any Subsonic server, e.g. aurral), now playing with synced lyrics.
  Still to do: requests ("want this album") via aurral.
- [x] **Music, part 2 (v0.18.0–v0.18.3)**: SoulSync-style requests via aurral (Lidarr dropped in v0.18.3): catalog search, Get album, Follow artist,
  Requested list, phone Music tab, LRCLIB lyrics. Possible later (from SoulSync): Discover mixes from your listening,
  playlist import (Spotify/YouTube links → wishlist), listening stats.
- [x] **Music, part 3 (v0.19.0)**: aurral's Discover page on the TV (made for you, playlists with previews + Get
  playlist, releases, news, recommended, trending, genre rows); Live TV & Music icons in the top bar.
- [ ] **Music (aurral / Navidrome / any Subsonic server)**: Music section on the TV: artists, albums,
  playlists, radio, a TV-friendly now-playing screen with lyrics. Uses the **Subsonic API** (aurral has one built in;
  also Navidrome, Gonic…). Requests: "want this album" via aurral.
- [x] **Users & invites, part 1 (v0.20.0)**: invite codes and links, own key per device, Standard / Kids,
  download & request on/off, Live TV / Music per user, expiry, revoke / restore. Still to do: per-user watch
  history and "Who's watching?" profiles (with **5. Profiles**).
- [ ] **Users & invites (Wizarr-style)**: Wizarr only knows Plex/Jellyfin/Emby/Navidrome… servers, not Streaminc.
  Better built into the bridge: users with their own key, **invite links / pairing codes** for a new TV, per-user
  access (Kids, which libraries, requests allowed), optional expiry. Builds on **5. Profiles**. (A Wizarr plug-in
  for Streaminc is possible later, since Wizarr is MIT and has per-server clients.)
