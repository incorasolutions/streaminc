#!/usr/bin/env bash
# Streaminc bridge: install or update in one go.
#
#   bash /path/to/update-streaminc.sh        (with the new streaminc-source.zip in the same folder)
#
# Other places: ZIP=/where/streaminc-source.zip DEST=/where/streaminc/lives bash update-streaminc.sh
#
# 1. copies the new streaminc-source.zip to the docker folder
# 2. unpacks it: replaces the program code only; your settings (bridge/config/) and your
#    folder lines (bridge/docker-compose.override.yml) are kept
# 3. first time only: asks for your folders and writes docker-compose.override.yml
# 4. rebuilds and restarts the container
#
# Nothing in your media folders is touched.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZIP="${ZIP:-$HERE/streaminc-source.zip}"                   # the new zip: next to this script
CONF="$HERE/update-streaminc.conf"                         # remembers where Streaminc lives (written on first run)
[ -f "$CONF" ] && . "$CONF"

say() { printf '\n\033[1;34m==>\033[0m %s\n' "$*"; }

ask() {  # ask "question" default -> answer (the default when there is no terminal)
  local a=""
  if [ -t 0 ]; then read -r -p "$1 [${2}]: " a || true; fi
  printf '%s' "${a:-$2}"
}

[ -f "$ZIP" ] || { echo "Not found: $ZIP" >&2; exit 1; }

# Where Streaminc lives: DEST=..., or update-streaminc.conf, or an earlier install, or ask.
if [ -z "${DEST:-}" ]; then
  if [ -d /mnt/docker/streaminc/streaminc/bridge ]; then DEST=/mnt/docker/streaminc     # installs made before v0.40
  else DEST=$(ask "Folder for Streaminc (program + settings)" "/opt/streaminc"); fi
fi
grep -qs "^DEST=" "$CONF" || echo "DEST=\"$DEST\"" >> "$CONF"
BRIDGE="$DEST/streaminc/bridge"
mkdir -p "$DEST"

say "Copying $(basename "$ZIP") to $DEST"
cp "$ZIP" "$DEST/streaminc-source.zip"

say "Unpacking (settings and folder lines are kept)"
# Replace only code folders, so files removed in a new version don't linger. config/ is never touched.
rm -rf "$BRIDGE/app" "$BRIDGE/tests"
if command -v unzip >/dev/null 2>&1; then
  unzip -oq "$DEST/streaminc-source.zip" -d "$DEST"
else
  python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$DEST/streaminc-source.zip" "$DEST"
fi
mkdir -p "$BRIDGE/config"

# App updates for your devices: the TV and phone apps come in the zip; the Windows app too if its installer
# (Streaminc-Setup.exe) and/or portable zip are next to it.
for WINFILE in Streaminc-Setup.exe Streaminc-windows.zip; do
  if [ -f "$(dirname "$ZIP")/$WINFILE" ]; then
    cp "$(dirname "$ZIP")/$WINFILE" "$DEST/streaminc/android/$WINFILE"
    say "Windows app copied ($WINFILE): Windows PCs will be offered the update"
  fi
done

OVERRIDE="$BRIDGE/docker-compose.override.yml"
if [ -f "$OVERRIDE" ]; then
  say "Keeping your folder lines in $OVERRIDE"
elif [ -t 0 ]; then
  say "Your folders (first install). Left: the folder on this server. Right: the same folder as your"
  echo "    Radarr / Sonarr / qBittorrent containers see it. Leave a folder empty to skip it."
  VOLUMES=()
  while IFS='|' read -r label inside; do
    host=$(ask "  $label on this server" "")
    [ -n "$host" ] || continue
    [ -d "$host" ] || echo "    warning: $host does not exist on this server"
    in=$(ask "  $label as Radarr/Sonarr/qBittorrent see it" "$inside")
    VOLUMES+=("$host:$in:ro")
  done <<'LIST'
Downloads (qBittorrent)|/downloads
Movies|/movies
Series|/tv
Kids movies (optional)|/kmovies
Kids series (optional)|/kids
LIST
  {
    echo "# Your folders (kept across updates). Left side = this server, right side = inside the container."
    echo "# Read-only (:ro): the bridge can never delete or change your files."
    echo "services:"
    echo "  streaminc:"
    echo "    volumes:"
    for v in "${VOLUMES[@]}"; do echo "      - \"$v\""; done
  } > "$OVERRIDE"
  say "Saved your folders in $OVERRIDE (edit it any time, then run this script again)"
else
  cp "$BRIDGE/docker-compose.override.example.yml" "$OVERRIDE"
  say "Wrote $OVERRIDE from the example: put your folders in it, then run this script again"
  exit 0
fi

say "Building and starting the bridge"
cd "$BRIDGE"
docker compose up -d --build

VER=$(grep -m1 -o 'VERSION = "[^"]*"' "$BRIDGE/app/main.py" | cut -d'"' -f2)
code=000
for _ in 1 2 3 4 5 6 7 8 9 10; do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8787/ 2>/dev/null || true)
  [ "$code" = "200" ] && break
  sleep 2
done
if [ "$code" = "200" ]; then say "Done: bridge v$VER is running."
else say "Bridge v$VER built, but not answering yet. Check: docker logs streaminc"; fi
echo "Setup page: http://$(hostname -I 2>/dev/null | awk '{print $1}'):8787"
