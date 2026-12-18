"""FastAPI-app: routers, OpenAPI (Swagger op /docs → importeerbaar in Postman) en health/ready.
De app bedient het annotatie-domein van de werkplek, de gesprekken en het LLM-/gebruikersbeheer."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from . import __version__, db, observability
from .config import get_settings
from .routers import (
    admin,
    auth,
    berichten,
    feedback,
    gesprekken,
    verbruik,
)

# Configureer logging + OpenTelemetry vóór iets anders logt (idempotent; OTel is no-op zonder endpoint).
observability.setup(get_settings())

logger = logging.getLogger(__name__)


async def _init_db_met_retry() -> None:
    """Verbind met de DB en maak de tabellen aan, met **bounded retry**. Postgres is een
    aparte Azure-dienst die Container Apps niet afwacht, dus bij een cold start kan de DB nog niet klaar zijn
    wanneer de API opstart – dan retrye we i.p.v. crash-loopen. Knoppen: `WETSANALYSE_DB_CONNECT_RETRIES`
    (default 30) en `WETSANALYSE_DB_CONNECT_BACKOFF` (seconden, default 2) → ~60s venster."""
    import sqlalchemy.exc

    pogingen = int(os.environ.get("WETSANALYSE_DB_CONNECT_RETRIES", "30"))
    backoff = float(os.environ.get("WETSANALYSE_DB_CONNECT_BACKOFF", "2"))
    transient = (OSError, sqlalchemy.exc.OperationalError, sqlalchemy.exc.InterfaceError)
    for poging in range(1, pogingen + 1):
        try:
            await db.bouw_schema()
            if poging > 1:
                logger.info("DB-verbinding gelukt na %d pogingen", poging)
            return
        except transient as exc:  # noqa: PERF203
            if poging >= pogingen:
                logger.error("DB niet bereikbaar na %d pogingen – opgeven", pogingen)
                raise
            logger.warning(
                "DB nog niet bereikbaar (poging %d/%d: %s) – %.1fs backoff",
                poging, pogingen, type(exc).__name__, backoff,
            )
            await asyncio.sleep(backoff)


def _waarschuw_zonder_master_key() -> None:
    """Zonder master key kan niemand 2FA koppelen, dus dan houdt geen beheerder toegang tot het beheer.

    Dat is bedoeld (fail-closed), maar wie het tegenkomt moet de oorzaak in de log kunnen vinden.
    """
    from .secrets_crypto import SecretsCryptoError, crypto_beschikbaar

    try:
        aanwezig = crypto_beschikbaar()
    except SecretsCryptoError:
        aanwezig = False
    if not aanwezig:
        logger.warning(
            "Geen geldige LLM_CONFIG_SECRET: 2FA kan niet gekoppeld worden, dus beheerders komen niet in het beheer",
            extra={"categorie": "security", "actie": "geen_master_key"},
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    _waarschuw_zonder_master_key()
    # Globale LLM-concurrency-rem instellen (kostenbeheersing tegen zelf-veroorzaakte rate-limits;
    # de admin-verbindingstest is nu de enige LLM-call, maar de rem blijft goedkoop en veilig).
    from .llm import throttle
    throttle.configure(settings.llm_max_concurrency)
    # Async SQLAlchemy-engine + tabellen. create_all is idempotent (alleen ontbrekende tabellen); een
    # kolom op een bestaande tabel vraagt dus een eigen stap.
    db.init_engine(settings.database_url)
    # create_all (idempotent) met bounded retry – vangt een nog-niet-klare DB bij cold start op
    # (Postgres is een aparte dienst die Container Apps niet afwacht).
    await _init_db_met_retry()
    try:
        from . import profiles

        await profiles.ensure_seeded(settings)
    except Exception:  # noqa: BLE001 – seeding mag de start nooit blokkeren
        logger.exception("Seeden van het default-modelprofiel is mislukt")
    try:
        from . import verbruik

        # Zet bij de allereerste start het budgetbeleid uit de env. Daarna is de tabel de waarheid;
        # het anker dat hier wordt gezet bepaalt vanaf welk moment de vensters lopen.
        await verbruik.ensure_seeded(settings)
    except Exception:  # noqa: BLE001 – seeding mag de start nooit blokkeren
        logger.exception("Seeden van het budgetbeleid is mislukt")
    # De projectie van de annotatielagen naar de kennisgraaf. Zonder GRAPHDB_URL staat hij uit en is
    # elke hook een no-op; Postgres blijft hoe dan ook de waarheid.
    projectie_taak = None
    if settings.graphdb_url:
        from . import begrip_projectie
        from .graaf_projectie_v2 import activeer, lus

        # Direct na elke commit projecteren, met de lus als vangnet – de lagen én de begrippen.
        activeer(True)
        begrip_projectie.activeer(True)
        projectie_taak = asyncio.create_task(lus(settings.jas_projectie_interval_s))
    # De wettekst van de hele graaf warm houden (`graaf.lus`): koud kost `/graaf` tientallen seconden, en de werkplek
    # wacht hoogstens 30 s. Een nieuwe replica (`minReplicas`/schalen), een herstart en een import maken hem koud.
    verwarm_taak = None
    if settings.graphdb_url and settings.graaf_verwarm_interval_s > 0:
        from . import graaf

        verwarm_taak = asyncio.create_task(graaf.lus(settings.graaf_verwarm_interval_s))
    # De bewaartaak van de eigen documenten (ADR-019 D8): alleen met de proefvlag.
    documenten_taak = None
    if settings.documenten:
        from . import documenten_store

        documenten_taak = asyncio.create_task(documenten_store.lus(settings.documenten_opruim_interval_s))
    try:
        yield
    finally:
        if verwarm_taak is not None:
            verwarm_taak.cancel()
            await asyncio.gather(verwarm_taak, return_exceptions=True)
        if documenten_taak is not None:
            documenten_taak.cancel()
            await asyncio.gather(documenten_taak, return_exceptions=True)
        # Ook bij een fout tijdens het draaien: de projectie stoppen en de engine sluiten.
        if projectie_taak is not None:
            from . import begrip_projectie
            from .graaf_projectie_v2 import stop

            await stop()
            await begrip_projectie.stop()
            projectie_taak.cancel()
            # De eigen annulering wordt een resultaat; een annulering van buiten gaat gewoon door.
            await asyncio.gather(projectie_taak, return_exceptions=True)
        await db.dispose_engine()


app = FastAPI(
    title="Wetsanalyse API",
    version=__version__,
    description="Backend voor de Wetsanalyse-werkplek: het JAS-annotatiedomein, de gesprekken en het "
    "LLM-/gebruikersbeheer. Auth via per-client bearer-token.",
    lifespan=lifespan,
)

settings = get_settings()
# Request-id-correlatie + access-logging (pure ASGI, veilig voor de SSE-streams).
app.add_middleware(observability.RequestContextMiddleware)
# Grote JSON-antwoorden comprimeren: de complete graaf (`/v1/annotatie/graaf`) is ~35 MB JSON. Starlette
# slaat `text/event-stream` zelf over, dus een stream wordt nooit gebufferd. Niveau 5 in plaats van de standaard 9:
# bij de hele graaf 0,2 s in plaats van 1,2 s, voor een antwoord dat 15 % groter is (1,26 tegen 1,09 MB).
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
# CORS als laatste, dus als buitenste laag: elk antwoord – ook een fout uit een andere middleware – krijgt de
# CORS-headers, en een preflight komt nergens anders langs (SonarQube S8414).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Inkomende requests → spans (no-op zonder de otel-extra/endpoint).
observability.instrument_fastapi(app)

app.include_router(admin.router, prefix="/v1")
app.include_router(auth.router, prefix="/v1")
from . import (annotatie_v2, begrip_onderhoud, begrip_relaties, begrip_voorstellen, begrippen, begrippen_overzicht,
               begrippen_runs, bronnen_runs, delegaties, regels, werkgebieden, artefact_versies)
app.include_router(artefact_versies.router, prefix="/v1")
app.include_router(annotatie_v2.router, prefix="/v1")
app.include_router(werkgebieden.router, prefix="/v1")
app.include_router(begrippen.router, prefix="/v1")
app.include_router(begrippen_overzicht.router, prefix="/v1")
app.include_router(begrippen_runs.router, prefix="/v1")
app.include_router(begrip_voorstellen.router, prefix="/v1")
app.include_router(begrip_onderhoud.router, prefix="/v1")
app.include_router(begrip_relaties.router, prefix="/v1")
from . import regel_voorstellen  # noqa: E402 – ADR-021 §7: vóór `regels`, anders is "voorstellen" een regel-id
app.include_router(regel_voorstellen.router, prefix="/v1")
from . import regel_kaart  # noqa: E402 – ADR-021 bijlage B: Lex werkt een regel uit
app.include_router(regel_kaart.router, prefix="/v1")
app.include_router(regels.router, prefix="/v1")
app.include_router(regels.overzicht_router, prefix="/v1")
from . import open_punten  # noqa: E402 – L-X-1: de open punten van een werkgebied
app.include_router(open_punten.router, prefix="/v1")
from . import validatiegevallen  # noqa: E402 – G16: de beoordeelde voorbeelden als validatiegevallen
app.include_router(validatiegevallen.router, prefix="/v1")
from . import werkgebied_herleiding  # noqa: E402 – G4: elk resultaat tot zijn bron herleid
app.include_router(werkgebied_herleiding.router, prefix="/v1")
from . import werkgebied_toets  # noqa: E402 – G5: de werkgebiedtoets langs de kwaliteitsrubriek
app.include_router(werkgebied_toets.router, prefix="/v1")
from . import scenarios  # noqa: E402 – G10b: de juridische scenario's van een werkgebied
app.include_router(scenarios.router, prefix="/v1")
from . import werkvoortgang  # noqa: E402 – ADR-018 bijlage A §5.4: de stand van het werk per werkgebied
app.include_router(werkvoortgang.router, prefix="/v1")
app.include_router(bronnen_runs.router, prefix="/v1")
app.include_router(delegaties.router, prefix="/v1")
app.include_router(berichten.router, prefix="/v1")
app.include_router(feedback.router, prefix="/v1")
app.include_router(gesprekken.router, prefix="/v1")
app.include_router(verbruik.router, prefix="/v1")
from .routers import connectors as connectors_router  # noqa: E402 – ADR-013: het register voor graph-qa
app.include_router(connectors_router.router, prefix="/v1")
from .routers import plugins as plugins_router  # noqa: E402 – plan contenttoets, C4: het pluginregister
app.include_router(plugins_router.router, prefix="/v1")
from .routers import modelkeuzes as modelkeuzes_router  # noqa: E402 – de modelkeuzes van Lex, om te lezen
app.include_router(modelkeuzes_router.router, prefix="/v1")
from . import werkplaats  # noqa: E402 – ADR-016 deel B: het register van de werkplaats, achter de vlag WERKPLAATS
app.include_router(werkplaats.router, prefix="/v1")
from . import documenten  # noqa: E402 – ADR-019: eigen documenten, achter de vlag DOCUMENTEN
app.include_router(documenten.router, prefix="/v1")
app.include_router(documenten.admin_router, prefix="/v1")
app.include_router(documenten.opschoning_router, prefix="/v1")
from . import kennisbank  # noqa: E402 – ADR-019 plan fase 5, 5f: de kennisbank, scope `platform`
app.include_router(kennisbank.router, prefix="/v1")
app.include_router(kennisbank.admin_router, prefix="/v1")
from . import kennisvoorstellen  # noqa: E402 – plan contenttoets-bronnen: van de toets naar de kennisbank
app.include_router(kennisvoorstellen.router, prefix="/v1")
app.include_router(kennisvoorstellen.admin_router, prefix="/v1")


@app.get("/health", tags=["meta"])
async def health(keten: bool = False):
    """Liveness – geen auth, mag niet falen op trage MCP/LLM. Met `?keten=1` (alleen de rooktest na een uitrol, via de
    frontend) ook of de database antwoordt: één `SELECT 1`, en niet `ok` is een 503 (plan Lex Bench §20.5 stap 5)."""
    s = get_settings()
    basis = {"status": "ok", "version": __version__, "git_sha": s.git_sha, "build_time": s.build_time}
    if not keten:
        return basis
    from fastapi.responses import JSONResponse
    from sqlalchemy import text

    try:
        async with db.get_engine().connect() as conn:
            await asyncio.wait_for(conn.execute(text("SELECT 1")), timeout=5)
        stand = "ok"
    except Exception:  # noqa: BLE001 - de rooktest wil alleen weten of het werkt; geen details aan een open endpoint
        stand = "onbereikbaar"
    return JSONResponse({**basis, "status": "ok" if stand == "ok" else "onvolledig", "database": stand},
                        status_code=200 if stand == "ok" else 503)


@app.get("/ready", tags=["meta"])
async def ready():
    """Readiness – configuratie aanwezig? (geen netwerk-call om health niet te koppelen)."""
    s = get_settings()
    # Alleen booleans – geen interne URL's/hostnamen lekken aan een ongeauthenticeerd endpoint.
    return {
        "auth_geconfigureerd": bool(s.client_tokens) or not s.auth_required,
        "llm_model_gezet": bool(s.llm_model),
        "database_geconfigureerd": bool(s.database_url),
    }
