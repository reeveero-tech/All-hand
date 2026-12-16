#!/bin/sh
# build_cpython.sh  - runs INSIDE the trixie-build rootfs (docker run --network none), as root.
#   in:  /in/Python-$PYTHON_VERSION.tar.xz (sha256 + Sigstore already verified outside), /in/versions.env
#   out: /out/cpython.tar       /usr/local as installed, deterministic tar (sorted, owner 0, mtime clamped)
#        /out/runtime-deps.txt  Debian packages owning every shared library the installed binaries link
#        /out/build-info.txt    configure flags, compiler, SOURCE_DATE_EPOCH
# Same configure flags and CFLAGS/LDFLAGS as the official python:3.12 Dockerfile (docker-library/python), except
# --enable-optimizations (PGO) and --with-lto, left out here: PGO profiles depend on the timing of the training run,
# so they are not expected to be reproducible, and the run would take far longer. Same post-install cleanup (no
# tests, no .pyc, no static libpython).
set -eux
. /in/versions.env
SOURCE_DATE_EPOCH=$(date -u -d "$(echo "$SNAPSHOT" | sed -E 's/(....)(..)(..)T(..)(..)(..)Z/\1-\2-\3T\4:\5:\6Z/')" +%s)
export SOURCE_DATE_EPOCH PYTHONHASHSEED=0 LC_ALL=C.UTF-8 TZ=UTC
echo "$PYTHON_SHA256  /in/Python-$PYTHON_VERSION.tar.xz" | sha256sum -c -
rm -rf /usr/src/python && mkdir -p /usr/src/python
tar --extract --directory /usr/src/python --strip-components=1 --file "/in/Python-$PYTHON_VERSION.tar.xz"
cd /usr/src/python
gnuArch="$(dpkg-architecture --query DEB_BUILD_GNU_TYPE)"
./configure --build="$gnuArch" --enable-loadable-sqlite-extensions --enable-option-checking=fatal \
    --enable-shared --with-ensurepip > /out/configure.log 2>&1 || { tail -60 /out/configure.log; exit 1; }
nproc="$(nproc)"
EXTRA_CFLAGS="$(dpkg-buildflags --get CFLAGS) -fno-omit-frame-pointer -mno-omit-leaf-frame-pointer"
LDFLAGS="$(dpkg-buildflags --get LDFLAGS) -Wl,--strip-all"
make -j "$nproc" "EXTRA_CFLAGS=${EXTRA_CFLAGS}" "LDFLAGS=${LDFLAGS}" > /out/make.log 2>&1 || { tail -80 /out/make.log; exit 1; }
rm python
make -j "$nproc" "EXTRA_CFLAGS=${EXTRA_CFLAGS}" "LDFLAGS=${LDFLAGS} -Wl,-rpath='\$\$ORIGIN/../lib'" python >> /out/make.log 2>&1
make install > /out/install.log 2>&1 || { tail -60 /out/install.log; exit 1; }
# the modules the official build reports as missing must be the same here (checked again by probe.py)
# (empty file: make reported no missing or failed optional module)
grep -A12 -E 'necessary bits to build|Failed to build|could not be built|were not built|following modules' \
    /out/make.log > /out/missing-modules.txt || [ "$?" = 1 ]
cd /
find /usr/local -depth \( \( -type d -a \( -name test -o -name tests -o -name idle_test \) \) \
    -o \( -type f -a \( -name '*.pyc' -o -name '*.pyo' -o -name 'libpython*.a' \) \) \) -exec rm -rf '{}' +
for src in idle3 pip3 pydoc3 python3 python3-config; do
    dst="$(echo "$src" | tr -d 3)"; [ -s "/usr/local/bin/$src" ]; [ ! -e "/usr/local/bin/$dst" ]; ln -svT "$src" "/usr/local/bin/$dst"
done
ldconfig
# runtime packages: the same ldd walk the official Dockerfile uses to decide what survives in -slim
find /usr/local -type f -executable -not -name '*tkinter*' -exec ldd '{}' ';' \
  | awk '/=>/ { so = $(NF-1); if (index(so, "/usr/local/") == 1) { next }; gsub("^/(usr/)?", "", so); printf "*%s\n", so }' \
  | sort -u | xargs -r dpkg-query --search | awk 'sub(":$", "", $1) { print $1 }' | sed 's/:amd64$//' \
  | LC_ALL=C sort -u > /out/runtime-deps.txt
PYTHONDONTWRITEBYTECODE=1 /usr/local/bin/python3 --version
{ echo "python=$PYTHON_VERSION"; echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"; echo "gnuArch=$gnuArch"
  echo "EXTRA_CFLAGS=$EXTRA_CFLAGS"; echo "LDFLAGS=$LDFLAGS"; gcc --version | head -1
  PYTHONDONTWRITEBYTECODE=1 /usr/local/bin/python3 -c 'import sys, sysconfig; print(sys.version); print(sysconfig.get_config_var("CONFIG_ARGS"))'
} > /out/build-info.txt
# deterministic archive of /usr/local: name order, numeric owner 0, every mtime clamped to SOURCE_DATE_EPOCH
tar --sort=name --numeric-owner --owner=0 --group=0 --mtime="@$SOURCE_DATE_EPOCH" --clamp-mtime \
    --pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime --format=posix \
    -C / -cf /out/cpython.tar usr/local
sha256sum /out/cpython.tar
