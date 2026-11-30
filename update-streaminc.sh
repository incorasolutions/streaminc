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
# 3. first time only: writes docker-compose.override.yml with the folders below
# 4. rebuilds and restarts the container
#
# Nothing in your media folders is touched.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZIP="${ZIP:-$HERE/streaminc-source.zip}"                   # the new zip: next to this script
DEST="${DEST:-/mnt/docker/streaminc}"                      # where Streaminc lives
BRIDGE="$DEST/streaminc/bridge"

# Your folders (left side = this server, right side = the path inside Radarr/Sonarr/qBittorrent).
# Used only the first time, to create docker-compose.override.yml. Edit that file afterwards.
VOLUMES=(
  "/mnt/media/downloads:/downloads:ro"
  "/mnt/media/movies:/movies:ro"
  "/mnt/media/series:/tv:ro"
  "/mnt/media/kids_movies:/kmovies:ro"
  "/mnt/media/kids_series:/kids:ro"
)

say() { printf '\n\033[1;34m==>\033[0m %s\n' "$*"; }

[ -f "$ZIP" ] || { echo "Not found: $ZIP" >&2; exit 1; }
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
if [ ! -f "$OVERRIDE" ]; then
  say "Creating $OVERRIDE with your folders"
  {
    echo "# Your folders (kept across updates). Left side = this server, right side = inside the container."
    echo "services:"
    echo "  streaminc:"
    echo "    volumes:"
    for v in "${VOLUMES[@]}"; do echo "      - $v"; done
  } > "$OVERRIDE"
else
  say "Keeping your folder lines in $OVERRIDE"
fi
for v in "${VOLUMES[@]}"; do
  host="${v%%:*}"
  [ -d "$host" ] || echo "   warning: $host does not exist on this server"
done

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
