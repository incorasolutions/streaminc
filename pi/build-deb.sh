#!/usr/bin/env bash
# Builds streaminc for the TV box (Raspberry Pi OS / Debian 13 "trixie" or newer, any CPU):
#   pi/build-deb.sh <version> <output .deb>
# Python + Qt Quick (PySide6) + mpv, all from Debian's own packages (apt keeps them up to date). No Java.
set -euo pipefail
VERSION="$1"; OUT="$2"
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
R="$WORK/root"
mkdir -p "$R/DEBIAN" "$R/usr/lib/streaminc-tv" "$R/usr/bin" "$R/usr/lib/systemd/system" "$R/usr/lib/udev/rules.d" \
         "$R/usr/share/streaminc-tv" "$R/usr/share/doc/streaminc-tv" "$R/etc/sudoers.d"

grep -q "VERSION = \"$VERSION\"" "$HERE/streaminc_tv/__init__.py" || { echo "streaminc_tv/__init__.py is not $VERSION" >&2; exit 1; }
(cd "$HERE" && find streaminc_tv -type f \( -name '*.py' -o -name '*.qml' -o -name qmldir -o -name '*.conf' -o -name '*.lua' -o -name '*.wav' \) -print0 | \
  xargs -0 -I{} install -D -m 644 {} "$R/usr/lib/streaminc-tv/{}")

cat > "$R/usr/bin/streaminc-tv" <<'SH'
#!/bin/sh
# streaminc on the TV: full screen without a desktop; add --window to try it inside a desktop.
export PYTHONPATH=/usr/lib/streaminc-tv${PYTHONPATH:+:$PYTHONPATH}
exec python3 -m streaminc_tv "$@"
SH
chmod 755 "$R/usr/bin/streaminc-tv"

D="$HERE/debian"
install -m 644 "$D/streaminc-tv.service" "$R/usr/lib/systemd/system/streaminc-tv.service"
install -m 644 "$D/streamincos-update.service" "$D/streamincos-update.timer" "$D/streamincos-firstboot.service" "$D/streaminc-cec.service" \
  "$D/streamincos-clock.service" "$D/streamincos-clock-save.service" "$D/streamincos-clock-save.timer" "$R/usr/lib/systemd/system/"
install -m 644 "$D/71-streaminc-cec.rules" "$R/usr/lib/udev/rules.d/71-streaminc-cec.rules"
install -m 644 "$D/cec-keymap.toml" "$R/usr/share/streaminc-tv/cec-keymap.toml"
install -m 755 "$D/cec-setup" "$R/usr/lib/streaminc-tv/cec-setup"
install -m 755 "$D/cec-follower" "$R/usr/lib/streaminc-tv/cec-follower"
install -m 755 "$D/install-update" "$R/usr/lib/streaminc-tv/install-update"
install -m 755 "$D/os-update" "$R/usr/lib/streaminc-tv/os-update"
mkdir -p "$R/usr/sbin" "$R/usr/share/plymouth/themes/streaminc"
python3 "$D/make-blank-cursor.py" "$R/usr/share/icons/streaminc-blank"      # no mouse pointer on the TV
install -m 644 "$D/plymouth/streaminc.plymouth" "$D/plymouth/streaminc.script" "$D/plymouth/logo.png" "$R/usr/share/plymouth/themes/streaminc/"
install -m 755 "$D/streamincos" "$R/usr/sbin/streamincos"
install -m 440 "$D/sudoers" "$R/etc/sudoers.d/streaminc-tv"
install -m 440 "$D/sudoers-os" "$R/etc/sudoers.d/streaminc-tv-os"   # its own file: an upgrade keeps the old conffile above
install -m 644 "$HERE/README.md" "$R/usr/share/doc/streaminc-tv/README.md"
for s in postinst prerm postrm; do install -m 755 "$D/$s" "$R/DEBIAN/$s"; done
printf "%s\n" /etc/sudoers.d/streaminc-tv /etc/sudoers.d/streaminc-tv-os > "$R/DEBIAN/conffiles"

SIZE=$(du -sk "$R/usr" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" "$D/control.in" > "$R/DEBIAN/control"
mkdir -p "$(dirname "$OUT")"
dpkg-deb --root-owner-group -Zxz --build "$R" "$OUT" >/dev/null
echo "Built $OUT ($(du -h "$OUT" | cut -f1))"
