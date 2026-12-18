# Build-context = projectroot (de API leest de skill-references/scripts via PROJECT_ROOT).
# Bouwen vanaf de root:  docker build -f api/Dockerfile -t wetsanalyse-api .
# CI (api-docker-publish.yml) pusht de image naar GHCR en swapt hem op de acceptatie-container-app.

# ── Builder ───────────────────────────────────────────────────────────────────
# uv leeft alléén in deze stage: het bouwt de .venv en blijft daarna buiten de
# runtime-image (anders scant Trivy de uv-binary en z'n gebundelde crates mee).
FROM python:3.14-slim@sha256:cea0e6040540fb2b965b6e7fb5ffa00871e632eef63719f0ea54bca189ce14a6 AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11@sha256:ff07b86af50d4d9391d9daf4ff89ce427bc544f9aae87057e69a1cc0aa369946 /uv /bin/uv

# Forceer de systeem-Python van de base-image: dan symlinkt de .venv naar
# /usr/local/bin/python3.14 – een pad dat óók in de identieke runtime-stage bestaat.
# Zonder dit zou uv een eigen "managed" Python kunnen downloaden en breekt de COPY.
ENV UV_PYTHON_PREFERENCE=only-system

WORKDIR /app/api

# Eerst alleen de dependency-manifesten → betere layer-cache. --extra llm: LiteLLM voor de
# verbindingstest van een modelprofiel. --extra otel: OpenTelemetry, zodat een gezette
# OTEL_EXPORTER_OTLP_ENDPOINT werkt (gated op runtime; zonder endpoint gebeurt er niets).
# De lock zorgt voor reproduceerbare builds. Supply chain (SonarQube S8541/S8544): `--frozen` installeert precies de
# versies uit uv.lock, en `--no-build` bouwt niets vanaf de bron behalve onze eigen pakketten (`[tool.uv]
# no-binary-package`).
COPY api/pyproject.toml api/uv.lock /app/api/
COPY packages/bronmodel /app/packages/bronmodel
RUN uv sync --extra llm --extra otel --frozen --no-build

# ── Runtime ───────────────────────────────────────────────────────────────────
# Schone base, identiek aan de builder → de venv-symlinks naar /usr/local/bin/python
# blijven geldig. Geen uv en geen pip: de runtime installeert niets.
FROM python:3.14-slim@sha256:cea0e6040540fb2b965b6e7fb5ffa00871e632eef63719f0ea54bca189ce14a6 AS runtime

# OS-pakketten patchen (BIO2 / ISO 27002:2022 §8.8), spiegelt de MCP-/frontend-image.
# De base-image loopt soms achter op Debian-security-updates (o.a. liblzma5, CVE-2026-34743).
# De dag van de build (`OS_PATCHDAG`, uit de publish-workflow): zonder dit argument komt de upgrade-laag uit de
# GHA-buildcache zolang de base-image niet wijzigt, en mist hij een Debian-patch van na de eerste build (graph-qa,
# 2 dec 2026: libzstd1 CVE-2026-124851, de patch stond al in Debian, de Trivy-gate blokkeerde).
ARG OS_PATCHDAG=onbekend
RUN echo "OS-patches van $OS_PATCHDAG" \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# De runtime installeert niets: pip eruit, zoals de frontend npm weghaalt. Een achterlopende pip uit de base (en de
# CycloneDX-SBOM van zijn vendored deps, `pip/_vendor/bom.cdx.json`) leverde anders Trivy-alerts op zonder ooit te draaien.
RUN rm -rf /usr/local/lib/python3*/site-packages/pip /usr/local/lib/python3*/site-packages/pip-*.dist-info \
    /usr/local/bin/pip /usr/local/bin/pip3*

WORKDIR /app/api

# De gebouwde virtualenv uit de builder (bevat alle runtime-dependencies).
COPY --from=builder /app/api/.venv /app/api/.venv

# Applicatiecode. De canonieke JAS-klassenlijst zit in `app/jas_klassen.py` en niet meer in de
# wetsanalyse-skill, dus het image hoeft die skill niet langer mee te dragen.
COPY api /app/api

# Build-herkomst, door CI meegegeven → leesbaar voor de service op /health (deploy-pariteit).
ARG GIT_SHA=""
ARG BUILD_TIME=""
ENV PATH="/app/api/.venv/bin:$PATH" \
    GIT_SHA=$GIT_SHA \
    BUILD_TIME=$BUILD_TIME

EXPOSE 3000

# Non-root + read-only-fs-proof: de service schrijft niet naar de filesystem (opslag = PostgreSQL).
# We maken /app groep-root-eigendom met groep=gebruiker-rechten, zodat de container ook onder een
# willekeurige UID (lid van groep 0) de code kan lezen/uitvoeren. HOME=/tmp zodat eventuele
# home-caches naar een schrijfbare (tmpfs) plek gaan i.p.v. een niet-schrijfbare root-fs. USER 10001.
RUN useradd --no-create-home --uid 10001 --gid 0 appuser \
    && chgrp -R 0 /app && chmod -R g=u /app
ENV HOME=/tmp
USER 10001

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:3000/health').status==200 else 1)"

# Het aantal workers komt uit WEB_CONCURRENCY (uvicorn leest die als `--workers`); de default is één.
# De request-afhandeling is stateless (de opslag is de gedeelde PostgreSQL), dus meer workers en
# meerdere replica's zijn veilig. Uitzondering: de tellers van de rate limit staan per worker in het
# geheugen; de remmen op login, 2FA en registratie delen hun grens daarom door WEB_CONCURRENCY
# (app/ratelimit.py). Op Azure zet de bicep hem mee met de CPU (`apiCpu`).
ENV WEB_CONCURRENCY=1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
