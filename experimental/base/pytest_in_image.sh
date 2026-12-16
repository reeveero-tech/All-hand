#!/bin/sh
# pytest_in_image.sh - runs inside an image (python:3.12-slim or the experimental one) with the repository at /src
# (read-only) and the evidence directory at /ev. TAG names the outputs. The SAME script runs in both images.
#   pip debug --verbose (compatible tags), pip install -r requirements-dev.txt with --report, the wheel and
#   python_requires check (wheel_check.py), then the repository's pytest suite with a JUnit report.
# Exit status: setup errors fail; pytest's own result (0 or 1) is recorded for junit_compare.py, which judges it.
set -eu
# git and git-lfs (tests/test_oss_mirror.py, app.image_inventory need git): the same snapshot in both images, via the
# repository's own deb_pin.sh, so neither side gets a newer git than the other
/src/sandbox_worker/deb_pin.sh sources trixie 20261215T000000Z
apt-get update -qq
apt-get install -y -qq --no-install-recommends git git-lfs > /dev/null
dpkg-query -W -f='${Package}=${Version}\n' git git-lfs
rm -rf /var/lib/apt/lists/*
cp -a /src /tmp/repo
cd /tmp/repo
python3 -m venv /tmp/venv
/tmp/venv/bin/python -m pip debug --verbose > "/ev/pip-debug.$TAG.txt" 2>&1
# The repository provides no hash-locked requirements file (requirements*.txt pin versions only), so this cannot be
# --require-hashes; the report records the exact artifacts and their sha256.
/tmp/venv/bin/python -m pip install -q --report "/ev/pip-report.$TAG.json" -r requirements-dev.txt
/tmp/venv/bin/python /src/experimental/base/wheel_check.py "/ev/pip-report.$TAG.json" > "/ev/wheels.$TAG.md"
cat "/ev/wheels.$TAG.md" | tail -n 5
# venv first on PATH (tests run `python -m ...`, as CI does after setup-python). Unprivileged, like CI's runner
# user: as root, tests that probe production paths (/data/vault) can create them and make later tests refuse to
# run; root also bypasses the permission checks several tests rely on.
mkdir -p /tmp/home && chown -R nobody:nogroup /tmp/repo /tmp/venv /tmp/home
touch "/ev/junit.$TAG.xml" && chown nobody:nogroup "/ev/junit.$TAG.xml"
set +e
setpriv --reuid=nobody --regid=nogroup --clear-groups env HOME=/tmp/home PATH="/tmp/venv/bin:$PATH" \
    /tmp/venv/bin/python -m pytest -q -rs -p no:cacheprovider --junitxml="/ev/junit.$TAG.xml"
rc=$?
set -e
echo "pytest exit status in $TAG: $rc"
[ "$rc" -le 1 ]
