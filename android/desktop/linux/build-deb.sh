#!/usr/bin/env bash
# Builds Streaminc-linux.deb (Zorin OS, Ubuntu, Debian, Linux Mint… 64-bit):
#   build-deb.sh <Streaminc.jar> <version> <output .deb> <make_icon.py>
# Installs /opt/streaminc/Streaminc.jar, the "streaminc" command, an app-menu entry and the icon.
# Java 17+ and VLC come from the system's packages (Software Install / apt pulls them in).
set -euo pipefail
JAR="$1"; VERSION="$2"; OUT="$3"; ICON_PY="$4"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
R="$WORK/root"
mkdir -p "$R/DEBIAN" "$R/opt/streaminc" "$R/usr/bin" "$R/usr/share/applications" "$R/usr/share/icons/hicolor/256x256/apps"
cp "$JAR" "$R/opt/streaminc/Streaminc.jar"
python3 "$ICON_PY" "$WORK/streaminc.ico" "$R/usr/share/icons/hicolor/256x256/apps/streaminc.png"

cat > "$R/usr/bin/streaminc" <<'SH'
#!/bin/sh
# streaminc: starts the app with Java 17 or newer (the newest installed one).
for j in /usr/lib/jvm/java-25-openjdk-*/bin/java /usr/lib/jvm/java-21-openjdk-*/bin/java /usr/lib/jvm/java-17-openjdk-*/bin/java; do
  [ -x "$j" ] && exec "$j" -Xmx1g -Dstreaminc.installed=deb -jar /opt/streaminc/Streaminc.jar "$@"
done
exec java -Xmx1g -Dstreaminc.installed=deb -jar /opt/streaminc/Streaminc.jar "$@"
SH
chmod 755 "$R/usr/bin/streaminc"

cat > "$R/usr/share/applications/streaminc.desktop" <<'DT'
[Desktop Entry]
Type=Application
Name=streaminc
Comment=Your movies, series, music and Live TV from your Streaminc bridge
Exec=streaminc
Icon=streaminc
Terminal=false
Categories=AudioVideo;Video;Player;
StartupWMClass=com-streaminc-desktop-MainKt
DT

SIZE=$(du -sk "$R/opt" | cut -f1)
cat > "$R/DEBIAN/control" <<CTL
Package: streaminc
Version: $VERSION
Section: video
Priority: optional
Architecture: amd64
Maintainer: streaminc <streaminc@localhost>
Installed-Size: $SIZE
Depends: openjdk-21-jre | openjdk-17-jre | openjdk-25-jre, vlc, libvlc5
Description: streaminc for Linux
 Your movies, series, music and Live TV from your Streaminc bridge (Radarr, Sonarr,
 qBittorrent): browse, request, and play with VLC. Pairs once at home, then connects
 securely at home and from anywhere.
CTL
mkdir -p "$(dirname "$OUT")"
dpkg-deb --root-owner-group -Zxz --build "$R" "$OUT" >/dev/null
echo "Built $OUT ($(du -h "$OUT" | cut -f1))"
