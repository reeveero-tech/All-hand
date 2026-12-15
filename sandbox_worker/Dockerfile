FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
# Debian security updates not yet in the python:3.12-slim digest above (BASELINE: python-slim 31 blocking = glibc
# CVE-2026-136270/-84243 and OpenSSL 3.5.9 CVEs, all fixed in trixie-security). The base target stays in the scan on its
# own (VULN_POLICY section 3); this only fixes the image built here. The build fails closed if the archive does not
# deliver at least the fixed versions.
RUN apt-get update && apt-get -y --no-install-recommends upgrade \
    && for p in libc6:2.41-12+deb13u6 libc-bin:2.41-12+deb13u6 libssl3t64:3.5.10-1~deb13u1 \
                openssl:3.5.10-1~deb13u1 openssl-provider-legacy:3.5.10-1~deb13u1; do \
         n=${p%%:*}; want=${p#*:}; have=$(dpkg-query -W -f='${Version}' "$n" 2>/dev/null || true); \
         [ -z "$have" ] || dpkg --compare-versions "$have" ge "$want" \
           || { echo "security update missing: $n $have < $want" >&2; exit 1; }; \
       done \
    && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends bash coreutils findutils grep sed gawk jq sqlite3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py jail.py mcp_stdio.py ./
# Runs as root only to switch each workspace to its own uid; compose drops every capability except SETUID/SETGID/
# CHOWN/KILL/DAC_OVERRIDE/FOWNER, sets no-new-privileges and network_mode: none.
ENV SANDBOX_WORK_ROOT=/work
RUN mkdir -p /work /run/agos-sandbox && chmod 711 /work
CMD ["sh", "-c", "rm -f /run/agos-sandbox/sandbox.sock; exec uvicorn server:app --uds /run/agos-sandbox/sandbox.sock --timeout-graceful-shutdown 10"]
