#!/bin/sh
# assemble.sh <trixie-runtime.tar> <cpython.tar> <runtime-deps.txt> <out.tar>   (as root)
# The final image filesystem: the locked runtime rootfs plus /usr/local from the CPython build, nothing else. Every
# Debian package the installed binaries link (runtime-deps.txt, from the build's ldd walk) must already be in the
# runtime rootfs: a missing library fails here instead of at import time.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
. "$here/versions.env"
SOURCE_DATE_EPOCH=$(date -u -d "$(echo "$SNAPSHOT" | sed -E 's/(....)(..)(..)T(..)(..)(..)Z/\1-\2-\3T\4:\5:\6Z/')" +%s)
base=$1; py=$2; deps=$3; out=$4
missing=$(cut -d= -f1 "$here/trixie-runtime.lock" | LC_ALL=C sort -u | LC_ALL=C comm -13 - "$deps")
[ -z "$missing" ] || { echo "assemble: CPython links packages missing from trixie-runtime: $missing" >&2; exit 1; }
root=$(mktemp -d); trap 'rm -rf "$root"' EXIT
chmod 0755 "$root"
tar -C "$root" --numeric-owner -xpf "$base"
tar -C "$root" --numeric-owner -xpf "$py"
chroot "$root" /sbin/ldconfig
# ldconfig's aux-cache records inode numbers and ctimes of the libraries it read: different on every run, and only a
# speed-up for the next ldconfig (Debian's reproducible-builds practice is to drop it)
rm -f "$root/var/cache/ldconfig/aux-cache"
tar --sort=name --numeric-owner --mtime="@$SOURCE_DATE_EPOCH" --clamp-mtime \
    --pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime --format=posix \
    -C "$root" -cf "$out" .
echo "assemble: $(sha256sum "$out" | cut -d' ' -f1) $out"
