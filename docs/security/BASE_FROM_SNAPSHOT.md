# Base image from a pinned snapshot (EXPERIMENTAL)

Status: **EXPERIMENTAL ONLY.** Owner decision: no production or consumer image uses this. `Dockerfile`,
`sandbox_worker/Dockerfile`, `browser_worker/Dockerfile` and `deploy/offsite/Dockerfile` still start `FROM` the
digest-pinned registry bases declared in `security/scan-targets.json`. The workflow `.github/workflows/experimental-base.yml`
is separate from `ci.yml`, is not a required check, and uses no secrets.

Results below are filled in from CI runs only; anything without a run reference is UNVERIFIED.

## Why

The registry bases stay red in the supply-chain gate even though the derived images are clean
(`sandbox_worker/deb_pin.sh` upgrades from the snapshot): python:3.12-slim (digest `5b5fe805…`, Debian trixie) carries
glibc 2.41-12+deb13u5 and OpenSSL 3.5.9-1~deb13u1 (31 blocking High); ubuntu:noble (digest `168a88cc…`) carries libc6
2.39-0ubuntu8.12 (2 blocking High). This experiment measures whether a base built from the same snapshot instant is
reproducible, clean, and functionally equivalent.

## Sources and timestamps

| what | source | pin |
|---|---|---|
| Debian trixie, trixie-updates | http://snapshot.debian.org/archive/debian/20261215T000000Z | InRelease signed, `debian-archive-keyring` of the runner |
| Debian trixie-security | http://snapshot.debian.org/archive/debian-security/20261215T000000Z | same |
| Ubuntu noble, -updates, -security | https://snapshot.ubuntu.com/ubuntu/20261215T000000Z | `ubuntu-keyring` of the runner |
| CPython 3.12.16 | https://www.python.org/ftp/python/3.12.16/Python-3.12.16.tar.xz | sha256 `b5796915dc45ff745cfb4e990a7e7c93d6f546328a102ce31448d69ebc37575c` |
| cosign 3.1.6 | GitHub release `cosign-linux-amd64` | sha256 `318a99ade4156a0c4113aa983b46c0a0830fa7896a096c63121ee47b610a94c6` |
| Syft 1.57.2 / Grype 0.122.1 | GitHub releases | same SHA-256 as `ci.yml` supply-chain |

`SOURCE_DATE_EPOCH` = 1797292800 (the snapshot instant, 2026-12-15T00:00:00Z) for mmdebstrap, the CPython build and
every tarball. 3.12.16 is the `PYTHON_VERSION` (and `PYTHON_SHA256`) in the image config of the pinned
python:3.12-slim digest (amd64 manifest `4a68d316…`, read from the registry).

All configuration is in `experimental/base/`: `versions.env`, `rootfs.sh` (mmdebstrap profiles), the three
`*.lock` files (every installed package at an exact version; the build fails on any difference, extra or missing
package), `build_cpython.sh`, `assemble.sh`, `probe.py`/`compare.py` (capabilities), `wheel_check.py`,
`pytest_in_image.sh`/`junit_compare.py` (test suite in both interpreters), `findings.py` (Grype summary).

## Signature check

python.org publishes both a GPG `.asc` and a Sigstore bundle (`.sigstore`, bundle v0.3) for 3.12.16. The workflow uses
Sigstore: `cosign verify-blob --bundle … --certificate-identity thomas@python.org --certificate-oidc-issuer
https://accounts.google.com` (the 3.12 release manager's identity per python.org's Sigstore page) with the
checksum-verified cosign binary, after the SHA-256 check. A local run of exactly this command printed
`Verified OK`; the CI record is `cpython-signature.txt` in the artifact. GPG (key `7169605F…6305`, what the official
image uses) is not checked here.

## Build

1. `rootfs.sh trixie-runtime`: `mmdebstrap --variant=minbase` + `ca-certificates netbase tzdata` + the shared
   libraries python:3.12-slim keeps for CPython (libbz2, libdb5.3, libffi8, libgdbm6, liblzma5, libncursesw6,
   libreadline8, libsqlite3-0, libssl3, libtinfo6, libuuid1, zlib1g). `/etc/apt/sources.list` is removed and one
   deb822 `debian.sources` points at the same snapshot (the layout `deb_pin.sh` expects).
2. `rootfs.sh trixie-build`: the same plus the official image's build dependencies (minus gnupg, wget, tk-dev).
3. `build_cpython.sh` in `docker run --network none` of the imported build rootfs: the official configure flags and
   dpkg-buildflags, **without `--enable-optimizations` (PGO) and `--with-lto`**, same post-install cleanup. The ldd
   walk the official Dockerfile uses gives `runtime-deps.txt`; `assemble.sh` fails if any of those packages is
   missing from the runtime lock.
4. `assemble.sh`: runtime rootfs + `/usr/local`, `ldconfig`, deterministic tar; `docker import` with
   `PATH`, `LANG=C.UTF-8`, `CMD ["python3"]` (same as python:3.12-slim).

Each of rootfs (both profiles), CPython and the final filesystem is built twice and compared by sha256; the final
image is compared by layer diffID (the image ID also hashes the import time, so it differs by design).

## Results

See the "CI results" section (added from the PR's runs).

## Open gaps (before an owner could approve it)

- No PGO/LTO: performance relative to python:3.12-slim is UNVERIFIED (not measured).
- tkinter: `tk-dev` not installed; python:3.12-slim ships `_tkinter` but not libtk, so it is not importable there either
  (checked by the probe).
- The runner's mmdebstrap (Ubuntu 24.04 package) is a build input that is not pinned; reproducibility is shown on one
  runner image at a time, not across mmdebstrap versions. The prototype (mmdebstrap 1.5.7) and CI hashes may differ.
- Trust is the snapshot archive signature + host keyrings + python.org Sigstore + checksummed tools; there is no
  signature/provenance on the produced image, and no independent rebuild on a second machine.
- `requirements*.txt` pin versions without hashes, so the pytest comparison cannot use `--require-hashes`.
- No arm64 build; ubuntu (noble) is only a rootfs, no image built on it (agos-browser would need Playwright/Chromium).
- Lifecycle: moving the snapshot needs re-locking (`LOCK_WRITE=1`) and a review of every lock diff; no automation.
- Grype's view of a self-built CPython depends on Syft's binary cataloger; the workflow records what Syft found.
- Owner approval would also need: a decision on PGO, a scan-target entry for a built base, the VULN_POLICY wording
  for self-built bases, and a rollback plan.
