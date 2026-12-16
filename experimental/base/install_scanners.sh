#!/bin/bash
# Syft and Grype at the versions and SHA-256 pinned in the workflow env (the same values as ci.yml supply-chain).
set -euo pipefail
for t in syft grype; do
  up=$(echo "$t" | tr a-z A-Z); v="${up}_VERSION"; s="${up}_SHA256"
  mkdir -p "$RUNNER_TEMP/$t" && cd "$RUNNER_TEMP/$t"
  curl -fsSL -o "$t.tar.gz" "https://github.com/anchore/$t/releases/download/v${!v}/${t}_${!v}_linux_amd64.tar.gz"
  echo "${!s}  $t.tar.gz" | sha256sum -c -
  tar -xzf "$t.tar.gz" "$t"
  ./"$t" version | grep -E "^Version:\s+${!v}$"
  echo "$RUNNER_TEMP/$t" >> "$GITHUB_PATH"
done
