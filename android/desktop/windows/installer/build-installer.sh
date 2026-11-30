#!/usr/bin/env bash
# Builds Streaminc-Setup.exe on Linux (no Windows needed):
#   build-installer.sh <Streaminc.jar> <version> <output Streaminc-Setup.exe>
# Needs: makensis (apt install nsis), x86_64-w64-mingw32-gcc (apt install gcc-mingw-w64-x86-64), python3 + Pillow,
# curl, unzip. The Windows Java (Eclipse Temurin 21 JRE) is downloaded once, checked (SHA-256) and cached.
set -euo pipefail
JAR="$1"; VERSION="$2"; OUT="$3"
HERE="$(cd "$(dirname "$0")" && pwd)"
JRE_URL="https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.5%2B11/OpenJDK21U-jre_x64_windows_hotspot_21.0.5_11.zip"
JRE_SHA="1749b36cfac273cee11802bf3e90caada5062de6a3fef1a3814c0568b25fd654"
CACHE="${STREAMINC_CACHE:-$HOME/.cache/streaminc-win}"
mkdir -p "$CACHE"
if ! echo "$JRE_SHA  $CACHE/jre.zip" | sha256sum -c --status 2>/dev/null; then
  echo "Downloading the Windows Java runtime (Temurin 21 JRE)…"
  curl -fsSL -o "$CACHE/jre.zip.part" "$JRE_URL"
  echo "$JRE_SHA  $CACHE/jre.zip.part" | sha256sum -c --status || { echo "Java runtime checksum mismatch" >&2; exit 1; }
  mv "$CACHE/jre.zip.part" "$CACHE/jre.zip"
fi

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
SRC="$WORK/src"; mkdir -p "$SRC/app" "$WORK/jre"
unzip -q "$CACHE/jre.zip" -d "$WORK/jre"
mv "$WORK"/jre/*/ "$SRC/runtime"
cp "$JAR" "$SRC/app/Streaminc.jar"
python3 "$HERE/make_icon.py" "$SRC/streaminc.ico"
cp "$HERE/launcher.c" "$HERE/launcher.rc" "$WORK/"
cp "$SRC/streaminc.ico" "$WORK/streaminc.ico"
(cd "$WORK" && x86_64-w64-mingw32-windres launcher.rc -O coff -o launcher.res.o \
  && x86_64-w64-mingw32-gcc -municode -mwindows -O2 -s -o "$SRC/Streaminc.exe" launcher.c launcher.res.o)
mkdir -p "$(dirname "$OUT")"
makensis -V2 -DVERSION="$VERSION" -DSRC="$SRC" -DOUT="$(cd "$(dirname "$OUT")" && pwd)/$(basename "$OUT")" "$HERE/streaminc.nsi"
echo "Built $OUT ($(du -h "$OUT" | cut -f1))"
