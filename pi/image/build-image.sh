#!/usr/bin/env bash
# Builds streamincOS-<version>.img.xz: Raspberry Pi OS Lite (64-bit, Debian 13) with streaminc set up, ready to
# flash with Raspberry Pi Imager onto an SD card or an SSD.
#
#   sudo pi/image/build-image.sh <streamincOS version> <Streaminc-pi-X.Y.Z.deb> [output folder]
#   (streamincOS has its own version, e.g. 1.0.0; the streaminc app inside keeps its own, e.g. 0.45.1)
#
# Runs on Linux as root: on an arm64 machine (a Pi) as it is, on a PC with qemu-user-static (arm64 emulation).
# Needs: curl xz-utils fdisk e2fsprogs dosfstools mtools util-linux.
#
# Disk layout:  1 boot (FAT)   2 system (ext4, 5 GB, protected = read-only while it runs)
#               3 data (ext4 "streamincdata": streaminc's settings, pairing and log; grows to the rest of the disk
#                 at the first start)
# The first start also gives the disk its own ID, turns protection on and restarts once.
set -euo pipefail

VERSION="${1:?version, e.g. 0.44.0}"
DEB="$(realpath "${2:?the Streaminc-pi .deb}")"
OUT="$(realpath "${3:-.}")"
BASE_URL="${STREAMINCOS_BASE_URL:-https://downloads.raspberrypi.com/raspios_lite_arm64_latest}"
WORK="${STREAMINCOS_WORK:-$OUT/streamincos-work}"
ROOT_MB=5120
DATA_MB=128
NAME="streamincOS-$VERSION"

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
die() { echo "build-image: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run it as root (sudo)"
for t in curl xz sfdisk losetup e2fsck resize2fs mkfs.ext4 mkfs.vfat mcopy fstrim chroot; do
  command -v "$t" >/dev/null || die "missing tool: $t"
done
[ "$(uname -m)" = aarch64 ] || [ -e /proc/sys/fs/binfmt_misc/qemu-aarch64 ] || \
  die "this PC can't run Raspberry Pi (arm64) programs: install qemu-user-static (and binfmt-support)"
[ "$(dpkg-deb -f "$DEB" Package 2>/dev/null)" = streaminc-tv ] || die "$DEB is not a streaminc-tv package"

mkdir -p "$WORK" "$OUT"
cd "$WORK"
R="$WORK/root"
B="$WORK/bootfs"
LOOPS=()

cleanup() {
  set +e
  for m in var/lib/streaminc boot/firmware dev/pts dev proc sys; do mountpoint -q "$R/$m" && umount -l "$R/$m"; done
  mountpoint -q "$R" && umount -l "$R"
  for l in "${LOOPS[@]}"; do losetup -d "$l" 2>/dev/null; done
}
trap cleanup EXIT

loop() {  # loop <start sector> <sectors>: a loop device for one partition of the image
  local l
  l=$(losetup -f --show -o $(($1 * 512)) --sizelimit $(($2 * 512)) "$WORK/$NAME.img")
  LOOPS+=("$l")
  echo "$l"
}

# ---------------------------------------------------------------- 1. Raspberry Pi OS Lite, checked
if [ ! -f base.img.xz ]; then
  say "Downloading Raspberry Pi OS Lite (64-bit)"
  url=$(curl -fsIL -o /dev/null -w '%{url_effective}' "$BASE_URL")
  curl -fL --progress-bar -o base.img.xz.part "$url"
  sum=$(curl -fsL "$url.sha256" | cut -d' ' -f1)
  [ "$(sha256sum base.img.xz.part | cut -d' ' -f1)" = "$sum" ] || die "download damaged (SHA-256 differs)"
  echo "$url" > base.url
  mv base.img.xz.part base.img.xz
fi
say "Base: $(basename "$(cat base.url 2>/dev/null || echo base.img.xz)")"
xz -dc base.img.xz > "$NAME.img"

# ---------------------------------------------------------------- 2. partitions: boot, system 5 GB, data
DUMP=$(sfdisk -d "$NAME.img")
LABEL_ID=$(awk '/^label-id:/ {print $2}' <<<"$DUMP")
read -r P1S P1N < <(awk -F'[=,]' '/img1 :/ {gsub(/ /,""); print $2, $4}' <<<"$DUMP")
read -r P2S P2N < <(awk -F'[=,]' '/img2 :/ {gsub(/ /,""); print $2, $4}' <<<"$DUMP")
NEW2N=$((ROOT_MB * 2048))
[ "$NEW2N" -ge "$P2N" ] || die "the base system is bigger than $ROOT_MB MB"
P3S=$((P2S + NEW2N))
P3N=$((DATA_MB * 2048))
truncate -s $(((P3S + P3N) * 512)) "$NAME.img"
sfdisk -q --no-reread --no-tell-kernel "$NAME.img" <<EOF
label: dos
label-id: $LABEL_ID
start=$P1S, size=$P1N, type=c
start=$P2S, size=$NEW2N, type=83
start=$P3S, size=$P3N, type=83
EOF
LR=$(loop "$P2S" "$NEW2N")
e2fsck -fy "$LR" >/dev/null || [ $? -le 1 ] || die "the base system's file system has errors"
resize2fs -f "$LR" >/dev/null
LD=$(loop "$P3S" "$P3N")
mkfs.ext4 -q -F -L streamincdata "$LD"

# The boot partition (FAT) is edited as a folder and written back at the end (no FAT driver needed).
rm -rf "$B"; mkdir -p "$B"
mcopy -s -n -i "$NAME.img@@$((P1S * 512))" '::*' "$B/"
FAT_LABEL=$(mlabel -s -i "$NAME.img@@$((P1S * 512))" :: | sed -n 's/^ *Volume label is \(.*\)$/\1/p' | tr -d ' ')

# ---------------------------------------------------------------- 3. streaminc inside the system (chroot)
mkdir -p "$R"
mount "$LR" "$R"
mkdir -p "$R/var/lib/streaminc"
mount "$LD" "$R/var/lib/streaminc"
mount --bind "$B" "$R/boot/firmware"
for d in dev dev/pts proc sys; do mount --bind "/$d" "$R/$d"; done
HAD_KEYS=$(find "$R/etc/ssh" -maxdepth 1 -name "ssh_host_*" 2>/dev/null | wc -l)

# Network for apt while building (https; a proxy and its certificate when this machine uses one)
for f in "$R"/etc/apt/sources.list.d/*.sources; do cp -p "$f" "$f.streamincos-build"; sed -i 's#http://#https://#' "$f"; done
mv "$R/etc/resolv.conf" "$R/etc/resolv.conf.streamincos-build" 2>/dev/null || true
cp -L /etc/resolv.conf "$R/etc/resolv.conf" 2>/dev/null || true
{
  P="${HTTPS_PROXY:-${https_proxy:-}}"
  [ -n "$P" ] && printf 'Acquire::https::Proxy "%s";\nAcquire::http::Proxy "%s";\n' "$P" "$P"
  if [ -n "${STREAMINCOS_BUILD_CA:-}" ]; then
    cp "$STREAMINCOS_BUILD_CA" "$R/tmp/streamincos-build-ca.crt"
    echo 'Acquire::https::CAInfo "/tmp/streamincos-build-ca.crt";'
  fi
} > "$R/etc/apt/apt.conf.d/00streamincos-build"
printf '#!/bin/sh\nexit 101\n' > "$R/usr/sbin/policy-rc.d"; chmod 755 "$R/usr/sbin/policy-rc.d"   # start nothing here
cp "$DEB" "$R/tmp/streaminc-tv.deb"

say "Updating Raspberry Pi OS and installing streaminc (this takes a while under emulation)"
chroot "$R" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 /bin/bash -euc '
  apt-get update -q
  apt-get full-upgrade -y -q -o Dpkg::Options::=--force-confold
  apt-get install -y -q -o Dpkg::Options::=--force-confold overlayroot cloud-guest-utils /tmp/streaminc-tv.deb
  STREAMINCOS_IMAGE=1 streamincos setup
  systemctl enable streamincos-firstboot.service
  chown streaminc:streaminc /var/lib/streaminc && chmod 700 /var/lib/streaminc
  apt-get clean
'

say "streamincOS settings"
sed -i 's/ resize//' "$B/cmdline.txt"                       # the data partition grows instead of the system
grep -q "LABEL=streamincdata" "$R/etc/fstab" || \
  printf 'LABEL=streamincdata  /var/lib/streaminc  ext4  defaults,noatime,nofail  0  2\n' >> "$R/etc/fstab"
echo streamincos > "$R/etc/hostname"
sed -i 's/\braspberrypi\b/streamincos/g' "$R/etc/hosts"
printf 'streamincOS %s\nstreaminc %s\nbased on %s\nbuilt %s\n' "$VERSION" "$(dpkg-deb -f "$DEB" Version)" \
  "$(basename "$(cat base.url 2>/dev/null || echo ?)")" "$(date -u +%Y-%m-%d)" > "$R/etc/streamincos-release"

# Leave nothing of the build behind
rm -f "$R/etc/apt/apt.conf.d/00streamincos-build" "$R/tmp/streamincos-build-ca.crt" "$R/tmp/streaminc-tv.deb" "$R/usr/sbin/policy-rc.d"
for f in "$R"/etc/apt/sources.list.d/*.streamincos-build; do mv "$f" "${f%.streamincos-build}"; done
rm -f "$R/etc/resolv.conf"
mv "$R/etc/resolv.conf.streamincos-build" "$R/etc/resolv.conf" 2>/dev/null || true
[ "$HAD_KEYS" -gt 0 ] || rm -f "$R"/etc/ssh/ssh_host_*      # every box makes its own SSH keys at its first start
rm -rf "$R"/var/lib/apt/lists/* "$R"/var/cache/apt/*.bin "$R"/root/.bash_history
find "$R/var/log" -type f -name "*.log" -exec truncate -s 0 {} +

fstrim "$R" >/dev/null 2>&1 || true                          # free space compresses to nothing
fstrim "$R/var/lib/streaminc" >/dev/null 2>&1 || true
for m in var/lib/streaminc boot/firmware dev/pts dev proc sys; do umount "$R/$m"; done
umount "$R"
e2fsck -fy "$LR" >/dev/null || [ $? -le 1 ]
e2fsck -fy "$LD" >/dev/null || [ $? -le 1 ]

# ---------------------------------------------------------------- 4. boot partition back, compress
LB=$(loop "$P1S" "$P1N")
mkfs.vfat -F 32 -n "${FAT_LABEL:-bootfs}" "$LB" >/dev/null
mcopy -s -i "$NAME.img@@$((P1S * 512))" "$B"/* ::
for l in "${LOOPS[@]}"; do losetup -d "$l"; done
LOOPS=()

say "Compressing"
xz -T0 -6 -c "$NAME.img" > "$OUT/$NAME.img.xz"
rm -f "$NAME.img"
(cd "$OUT" && sha256sum "$NAME.img.xz" > "$NAME.img.xz.sha256")
say "Done: $OUT/$NAME.img.xz ($(du -h "$OUT/$NAME.img.xz" | cut -f1))"
