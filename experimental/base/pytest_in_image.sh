#!/bin/sh
# pytest_in_image.sh - runs inside an image (python:3.12-slim or the experimental one) with the repository at /src
# (read-only) and the evidence directory at /ev. TAG names the outputs. The SAME script runs in both images.
#   pip debug --verbose (compatible tags), pip install -r requirements-dev.txt with --report, the wheel and
#   python_requires check (wheel_check.py), then the repository's pytest suite with a JUnit report.
# Exit status: setup errors fail; pytest's own result (0 or 1) is recorded for junit_compare.py, which judges it.
set -eu
cp -a /src /tmp/repo
cd /tmp/repo
python3 -m venv /tmp/venv
/tmp/venv/bin/python -m pip debug --verbose > "/ev/pip-debug.$TAG.txt" 2>&1
# The repository provides no hash-locked requirements file (requirements*.txt pin versions only), so this cannot be
# --require-hashes; the report records the exact artifacts and their sha256.
/tmp/venv/bin/python -m pip install -q --report "/ev/pip-report.$TAG.json" -r requirements-dev.txt
/tmp/venv/bin/python /src/experimental/base/wheel_check.py "/ev/pip-report.$TAG.json" > "/ev/wheels.$TAG.md"
cat "/ev/wheels.$TAG.md" | tail -n 5
set +e
/tmp/venv/bin/python -m pytest -q -rs -p no:cacheprovider --junitxml="/ev/junit.$TAG.xml"
rc=$?
set -e
echo "pytest exit status in $TAG: $rc"
[ "$rc" -le 1 ]
