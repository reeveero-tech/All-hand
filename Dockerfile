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
WORKDIR /app
# An Arabic font for PDF reports (app/formats.py); Amiri is SIL OFL
RUN apt-get update && apt-get install -y --no-install-recommends fonts-hosny-amiri && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# The embedding model of the vector memory (app/memory_hybrid.py), downloaded once at build time and read-only at
# run time: no network is needed (HF_HUB_OFFLINE) and the build fails if the model cannot be loaded.
ENV AGOS_EMBED_CACHE=/opt/models
# load the baked model in the background at startup (app/main.py _warm_embedder), never on the event loop
ENV AGOS_EMBED_WARM=1
RUN mkdir -p /opt/models && python -c "from fastembed import TextEmbedding as T; m = T('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2', cache_dir='/opt/models'); v = list(m.embed(['اختبار']))[0]; assert len(v) == 384" && chmod -R a+rX /opt/models
ENV HF_HUB_OFFLINE=1
COPY app ./app
COPY web ./web
RUN useradd --system --uid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin agent
USER agent
# The deployed version, verifiable by content at /api/admin/health (owner only): pass the commit when building,
# e.g. docker compose build --build-arg AGOS_BUILD_COMMIT=$(git rev-parse HEAD) --build-arg AGOS_BUILD_TIME=$(date -u +%FT%TZ)
ARG AGOS_BUILD_COMMIT=unknown
ARG AGOS_BUILD_TIME=unknown
ENV AGOS_BUILD_COMMIT=${AGOS_BUILD_COMMIT} AGOS_BUILD_TIME=${AGOS_BUILD_TIME}
ENV PORT=8000
EXPOSE 8000
# exec: uvicorn must be PID 1 so it receives SIGTERM on deploy and can record interrupted runs.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --timeout-graceful-shutdown 20"]
