#!/bin/sh
# rootfs.sh <profile> <out.tar>   (run as root; needs mmdebstrap and the distribution keyrings on the host)
#
# Profiles (package sets are locked in <profile>.lock: every installed package at exactly that version):
#   trixie-runtime  minbase + ca-certificates/netbase/tzdata + the shared libraries python:3.12-slim keeps for
#                   CPython (same set as its ldd-driven apt-mark); this is the base of the experimental image
#   trixie-build    trixie-runtime's sources + the CPython build dependencies of the official python image
#   noble-minbase   Ubuntu noble minbase + apt (ubuntu:noble is the agos-browser base)
#
# All archives come from one snapshot instant (versions.env SNAPSHOT). SOURCE_DATE_EPOCH is that instant, so the
# tarball depends only on the snapshot and the mmdebstrap version, never on when it ran.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
. "$here/versions.env"
profile=$1; out=$2
SOURCE_DATE_EPOCH=$(date -u -d "$(echo "$SNAPSHOT" | sed -E 's/(....)(..)(..)T(..)(..)(..)Z/\1-\2-\3T\4:\5:\6Z/')" +%s)
export SOURCE_DATE_EPOCH
lock="$here/$profile.lock"
# LOCK_WRITE=1 (maintainer only, when the snapshot moves) records the lock instead of checking it
[ -s "$lock" ] || [ "${LOCK_WRITE:-0}" = 1 ] || { echo "rootfs: missing lock $lock" >&2; exit 1; }

deb="http://snapshot.debian.org/archive/debian/$SNAPSHOT"
debsec="http://snapshot.debian.org/archive/debian-security/$SNAPSHOT"
ubu="https://snapshot.ubuntu.com/ubuntu/$SNAPSHOT"
runtime_pkgs="ca-certificates netbase tzdata libbz2-1.0 libdb5.3t64 libffi8 libgdbm6t64 liblzma5 libncursesw6 \
libreadline8t64 libsqlite3-0 libssl3t64 libtinfo6 libuuid1 zlib1g"
build_pkgs="dpkg-dev g++ gcc libbluetooth-dev libbz2-dev libc6-dev libdb-dev libffi-dev libgdbm-dev liblzma-dev \
libncursesw5-dev libreadline-dev libsqlite3-dev libssl-dev make uuid-dev xz-utils zlib1g-dev"

# the shipped image keeps a deb822 source pointing at the same snapshot (the layout sandbox_worker/deb_pin.sh
# expects: no sources.list, one debian.sources), so a derived image resolves the same archive state
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cat > "$work/debian.sources" <<SRC
Types: deb
URIs: $deb
Suites: trixie trixie-updates
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
Check-Valid-Until: no

Types: deb
URIs: $debsec
Suites: trixie-security
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
Check-Valid-Until: no
SRC
chmod 0644 "$work/debian.sources"

case "$profile" in
  trixie-runtime|trixie-build)
    pkgs=$runtime_pkgs; [ "$profile" = trixie-build ] && pkgs="$runtime_pkgs $build_pkgs"
    set -- --variant=minbase --keyring=/usr/share/keyrings/debian-archive-keyring.gpg \
      --aptopt='Acquire::Check-Valid-Until "false"' --aptopt='Acquire::Retries "5"' \
      --include="$(echo $pkgs | tr ' ' ',')" \
      --customize-hook='rm -f "$1/etc/apt/sources.list"' \
      --customize-hook="upload $work/debian.sources /etc/apt/sources.list.d/debian.sources" \
      trixie "$out" "deb $deb trixie main" "deb $deb trixie-updates main" "deb $debsec trixie-security main" ;;
  noble-minbase)
    # apt explicitly: mmdebstrap 1.4.x (the Ubuntu 24.04 runner's) leaves it out of an Ubuntu minbase, 1.5.x does
    # not, and ubuntu:noble ships it; the lock is the same either way
    set -- --variant=minbase --keyring=/usr/share/keyrings/ubuntu-archive-keyring.gpg \
      --aptopt='Acquire::Check-Valid-Until "false"' --aptopt='Acquire::Retries "5"' --include=apt \
      noble "$out" "deb $ubu noble main" "deb $ubu noble-updates main" "deb $ubu noble-security main" ;;
  *) echo "rootfs: unknown profile $profile" >&2; exit 1 ;;
esac
# the lock is checked inside the chroot before the tarball is written: any package not at exactly its locked
# version, or any package not in the lock, fails the build
mmdebstrap --customize-hook='chroot "$1" dpkg-query -W -f="\${Package}=\${Version}\n" | LC_ALL=C sort > "$1/tmp/installed.lock"' \
  --customize-hook="copy-out /tmp/installed.lock $work" \
  --customize-hook='rm -f "$1/tmp/installed.lock"' "$@"
got="$work/installed.lock"
if [ "${LOCK_WRITE:-0}" = 1 ]; then cp "$got" "$lock"; fi
# one-line sources are "deb URI SUITE COMPONENT...": each suite (pocket) needs its own line, or the extra suites are
# silently read as components and the -updates/-security fixes never arrive (the lock check is what caught that)
if ! diff -u "$lock" "$got"; then
    cp "$got" "$out.packages.mismatch"
    echo "rootfs: $profile does not match $lock (resolved set kept in $out.packages.mismatch)" >&2; exit 1
fi
cp "$got" "$out.packages"
echo "rootfs: $profile $(sha256sum "$out" | cut -d' ' -f1) $(wc -l < "$lock") packages (SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH)"
