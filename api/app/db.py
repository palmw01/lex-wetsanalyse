"""Async SQLAlchemy-Core laag: engine-beheer + tabeldefinities.

De datalaag is bewust **Core** (geen ORM): alle SQL is geïsoleerd in de service-modules
(profiles, users, gesprek_store, annotatie_v2_store, …), de domeinmodellen blijven plain Pydantic. De
types zijn portable – `JSON` wordt `JSONB` op PostgreSQL en gewone `JSON` op SQLite, zodat de
unit-tests op een in-memory SQLite draaien en productie op PostgreSQL.

De engine wordt lui geïnitialiseerd (lifespan in productie, fixture in tests) zodat de modules
zonder verbinding importeerbaar blijven.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import overload
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    Index,
    PrimaryKeyConstraint,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    and_,
    delete,
    select,
    text,
    update,
)
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

logger = logging.getLogger(__name__)

# JSONB op Postgres (indexeerbaar, efficiënt), gewone JSON op SQLite (tests).
_JSON = JSON().with_variant(JSONB(), "postgresql")
# Tijdzone-bewust opslaan; op Postgres = timestamptz. SQLite kent geen tz → normaliseer bij lezen
# (zie aware()), zodat .isoformat() altijd een offset (UTC) draagt.
_DT = DateTime(timezone=True)

metadata = MetaData()

# NB: de analyse-pijplijn en de wet-catalogus zijn verwijderd. De bijbehorende tabellen (`projects`,
# `rondes`, `llm_calls`, `app_settings`, `wet_catalogus`) worden niet meer gedefinieerd of aangemaakt;
# op een bestaande productie-DB blijven ze verweesd staan
# – het daadwerkelijk droppen is een aparte, bewuste migratie, niet iets dat hier stil bij de start gebeurt.

llm_profiles = Table(
    "llm_profiles",
    metadata,
    Column("name", String(128), primary_key=True),
    Column("provider", String(64), nullable=False, default="azure_ai"),
    Column("model", String(128), nullable=False, default=""),
    Column("api_base", String(512), nullable=False, default=""),
    Column("api_version", String(64), nullable=True),
    Column("output_strategy", String(64), nullable=False, default="prompt_and_parse"),
    Column("temperature", Float, nullable=False, default=0.0),
    Column("enc_api_key", Text, nullable=True),
    Column("is_default", Boolean, nullable=False, default=False),
    Column("updated_by", String(128), nullable=False, default=""),
    Column("created", _DT, nullable=False),
    Column("updated", _DT, nullable=False),
)

# Login-accounts voor de webapp. De API is de identiteitsbron; de frontend (Auth.js) houdt alleen
# de browsersessie. Inloggen gaat met de `userid` (de natuurlijke sleutel, lowercase genormaliseerd);
# `email` is een verplicht, uniek registratiegegeven (geen inlog-identiteit). Het TOTP-secret staat
# versleuteld (Fernet, zie secrets_crypto) en is optioneel (2FA staat standaard uit).
users = Table(
    "users",
    metadata,
    Column("userid", String(64), primary_key=True),
    Column("email", String(320), nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
    Column("role", String(16), nullable=False, default="analist"),
    Column("totp_secret_enc", Text, nullable=True),
    Column("totp_enabled", Boolean, nullable=False, default=False),
    Column("active", Boolean, nullable=False, default=True),
    # Sessie-epoch: JWT-sessies met een `loginAt` vóór deze tijd zijn ongeldig (revocatie bij
    # wachtwoordwijziging/-reset). NULL = nooit gewijzigd → geen revocatie.
    Column("sessions_valid_from", _DT, nullable=True),
    # Tijdstip waarop een beheerder de feedbacklijst voor het laatst bekeek; NULL = nooit.
    # Declaratief hier (nieuwe DB's via create_all) én idempotent via ALTER in reconcile_schema
    # (bestaande DB's). Zonder deze Column-declaratie crasht elke query die de kolom aanraakt met
    # AttributeError, ook al bestaat ze in de echte database – SQLAlchemy Core kent haar pas via
    # het Table-object.
    Column("feedback_gezien_op", _DT, nullable=True),
    # De laatst gebruikte TOTP-tijdstap (unix-tijd // 30). Een code geldt maar één keer: een stap
    # die niet groter is dan deze wordt geweigerd, ook binnen de ±30 s die `valid_window` toelaat.
    # NULL = nog nooit een code gebruikt. Additief, dus `reconcile_schema` zet hem bij.
    Column("totp_laatste_stap", BigInteger, nullable=True),
    # Een nieuwe authenticator die klaarstaat terwijl 2FA aan blijft ("Opnieuw koppelen"): pas na een geldige
    # code uit die nieuwe app vervangt hij `totp_secret_enc`. NULL = er staat niets klaar. Additief.
    Column("totp_nieuw_enc", Text, nullable=True),
    # De rondleiding hoort bij de gebruiker, niet bij de browser: wat op de ene computer gezien of uitgezet
    # is, komt op de andere niet terug. De hoogste versie die zich heeft aangeboden (0 = nog nooit), en of de
    # knop op het startscherm staat. Additief, dus `reconcile_schema` zet ze bij.
    Column("rondleiding_aangeboden", Integer, nullable=False, default=0, server_default="0"),
    Column("rondleiding_knop", Boolean, nullable=False, default=True, server_default=text("true")),
    Column("created", _DT, nullable=False),
    Column("updated", _DT, nullable=False),
)

# De herstelcodes van een account met 2FA: de uitweg als de authenticator weg is. Eén rij per nog
# ongebruikte code; verbruiken is de rij verwijderen, zodat een code nooit twee keer geldt. Alleen een
# sha256 staat hier (de codes hebben 80 bits entropie, zie `users.maak_herstelcodes`) en bewust geen
# Fernet: zo overleeft een code ook een geroteerde `LLM_CONFIG_SECRET`.
herstelcodes = Table(
    "herstelcodes",
    metadata,
    Column("userid", String(64), primary_key=True),
    Column("code_hash", String(64), primary_key=True),
    Column("created", _DT, nullable=False),
)

# Een userid die ooit een account was. Audit en verbruik dragen hem als naam van een persoon; een nieuw account met
# dezelfde userid zou die geschiedenis, en vroeger ook de gesprekken, erven. Daarom wordt hij nooit opnieuw uitgegeven.
verwijderde_userids = Table(
    "verwijderde_userids",
    metadata,
    Column("userid", String(64), primary_key=True),
    Column("verwijderd", _DT, nullable=False),
)

# --- Zelfregistratie ------------------------------------------------------------
# Aanvragen voor een account. Een bezoeker vult naam, e-mail en een zelfgekozen wachtwoord in; het
# systeem leidt een userid af. Pas als een beheerder goedkeurt ontstaat er een rij in `users` – tot
# die tijd is dit geen account en kan er niet mee worden ingelogd. Het wachtwoord-hash staat hier al
# (bcrypt), zodat de goedgekeurde gebruiker meteen met zijn eigen wachtwoord kan inloggen en er geen
# tijdelijk wachtwoord hoeft te worden rondgestuurd.
#
# `email` is uniek: één openstaande aanvraag per adres. Afwijzen VERWIJDERT de rij (adres en
# volgnummer meteen weer vrij); een goedgekeurde aanvraag blijft staan als spoor en is met de hand
# op te ruimen.
registratie_aanvragen = Table(
    "registratie_aanvragen",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("voornaam", String(120), nullable=False, default=""),
    Column("achternaam", String(120), nullable=False, default=""),
    Column("email", String(320), nullable=False, unique=True),
    # Het afgeleide voorstel; de beheerder mag er bij het goedkeuren van afwijken.
    Column("userid_voorstel", String(64), nullable=False, default=""),
    Column("password_hash", Text, nullable=False, default=""),
    # aangevraagd | goedgekeurd (een afgewezen aanvraag wordt verwijderd, niet afgestempeld)
    Column("status", String(16), nullable=False, default="aangevraagd"),
    # Ongebruikt sinds afwijzen de rij verwijdert; blijft staan omdat `reconcile_schema` bewust
    # nooit kolommen dropt (dat is een aparte, bewuste migratie).
    Column("reden", Text, nullable=True),
    # De uiteindelijk toegekende userid; pas gevuld bij goedkeuring.
    Column("userid", String(64), nullable=True),
    Column("besloten_door", String(64), nullable=True),
    Column("besloten_op", _DT, nullable=True),
    Column("created", _DT, nullable=False),
    Column("updated", _DT, nullable=False),
    Index("ix_registratie_status_created", "status", "created"),
)

# --- Berichtensysteem -----------------------------------------------------------
# Release notes en aankondigingen: beheerders schrijven berichten (concept → gepubliceerd),
# analisten lezen ze. Leesbewijzen zijn (bericht, user)-paren.
berichten = Table(
    "berichten",
    metadata,
    Column("id",              Integer, primary_key=True, autoincrement=True),
    Column("titel",           Text, nullable=False, default=""),
    Column("inhoud",          Text, nullable=False, default=""),
    Column("type",            String(16), nullable=False, default="info"),
    Column("versie",          String(32), nullable=True),
    Column("gepubliceerd",    Boolean, nullable=False, default=False),
    Column("gepubliceerd_op", _DT, nullable=True),
    Column("aangemaakt_door", String(128), nullable=False, default=""),
    Column("created",         _DT, nullable=False),
    Column("updated",         _DT, nullable=False),
    Index("ix_berichten_gepubliceerd_created", "gepubliceerd", "created"),
)

bericht_leesbewijzen = Table(
    "bericht_leesbewijzen",
    metadata,
    Column("bericht_id", Integer, nullable=False),
    Column("userid",     String(64), nullable=False),
    Column("gelezen_op", _DT, nullable=False),
    PrimaryKeyConstraint("bericht_id", "userid"),
)

# Gebruikersfeedback vanuit de webapp. Elke rij is onwijzigbaar; beheerders lezen via
# /v1/admin/feedback.
user_feedback = Table(
    "user_feedback",
    metadata,
    Column("id",        Integer, primary_key=True, autoincrement=True),
    Column("client_id", String(128), nullable=False),
    Column("userid",    String(128), nullable=False),
    Column("categorie", String(32),  nullable=False),
    Column("tekst",     Text,        nullable=False),
    # Pad waar de feedback vandaan kwam, zodat een melding te plaatsen is.
    Column("pagina",    Text,        nullable=True),
    Column("created",   _DT,         nullable=False),
    Index("ix_user_feedback_created", "created"),
)

# Genereerbare API-tokens voor programmatische admin-toegang (bv. de admin-MCP), náást de
# statische env-admin-tokens. Alleen de sha256-HASH van het token wordt bewaard (hoog-entropie →
# geen bcrypt nodig); de plaintext wordt één keer bij aanmaken getoond en nergens opgeslagen. Het
# `token_prefix` dient enkel voor herkenning in de UI. Intrekken = `active=False` (geen delete-eis).
api_tokens = Table(
    "api_tokens",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("label", String(128), nullable=False, default=""),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("token_prefix", String(24), nullable=False, default=""),
    Column("scope", String(16), nullable=False, default="admin"),
    Column("active", Boolean, nullable=False, default=True),
    Column("created_by", String(128), nullable=False, default=""),
    Column("created", _DT, nullable=False),
    Column("last_used", _DT, nullable=True),
    # Alleen bij scope `gebruiker`: het account waarvoor het token inlogt, en tot wanneer.
    Column("userid", String(64), nullable=True),
    Column("verloopt", _DT, nullable=True),
)

# --- Annotatie-domein: één laag per bronnode -----------------------------------
annotatie_v2_state = Table("annotatie_v2_state", metadata,
    Column("id", Integer, primary_key=True), Column("revisie", Integer, nullable=False, default=0))
annotatie_v2_snapshots = Table("annotatie_v2_snapshots", metadata,
    Column("id", String(128), primary_key=True), Column("inhoud", _JSON, nullable=False))
annotatie_v2_lagen = Table("annotatie_v2_lagen", metadata,
    Column("id", String(64), primary_key=True), Column("bron_iri", Text, nullable=False, unique=True),
    Column("revisie", Integer, nullable=False), Column("status", String(24), nullable=False),
    Column("snapshot_id", String(128), nullable=False), Column("geprojecteerd_revisie", Integer, nullable=False, default=0),
    Column("updated", _DT, nullable=False))
annotatie_v2_elementen = Table("annotatie_v2_elementen", metadata,
    Column("id", String(64), primary_key=True), Column("laag_id", String(64), nullable=False, index=True),
    Column("inhoud", _JSON, nullable=False))
# Relaties tussen markeringen en impliciete partijen (ADR-011). Net als de elementen een JSON-inhoud per rij, met de
# laag van de drager: een mutatie raakt die laag, dus revisie, 412, audit en projectie lopen gelijk op.
annotatie_v2_relaties = Table("annotatie_v2_relaties", metadata,
    Column("id", String(64), primary_key=True), Column("laag_id", String(64), nullable=False, index=True),
    Column("inhoud", _JSON, nullable=False))
annotatie_v2_impliciet = Table("annotatie_v2_impliciet", metadata,
    Column("id", String(64), primary_key=True), Column("laag_id", String(64), nullable=False, index=True),
    Column("inhoud", _JSON, nullable=False))
annotatie_v2_batches = Table("annotatie_v2_batches", metadata,
    Column("id", String(128), primary_key=True), Column("payload_hash", String(64), nullable=False),
    Column("antwoord", _JSON, nullable=False))
annotatie_v2_dekking = Table("annotatie_v2_dekking", metadata,
    Column("id", String(64), primary_key=True), Column("bron_iri", Text, nullable=False, index=True),
    Column("snapshot_id", String(128), nullable=False, index=True), Column("inhoud", _JSON, nullable=False))
# De prullenbak van de annotaties: een verwijderde bepaling (`annotatie_v2_store.verwijder_weergave`) bewaart hier haar
# lagen, elementen, relaties, impliciete partijen, dekking en artefactversies, tot een beheerder hem leegt
# (`annotatie_prullenbak`). `samenvatting` is wat de weergave en de lijst tonen zonder de zware `inhoud` te lezen.
annotatie_v2_prullenbak = Table("annotatie_v2_prullenbak", metadata,
    Column("id", String(64), primary_key=True), Column("weergave_iri", Text, nullable=False),
    Column("bron_iris", _JSON, nullable=False), Column("verwijderd_door", String(64), nullable=False),
    Column("verwijderd_op", _DT, nullable=False, index=True), Column("samenvatting", _JSON, nullable=False),
    Column("inhoud", _JSON, nullable=False))
# `laag_id` is gezet waar een regel bij één laag hoort; de regel `revisie` (één per geraakte laag aan
# het eind van een schrijftransactie) maakt er de revisiehistorie per laag van. Oudere regels hebben
# hem niet – die laag heeft dan geen historie, geen verkeerde.
annotatie_v2_audit = Table("annotatie_v2_audit", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True), Column("element_id", String(64), nullable=True),
    Column("actor", String(64), nullable=False), Column("actie", String(40), nullable=False),
    Column("detail", _JSON, nullable=False), Column("tijdstip", _DT, nullable=False),
    Column("laag_id", String(64), nullable=True),
    # Welke client het verzoek deed (`auth.huidige_client`): de jurist via de webapp of de agent. `actor` is de persoon.
    Column("client", String(64), nullable=True),
    Index("ix_annotatie_v2_audit_laag", "laag_id", "id"),
    Index("ix_annotatie_v2_audit_actie", "actie", "id"))

# --- Werkgebieden (spoor D, levering 1) ---------------------------------------
# Een werkgebied is een benoemde analyse met bronselecties. Gedeeld tussen analisten, net als de
# annotaties; wie wat deed staat in `werkgebied_audit`. Een werkgebied schrijft nooit annotaties:
# de inventaris leest de bestaande lagen. Archiveren en een selectie weghalen zijn soft (tijdstip),
# zodat de historie blijft kloppen.
werkgebieden = Table("werkgebieden", metadata,
    Column("id", String(64), primary_key=True),
    Column("naam", String(200), nullable=False),
    Column("analysevraag", Text, nullable=False, default=""),
    Column("afbakening", Text, nullable=False, default=""),
    # Startactiviteit a van de Leidraad (aanleiding, context, doel) en een gangbaar praktijkvoorbeeld
    # (activiteit 1b): het dossier waarop Lex zijn voorstellen voor dit werkgebied baseert.
    Column("aanleiding", Text, nullable=False, server_default="", default=""),
    Column("context", Text, nullable=False, server_default="", default=""),
    Column("doel", Text, nullable=False, server_default="", default=""),
    Column("praktijkvoorbeeld", Text, nullable=False, server_default="", default=""),
    # G7 (activiteit 1b): de praktijkvoorbeelden als lijst `[{id, tekst}]`, van gangbaar naar zeldzaam; de eerste is
    # het meest gangbare. `praktijkvoorbeeld` blijft de tekst van de eerste (`werkgebied_store.praktijkvoorbeelden_bij`),
    # zodat wie alleen het oude veld leest, hetzelfde ziet. `_na_kolom` maakt het oude veld de eerste rij.
    Column("praktijkvoorbeelden", _JSON, nullable=False, server_default="[]", default=list),
    # De gebeurtenis in de term van de wet ("kwijtschelding", "verrekening"): het vertrekpunt van de bronselectie
    # langs de vier zoekvragen (skill `references/zoekvragen-bronselectie.md`). De analist kiest haar; leeg = nog
    # niet gekozen.
    Column("gebeurtenis", String(200), nullable=False, server_default="", default=""),
    # De regelingen waarin het werkgebied zoekt (`[{bwb_id, label}]`): het zoekbereik van de bronselectie, gekozen
    # bij het samenstellen of aanvullen. De bronnen per deelvraag komen daarbinnen via de bronselectie.
    Column("regelingen", _JSON, nullable=False, server_default="[]", default=list),
    # Spoor I6: het thema als TOOI-URI uit tooitop (`app/tooi.py`); leeg = nog niet gekozen.
    Column("thema", String(200), nullable=False, server_default="", default=""),
    # ADR-013: de bronconnectors die een gesprek in dit werkgebied standaard aan heeft; NULL = wat de beheerder
    # aanzette. Een gesprek met een eigen stand (`gesprekken.connectors`) gaat voor. (Niet `bronnen`: zo heten de
    # bronselecties in de uitvoer.)
    Column("standaard_connectors", _JSON, nullable=True),
    # G8 (startactiviteiten a–c): de codes uit `jas_startactiviteiten` naast de tekst van aanleiding en doel, de
    # projecttypologie en de set activiteiten die de jurist koos (`{gekozen, redenen}`; NULL = nog niet gekozen).
    # Additief: een oud werkgebied leest lege codes en geen set.
    Column("aanleiding_code", String(64), nullable=False, server_default="", default=""),
    Column("doel_codes", _JSON, nullable=False, server_default="[]", default=list),
    Column("typologie", String(64), nullable=False, server_default="", default=""),
    Column("activiteiten", _JSON, nullable=True),
    Column("peildatum", String(10), nullable=True),
    Column("status", String(24), nullable=False, default="in_voorbereiding"),
    Column("revisie", Integer, nullable=False, default=1),
    Column("aangemaakt_door", String(64), nullable=False),
    Column("aangemaakt", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    # Het samenstellen in het gesprek (activiteit 1) maakt een werkgebied met de id van die intake:
    # een tweede klik op *Aanmaken*, of een herhaling na een storing, levert hetzelfde werkgebied op.
    Column("intake_id", String(64), nullable=True),
    Index("ux_werkgebieden_intake", "intake_id", unique=True))
werkgebied_bronselecties = Table("werkgebied_bronselecties", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("bron_iri", Text, nullable=False),
    Column("bereik", String(16), nullable=False, default="onderliggend"),
    Column("rol", String(16), nullable=False, default="analyseren"),
    Column("reden", Text, nullable=False, default=""),
    Column("label", Text, nullable=False, default=""),
    Column("bwb_id", String(32), nullable=False, default=""),
    Column("snapshot_id", String(128), nullable=False, default=""),
    Column("bron_hash", String(64), nullable=False, default=""),
    Column("toegevoegd_door", String(64), nullable=False),
    Column("toegevoegd", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True),
    # Wie de bepaling voorstelde (WA TRM H1, 8 nov 2026): `lex` (een kandidaat uit de zoeker), `analist` (zelf
    # genoemd of zelf toegevoegd) of leeg (vóór dit veld). Wie besloot staat in `toegevoegd_door`; de reden is wat de
    # analist schreef, nooit een standaardzin.
    Column("voorgesteld_door", String(16), nullable=False, default="", server_default=""))
werkgebied_audit = Table("werkgebied_audit", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("werkgebied_id", String(64), nullable=False),
    Column("actor", String(64), nullable=False),
    Column("actie", String(40), nullable=False),
    Column("detail", _JSON, nullable=False),
    Column("tijdstip", _DT, nullable=False),
    Column("client", String(64), nullable=True),  # zie `annotatie_v2_audit.client`
    Index("ix_werkgebied_audit_werkgebied", "werkgebied_id", "id"))

# --- Begrippen (spoor D, levering 2) ------------------------------------------
# Een begrip hoort bij één werkgebied (het begrippenkader is impliciet: één per werkgebied). De inhoud
# staat als JSON; `begrip_revisies` bewaart per revisie een volledige kopie, want historie is hier een
# eis. Een koppeling verwijst naar een annotatie-element ZONDER foreign key en draagt haar eigen
# bewijsstand: elementen worden hard verwijderd, en een begrip mag zijn onderbouwing daar niet mee
# verliezen. Weghalen is soft (tijdstip).
# `werkgebied_id` leeg is een generiek begrip (ADR-006): het staat boven de werkgebieden, en `ontstaan_in` zegt waar
# het begon. `reconcile_schema` haalt de NOT NULL van een bestaande tabel.
begrippen = Table("begrippen", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=True, index=True),
    Column("status", String(16), nullable=False, default="concept"),
    Column("revisie", Integer, nullable=False, default=1),
    Column("inhoud", _JSON, nullable=False),
    Column("aangemaakt_door", String(64), nullable=False),
    Column("aangemaakt", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Column("geaccordeerd_door", String(64), nullable=True),
    Column("geaccordeerd_op", _DT, nullable=True),
    Column("geaccordeerd_revisie", Integer, nullable=True),
    Column("ontstaan_in", String(64), nullable=True),
    # V3, G6 (K1): de stempel *gevalideerd* op een geaccordeerd begrip – `{door, wanneer, waarmee, revisie}` of leeg. Geen
    # statuswaarde; elke nieuwe revisie wist hem (`begrip_store._gewijzigd_in`). Additief via `reconcile_schema`.
    Column("validatie", _JSON, nullable=True))
# Een werkgebied gebruikt een generiek begrip zonder kopie (ADR-006). `gezien_revisie`: de revisie die dit werkgebied
# zag; een latere wijziging van de inhoud staat bij het herbeoordelen. Stoppen is soft, zoals een koppeling.
werkgebied_begrippen = Table("werkgebied_begrippen", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("begrip_id", String(64), nullable=False, index=True),
    Column("gezien_revisie", Integer, nullable=False),
    Column("door", String(64), nullable=False),
    Column("op", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True))
begrip_revisies = Table("begrip_revisies", metadata,
    Column("begrip_id", String(64), primary_key=True),
    Column("revisie", Integer, primary_key=True),
    Column("actie", String(40), nullable=False),
    Column("detail", _JSON, nullable=False),
    Column("status", String(16), nullable=False),
    Column("inhoud", _JSON, nullable=False),
    Column("actor", String(64), nullable=False),
    Column("tijdstip", _DT, nullable=False))
begrip_koppelingen = Table("begrip_koppelingen", metadata,
    Column("id", String(64), primary_key=True),
    Column("begrip_id", String(64), nullable=False, index=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("element_id", String(64), nullable=False, index=True),
    Column("rol", String(16), nullable=False),
    Column("motivatie", Text, nullable=False, default=""),
    Column("bewijs", _JSON, nullable=False),
    Column("beoordeling", String(16), nullable=False, default="open"),
    Column("beoordeeld_door", String(64), nullable=True),
    Column("beoordeeld_op", _DT, nullable=True),
    Column("toegevoegd_door", String(64), nullable=False),
    Column("toegevoegd", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True),
    # Herbeoordeling (fase F1). `bewijs` blijft de stand van het koppelen en verandert nooit. Herkoppelen
    # aan een opvolger haalt deze koppeling weg en noemt de nieuwe hier; zo blijft de oude bewijsstand
    # als historie leesbaar. `bevestigingen` = [{element_hash, bron_hashes, door, op, motivatie}]: de
    # analist zag de veranderde passage en het begrip klopt nog – de nieuwste is de stand waartegen de
    # actualiteit daarna rekent. Additief, dus `reconcile_schema` zet ze bij.
    Column("vervangen_door", String(64), nullable=True, index=True),
    Column("bevestigingen", _JSON, nullable=True))
# Een element bewust buiten behandeling (fase F1, dekking): geen begrip nodig, met reden. Gedeeld zoals
# het werkgebied; terugdraaien is soft (tijdstip), zodat de audit en de rij het besluit bewaren.
werkgebied_element_besluiten = Table("werkgebied_element_besluiten", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False),
    Column("element_id", String(64), nullable=False),
    Column("stand", String(24), nullable=False, default="buiten_behandeling"),
    Column("reden", Text, nullable=False, default=""),
    Column("besloten_door", String(64), nullable=False),
    Column("besloten_op", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True),
    Index("ix_werkgebied_element_besluiten", "werkgebied_id", "element_id"))
# Deelvragen (vervolg op F, open keuze 4: optioneel). Een deelvraag splitst de analysevraag; ze is
# `actief`, of een `voorgesteld` voorstel van Lex dat de analist overneemt of `afgewezen` (dan stelt Lex
# hem niet opnieuw voor). Een actieve deelvraag hoort bij de scope en draagt dus de revisie van het
# werkgebied; een voorstel niet. Koppelingen naar bronselecties en begrippen zijn een set per deelvraag
# (`soort` bron | begrip), zonder foreign key, zoals de begripskoppelingen. Weghalen is soft.
werkgebied_deelvragen = Table("werkgebied_deelvragen", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("vraag", Text, nullable=False),
    Column("volgorde", Integer, nullable=False, default=0),
    Column("status", String(16), nullable=False, default="actief"),
    Column("herkomst", String(16), nullable=False, default="analist"),       # analist | lex | lex_aangepast
    Column("reden", Text, nullable=False, default=""),
    # Bij een voorstel van Lex dat een actieve deelvraag verbetert: die deelvraag. Overnemen zet haar op
    # `vervangen`, en de opvolger krijgt haar plek en koppelingen.
    Column("vervangt", String(64), nullable=False, default="", server_default=""),
    # G17 (plan methode-gaten fase 2c): `direct` draagt bij aan de analysevraag, `begrippenkader` gaat over de begrippen
    # eromheen; het onderwerp is vrij, om te groeperen. `buiten_scenario`: waarom deze deelvraag geen gebeurtenis uit een
    # scenario nodig heeft (G10d, de controle van 1e); leeg = geen uitzondering.
    Column("soort", String(16), nullable=False, default="direct", server_default="direct"),
    Column("onderwerp", String(100), nullable=False, default="", server_default=""),
    Column("buiten_scenario", Text, nullable=False, default="", server_default=""),
    Column("aangemaakt_door", String(64), nullable=False),
    Column("aangemaakt", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True))
# `soort`: `bron` (een bronselectie), `begrip`, of `stap` (een stap `st-…` uit een scenario van het werkgebied, G10d).
werkgebied_deelvraag_koppelingen = Table("werkgebied_deelvraag_koppelingen", metadata,
    Column("deelvraag_id", String(64), primary_key=True),
    Column("soort", String(16), primary_key=True),
    Column("doel_id", String(64), primary_key=True),
    Column("gekoppeld_door", String(64), nullable=False),
    Column("gekoppeld", _DT, nullable=False),
    # Bij een bron (spoor J): de rol bij díé deelvraag – `analyseren` of `context`. Leeg = de rol van de
    # selectie. Zo is één bepaling kernbron bij de ene deelvraag en contextbron bij de andere.
    Column("rol", String(16), nullable=False, default="", server_default=""),
    # De reden bij díé deelvraag, zoals de analist hem gaf bij opnemen; leeg = geen reden gegeven.
    Column("reden", Text, nullable=False, default="", server_default=""))

# --- Bronselectie per deelvraag (spoor J) --------------------------------------
# De voortgang van de bronselectie, per deelvraag (`deelvraag_id` leeg = de analysevraag van een werkgebied
# zonder deelvragen). Geen rij = `niet_gestart`. Dit is de stand van het wérk, niet van de inhoud: de
# deelvraagstatus (actief, vervangen) en de dekkingscheck (met_bron, geen_bron) staan los. `scope_stand` is de
# hash van analysevraag, afbakening en deelvraagtekst bij het afronden; wijkt die later af, dan moet de
# afronding opnieuw bekeken worden. `geopend`: de laatst geopende deelvraag is de actieve.
bronselectie_voortgang = Table("bronselectie_voortgang", metadata,
    Column("werkgebied_id", String(64), primary_key=True),
    Column("deelvraag_id", String(64), primary_key=True),
    Column("status", String(24), nullable=False),
    Column("fase", String(24), nullable=False, default="kern"),
    # Niet meer gebruikt: de onderzoekspunten zijn open punten (`open_punten`, soort onderzoekspunt). De kolom blijft
    # alleen omdat bestaande databases haar als NOT NULL hebben; niets leest of schrijft haar, de standaard vult haar.
    Column("open_punten", _JSON, nullable=False, default=list),
    Column("scope_stand", String(64), nullable=False, default="", server_default=""),
    Column("revisie", Integer, nullable=False, default=1),
    Column("gewijzigd_door", String(64), nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Column("geopend", _DT, nullable=False),
    # Welke voorstellen er openstonden toen de jurist een fase afsloot: `{"kern": [ids], "rest": [ids]}`. Alleen die
    # zijn daarna *niet gekozen*; wat een latere zoekopdracht vindt, blijft een voorstel (`bronselectie.gezien_bij`).
    # NULL = een rij van vóór 18 nov 2026: dan geldt de fase alleen, zoals toen.
    Column("gezien", _JSON, nullable=True))
# --- De stand van het werk per werkgebied (ADR-018 bijlage A §5.4, besluit 7.12) -------
# Eén generieke stand: soort (`regels`; later `bronselectie`, die nu nog `bronselectie_voortgang` heeft), onderwerp
# (bij regels het uitvoerbegrip), stand, wie en wanneer. Geen rij = `niet_gestart`. Elke rij draagt een eigen revisie
# (412). De standen zijn voor elke soort gelijk (`werkvoortgang_contracts.Stand`).
werkvoortgang = Table("werkvoortgang", metadata,
    Column("werkgebied_id", String(64), primary_key=True),
    Column("soort", String(24), primary_key=True),
    Column("onderwerp", String(64), primary_key=True),
    Column("stand", String(24), nullable=False),
    Column("label", String(200), nullable=False, default="", server_default=""),
    Column("revisie", Integer, nullable=False, default=1),
    Column("gewijzigd_door", String(64), nullable=False),
    Column("gewijzigd", _DT, nullable=False))
# Een besluit over een kandidaat bij één deelvraag: `uitgesloten` (met reden). Opnemen is geen rij
# hier maar een koppeling van de selectie aan de deelvraag. Het besluit op `bron_kandidaten` blijft het
# werkgebiedbrede besluit; een uitsluiting daar geldt voor elke deelvraag.
bron_kandidaat_deelvragen = Table("bron_kandidaat_deelvragen", metadata,
    Column("werkgebied_id", String(64), primary_key=True),
    Column("kandidaat_id", String(64), primary_key=True),
    Column("deelvraag_id", String(64), primary_key=True),
    Column("status", String(16), nullable=False),
    Column("reden", Text, nullable=False, default=""),
    Column("besloten_door", String(64), nullable=False),
    Column("besloten_op", _DT, nullable=False))

# --- Bronnen vinden met Lex (spoor D, fase A) ---------------------------------
# Een bronnenrun past de ontdekmethoden van graph-qa toe op de selectie van een werkgebied. De api
# legt de invoer vast (kern- en contextbronnen, analysevraag), graph-qa zoekt en zet de kandidaten
# terug. Idempotent op (werkgebied, invoer): dezelfde selectie geeft dezelfde run.
# Een kandidaat is per (werkgebied, bron_iri) één rij: vinden meer methoden dezelfde bepaling, dan
# groeit zijn bewijs. Zijn besluit (uitgesloten met reden, opgenomen) blijft staan als een
# latere run hem opnieuw vindt – een uitgesloten kandidaat stelt Lex niet opnieuw voor.
bronnen_runs = Table("bronnen_runs", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("invoer_id", String(32), nullable=False),
    Column("invoer", _JSON, nullable=False),
    Column("status", String(16), nullable=False, default="wacht"),
    Column("meting", _JSON, nullable=True),
    Column("uitkomst_hash", String(64), nullable=True),
    Column("reden", Text, nullable=False, default=""),
    Column("gestart_door", String(64), nullable=False),
    Column("gestart", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Index("ix_bronnen_runs_invoer", "werkgebied_id", "invoer_id"))
bron_kandidaten = Table("bron_kandidaten", metadata,
    Column("werkgebied_id", String(64), primary_key=True),
    Column("id", String(64), primary_key=True),
    Column("bron_iri", Text, nullable=False),
    Column("label", Text, nullable=False, default=""),
    Column("bwb_id", String(32), nullable=False, default=""),
    Column("rol", String(16), nullable=False),
    Column("bewijs", _JSON, nullable=False),
    Column("run_id", String(64), nullable=False),
    Column("status", String(16), nullable=False, default="voorgesteld"),
    Column("reden", Text, nullable=False, default=""),
    Column("besloten_door", String(64), nullable=True),
    Column("besloten_op", _DT, nullable=True),
    Column("voorgesteld", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False))

# --- Voorstellen van Lex (spoor D, levering 3; ADR-004) -----------------------
# Een run is één toepassing van de begrippenketen op het manifest van een werkgebied. De api bouwt en
# bewaart het manifest (de vaste invoer), graph-qa rekent en zet de uitkomst terug. Idempotent op
# (werkgebied, manifest): dezelfde invoer geeft dezelfde groepen, dus een tweede start rekent niet
# opnieuw. Een groep-id is de inhoudshash van de keten (`G…`); een besluit over een groep (afgewezen,
# overgenomen) blijft daardoor staan als dezelfde groep in een latere run terugkomt.
begrippen_runs = Table("begrippen_runs", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("manifest_id", String(32), nullable=False),
    Column("manifest", _JSON, nullable=False),
    Column("overgeslagen", _JSON, nullable=False),
    Column("status", String(16), nullable=False, default="wacht"),
    Column("uitkomst", _JSON, nullable=True),
    Column("uitkomst_hash", String(64), nullable=True),
    Column("vragen_besluiten", _JSON, nullable=False),
    Column("reden", Text, nullable=False, default=""),
    Column("gestart_door", String(64), nullable=False),
    Column("gestart", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    # De model-laag (fase C): groepen, kaarten en oordelen na de verdieping; NULL = nog niet verdiept.
    Column("verdieping", _JSON, nullable=True),
    # De onderzoeksstand (spoor M, `begrip_onderzoek`): de context naast het manifest. Additief, dus
    # `reconcile_schema` zet ze bij; een oude run heeft `onderzoek_id` "" en geen onderzoek.
    Column("onderzoek_id", String(32), nullable=False, server_default="", default=""),
    Column("onderzoek", _JSON, nullable=True),
    Index("ix_begrippen_runs_manifest", "werkgebied_id", "manifest_id"),
    # De laatste ronde van een werkgebied (`begrippen_run_store.laatste`), bij elk laden van het begrippenscherm.
    Index("ix_begrippen_runs_laatste", "werkgebied_id", "gestart"))
betekenisgroepen = Table("betekenisgroepen", metadata,
    Column("werkgebied_id", String(64), primary_key=True),
    Column("id", String(64), primary_key=True),
    Column("run_id", String(64), nullable=False),
    Column("leden", _JSON, nullable=False),
    Column("aandacht", String(8), nullable=False),
    Column("voorstel", _JSON, nullable=False),
    Column("uitleg", _JSON, nullable=False),
    Column("conflicten", _JSON, nullable=False),
    Column("besluit", String(16), nullable=False, default="open"),
    Column("reden", Text, nullable=False, default=""),
    Column("begrip_id", String(64), nullable=True),
    Column("besloten_door", String(64), nullable=True),
    Column("besloten_op", _DT, nullable=True),
    # Fase C: wie de groep vormde (de beslistabel of een oordeel van het model) en de concept-kaart.
    Column("door", String(8), nullable=False, server_default="regel"),
    Column("kaart", _JSON, nullable=True),
    # Fase D: leden die al een begrip werden terwijl de groep open bleef (splitsen). De groep toont
    # alleen de rest; zijn alle leden afgehandeld, dan is de groep overgenomen.
    Column("afgehandeld", _JSON, nullable=True))
# Eén afgeronde batch van de verdieping (fase C). Er staat alleen wat klaar is: een herstart doet de
# batches die hier ontbreken. De sleutel is inhoudelijk (graph-qa `verdieping.batch_id`), dus
# dezelfde batch met hetzelfde model en dezelfde prompt draait één keer.
begrippen_batches = Table("begrippen_batches", metadata,
    Column("run_id", String(64), primary_key=True),
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("soort", String(8), nullable=False),          # vraag | kaart
    Column("ids", _JSON, nullable=False),                # kandidaat- of groep-id's
    Column("resultaat", _JSON, nullable=False),
    Column("model", String(128), nullable=False),
    Column("promptversie", String(32), nullable=False),
    Column("tokens", Integer, nullable=False, default=0),
    Column("gemaakt_door", String(64), nullable=False),
    Column("gemaakt", _DT, nullable=False))

# --- Lex naast de kaart (spoor D, fase E) -------------------------------------
# Een kaartrun is één actie van Lex op één begrip (brondefinitie zoeken, scherpere definitie,
# betekenisverschil, voorbeelden). De api legt de invoer vast – het begrip op zijn revisie, de dragende
# passages en het manifest van het werkgebied –, graph-qa rekent en zet de voorstellen terug. Een
# voorstel is een eigen rij, geen wijziging: pas overnemen door de analist raakt het begrip, en `basis`
# bewaart de waarde van het veld waarop het voorstel rust, zodat niets stil wordt overschreven.
begrip_kaartruns = Table("begrip_kaartruns", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("begrip_id", String(64), nullable=False, index=True),
    Column("actie", String(24), nullable=False),
    Column("invoer_id", String(32), nullable=False),
    Column("invoer", _JSON, nullable=False),
    Column("status", String(16), nullable=False, default="wacht"),
    Column("melding", Text, nullable=False, default=""),
    Column("meting", _JSON, nullable=True),
    Column("uitkomst_hash", String(64), nullable=True),
    Column("reden", Text, nullable=False, default=""),
    Column("gestart_door", String(64), nullable=False),
    Column("gestart", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Index("ix_begrip_kaartruns_invoer", "begrip_id", "actie", "invoer_id"))
# --- Begripsrelaties (spoor D, fase F2) ----------------------------------------
# Een relatie tussen twee begrippen van één werkgebied, met type, richting en bewijs. Voorstellen van Lex
# (uit de relaties tussen elementen van de laatste klare begrippenrun) worden bij het lezen afgeleid; pas
# een besluit schrijft een rij, zodat een afgewezen voorstel niet terugkomt. `stand_van`/`stand_naar` =
# de hash van definitie + context van beide kanten bij het vastleggen: wijkt die af, dan staat de relatie
# in de herbeoordeling. `opvolging` (nieuwe betekenis, combineren) draagt in `bewijs` de vorige status
# van het vervangen begrip, zodat het verwijderen van de opvolger hem terugzet.
begrip_relaties = Table("begrip_relaties", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=True, index=True),      # leeg: de opvolging van een generiek begrip
    Column("van_begrip", String(64), nullable=False, index=True),
    Column("naar_begrip", String(64), nullable=False, index=True),
    Column("type", String(16), nullable=False),
    Column("herkomst", String(16), nullable=False),          # lex | analist | systeem
    Column("bewijs", _JSON, nullable=False),
    Column("toelichting", Text, nullable=False, default=""),
    Column("beoordeling", String(16), nullable=False),       # akkoord | afgewezen
    Column("stand_van", String(64), nullable=False, default=""),
    Column("stand_naar", String(64), nullable=False, default=""),
    Column("door", String(64), nullable=False),
    Column("op", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True))
begrip_voorstellen = Table("begrip_voorstellen", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("begrip_id", String(64), nullable=False, index=True),
    Column("run_id", String(64), nullable=False, index=True),
    Column("actie", String(24), nullable=False),
    Column("veld", String(16), nullable=False),           # definitie | uitleg | open_vragen | voorbeelden
    Column("volgorde", Integer, nullable=False, default=0),
    Column("basis", _JSON, nullable=False),               # {revisie, definitie, definitie_herkomst}
    Column("waarde", _JSON, nullable=False),
    Column("motivatie", Text, nullable=False, default=""),
    Column("aandacht", String(8), nullable=False, default="geel"),
    Column("aandachtspunten", _JSON, nullable=False),
    Column("door", _JSON, nullable=False),                # {bron: model|graaf, model, promptversie}
    Column("status", String(16), nullable=False, default="open"),
    Column("reden", Text, nullable=False, default=""),
    Column("besloten_door", String(64), nullable=True),
    Column("besloten_op", _DT, nullable=True),
    Column("begrip_revisie", Integer, nullable=True),     # de revisie die het overnemen opleverde
    Column("gemaakt", _DT, nullable=False))

# --- Voorstellen van Lex voor een afleidingsregel (ADR-021 §7, PR 6) -------------
# Een kaartje op de tab Regels: per uitvoer zonder regel wat Lex voorstelt (uitvoer, soort, markeringen en een concept in
# contract v2). Geen regel: pas *Regel maken* door de jurist maakt er een (`regel_voorstellen.overnemen`). Eén rij per
# (werkgebied, sleutel); een nieuwe ronde van Lex werkt een open voorstel bij.
regel_voorstellen = Table("regel_voorstellen", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("sleutel", String(200), nullable=False),        # de uitvoer (`regels_kern.Drager.sleutel`)
    Column("uitvoer", String(200), nullable=False),        # de naam van de uitvoer
    Column("uitvoer_begrip_id", String(64), nullable=False, default=""),
    Column("soort", String(16), nullable=False),
    Column("waarom", Text, nullable=False, default=""),
    Column("element_ids", _JSON, nullable=False),
    Column("concept", _JSON, nullable=False),              # RegelInhoudDeel (v2): soort, uitvoer, lidwoord, gevallen
    Column("invoer", _JSON, nullable=False, default=list),  # [{begrip_id, naam}] uit het regelskelet
    Column("ontbreekt", _JSON, nullable=False),
    Column("signalen", _JSON, nullable=False),
    Column("inhoud_hash", String(64), nullable=False),
    Column("status", String(16), nullable=False, default="open"),   # open | niet_nu | overgenomen | vervallen
    Column("reden", Text, nullable=False, default=""),
    Column("regel_id", String(64), nullable=True),
    Column("door", _JSON, nullable=False),                 # {bron: "code", run_id}
    Column("besloten_door", String(64), nullable=True),
    Column("besloten_op", _DT, nullable=True),
    Column("gemaakt", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    # Het kaartje dat iets zegt (18 dec 2026); een rij van daarvoor heeft ze niet (NULL of leeg).
    Column("bron", _JSON, nullable=True),                  # {element_id, label, citaat}
    Column("uitvoer_vraag", _JSON, nullable=True),         # {naam, soort, waarom} zolang er geen uitvoerbegrip is
    Column("grondslag", Text, nullable=False, default="", server_default=""),
    UniqueConstraint("werkgebied_id", "sleutel", name="uq_regel_voorstel_sleutel"))

# --- Lex werkt een regel uit (ADR-021 bijlage B, PR 7) -------------------------
# Zoals de kaartruns en kaartvoorstellen bij een begrip: een kaartrun is één actie van Lex op één regel, en wat hij
# oplevert zijn voorstellen per blok (gevallen, uitleg, toelichting, interpretatie, voorbeelden). Een voorstel wijzigt
# niets; pas *Overnemen* door de jurist raakt de regel (`regel_kaart_store.overnemen`).
regel_kaartruns = Table("regel_kaartruns", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("regel_id", String(64), nullable=False, index=True),
    Column("actie", String(24), nullable=False),
    Column("invoer_id", String(32), nullable=False),
    Column("invoer", _JSON, nullable=False),
    Column("status", String(16), nullable=False, default="wacht"),
    Column("melding", Text, nullable=False, default=""),
    Column("meting", _JSON, nullable=True),
    Column("uitkomst_hash", String(64), nullable=True),
    Column("reden", Text, nullable=False, default=""),
    Column("gestart_door", String(64), nullable=False),
    Column("gestart", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Index("ix_regel_kaartruns_invoer", "regel_id", "actie", "invoer_id"))
regel_kaartvoorstellen = Table("regel_kaartvoorstellen", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("regel_id", String(64), nullable=False, index=True),
    Column("run_id", String(64), nullable=False, index=True),
    Column("actie", String(24), nullable=False),
    Column("blok", String(16), nullable=False),           # gevallen | uitleg | toelichting | interpretatie | voorbeelden
    Column("volgorde", Integer, nullable=False, default=0),
    Column("basis", _JSON, nullable=False),               # {revisie, gevallen, tekst?, voorstel_id?}
    Column("waarde", _JSON, nullable=False),
    Column("motivatie", Text, nullable=False, default=""),
    Column("aandacht", String(8), nullable=False, default="geel"),
    Column("aandachtspunten", _JSON, nullable=False),
    Column("door", _JSON, nullable=False),                # {bron: model, model, promptversie}
    Column("status", String(16), nullable=False, default="open"),   # open | overgenomen | aangepast | afgewezen | vervallen
    Column("reden", Text, nullable=False, default=""),
    Column("besloten_door", String(64), nullable=True),
    Column("besloten_op", _DT, nullable=True),
    Column("regel_revisie", Integer, nullable=True),      # de revisie die het overnemen opleverde
    Column("gemaakt", _DT, nullable=False))

# --- Afleidingsregels (activiteit 3b, ADR-018, ADR-021) ----------------------
# Een regel hoort bij één werkgebied en volgt het patroon van een begrip: de inhoud als JSON (`RegelInhoud` v2: soort,
# regelbegrip, uitvoer, gevallen met termen, voorbeelden), een volledige kopie per revisie in `regel_revisies`, en de
# passages in `regel_dragers` met hun bewijsstand zoals `begrip_koppelingen`: zonder foreign key naar het element, want
# elementen worden hard verwijderd. De v1-regels wist `wis_regels_v1` bij de start.
regels = Table("regels", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("status", String(32), nullable=False, default="concept"),
    Column("revisie", Integer, nullable=False, default=1),
    Column("inhoud", _JSON, nullable=False),
    Column("herkomst", String(16), nullable=False, default="jurist"),      # regel_contracts.Herkomst (≤ 16 tekens)
    Column("opvolger_van", String(64), nullable=True),
    # De regel die deze verving (status `vervangen`, A2 van de e2e-run van 20 nov 2026).
    Column("vervangen_door", String(64), nullable=True),
    Column("aangemaakt_door", String(64), nullable=False),
    Column("aangemaakt", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Column("geaccordeerd_door", String(64), nullable=True),
    Column("geaccordeerd_op", _DT, nullable=True),
    Column("geaccordeerd_revisie", Integer, nullable=True))
regel_revisies = Table("regel_revisies", metadata,
    Column("regel_id", String(64), primary_key=True),
    Column("revisie", Integer, primary_key=True),
    Column("actie", String(40), nullable=False),
    Column("detail", _JSON, nullable=False),
    Column("status", String(32), nullable=False),
    Column("inhoud", _JSON, nullable=False),
    Column("actor", String(64), nullable=False),
    Column("tijdstip", _DT, nullable=False))
regel_dragers = Table("regel_dragers", metadata,
    Column("id", String(64), primary_key=True),
    Column("regel_id", String(64), nullable=False, index=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("element_id", String(64), nullable=False, index=True),
    # Sinds ADR-021 altijd `grondslag` en leeg: een passage draagt de regel als geheel, zonder rol per geval.
    Column("rol", String(16), nullable=False, default="grondslag"),
    Column("geval", String(80), nullable=False, default=""),
    Column("bewijs", _JSON, nullable=False),
    Column("beoordeling", String(16), nullable=False, default="open"),
    Column("beoordeeld_door", String(64), nullable=True),
    Column("beoordeeld_op", _DT, nullable=True),
    # De grond van het oordeel; leeg bij een drager die nog open is of zonder grond beoordeeld werd.
    Column("motivering", Text, nullable=False, server_default=""),
    Column("toegevoegd_door", String(64), nullable=False),
    Column("toegevoegd", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True))
# De waarde van een parameter in een tijdvak (ADR-018 §4): een eigen begrip (`waarde_begrip_id`) bij het
# parameterbegrip. De regel noemt de parameter, nooit de waarde. De kolommen heten bewust niet `begrip_id`: het zijn
# verwijzingen, geen begripsgegevens, en ze verdwijnen met het werkgebied.
parameter_waarden = Table("parameter_waarden", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("parameter_begrip_id", String(64), nullable=False, index=True),
    Column("waarde_begrip_id", String(64), nullable=True),
    Column("waarde", String(200), nullable=False),
    Column("eenheid", String(40), nullable=False, default=""),
    Column("geldig_vanaf", String(10), nullable=True),          # JJJJ-MM-DD; leeg = onbekend
    Column("geldig_tot", String(10), nullable=True),
    Column("element_id", String(64), nullable=True),
    Column("getoetst", Text, nullable=False, default=""),         # welke toestand is gelezen, of "niet getoetst"
    Column("door", String(64), nullable=False),
    Column("op", _DT, nullable=False),
    Column("verwijderd", _DT, nullable=True))

# --- Open punten (L-X-1, ADR-018 §6) -----------------------------------------
# Wat een analyse niet stil mag beslissen: een interpretatiekeuze, ontbrekend uitvoeringsbeleid, een onderzoekspunt
# of een gat in de annotatie. Eén object per punt in een werkgebied; de inhoud (soort, vraag, waar het aan hangt,
# lezingen, wat te toetsen is) als JSON, de keuze van de jurist apart, en een volledige kopie per revisie. De
# revisietabel draagt het werkgebied, zodat het wissen van een werkgebied haar meeneemt (`WERKGEBIED_TABELLEN`).
open_punten = Table("open_punten", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("status", String(16), nullable=False, default="open"),          # open_punt_contracts.Status
    Column("revisie", Integer, nullable=False, default=1),
    Column("inhoud", _JSON, nullable=False),
    Column("keuze", _JSON, nullable=True),                                 # {gekozen, motivering, methode, door, op}
    Column("herkomst", String(16), nullable=False, default="jurist"),      # regel_contracts.Herkomst
    Column("aangemaakt_door", String(64), nullable=False),
    Column("aangemaakt", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False))
open_punt_revisies = Table("open_punt_revisies", metadata,
    Column("open_punt_id", String(64), primary_key=True),
    Column("revisie", Integer, primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("actie", String(40), nullable=False),
    Column("detail", _JSON, nullable=False),
    Column("status", String(16), nullable=False),
    Column("inhoud", _JSON, nullable=False),
    Column("keuze", _JSON, nullable=True),
    Column("actor", String(64), nullable=False),
    Column("tijdstip", _DT, nullable=False))

# --- Juridische scenario's (G10b, plan methode-gaten fase 2b) ------------------
# Een scenario volgt één burger of bedrijf door de juridische gebeurtenissen (skill wetsanalyse,
# `references/juridisch-scenario.md`): de stappen met hun toestand ervoor en erna en de rechtsgevolgen, als JSON.
# `nr` is het volgnummer in het werkgebied (S01, S02) en wordt nooit opnieuw uitgegeven; `volgorde` zet de varianten
# van gangbaar naar zeldzaam. Een volledige kopie per revisie, met het werkgebied, zodat wissen haar meeneemt.
scenarios = Table("scenarios", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("nr", Integer, nullable=False),
    Column("volgorde", Integer, nullable=False, default=0),
    Column("status", String(16), nullable=False, default="concept"),       # scenario_contracts.Status
    Column("revisie", Integer, nullable=False, default=1),
    Column("inhoud", _JSON, nullable=False),
    Column("besluit", _JSON, nullable=True),                               # {door, op, reden} bij geaccordeerd
    Column("herkomst", String(16), nullable=False, default="jurist"),
    Column("aangemaakt_door", String(64), nullable=False),
    Column("aangemaakt", _DT, nullable=False),
    Column("gewijzigd", _DT, nullable=False),
    Index("ux_scenarios_nr", "werkgebied_id", "nr", unique=True))
scenario_revisies = Table("scenario_revisies", metadata,
    Column("scenario_id", String(64), primary_key=True),
    Column("revisie", Integer, primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("actie", String(40), nullable=False),
    Column("detail", _JSON, nullable=False),
    Column("status", String(16), nullable=False),
    Column("inhoud", _JSON, nullable=False),
    Column("actor", String(64), nullable=False),
    Column("tijdstip", _DT, nullable=False))
# De besluiten over de signalen van 3c (G10e, plan methode-gaten fase 2e): *hoort er niet in*, met een reden. De sleutel
# is de soort plus het id van het begrip of de stap (`scenario_controle.signalen`); een signaal met een besluit
# verdwijnt tot de sleutel verandert. Terugnemen is wissen; de audit bewaart beide.
scenario_signaalbesluiten = Table("scenario_signaalbesluiten", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("scenario_id", String(64), nullable=False, index=True),
    Column("sleutel", String(200), nullable=False),
    Column("reden", Text, nullable=False),
    Column("door", String(64), nullable=False),
    Column("op", _DT, nullable=False),
    Index("ux_scenario_signaalbesluiten", "scenario_id", "sleutel", unique=True))
# Het naspelen van een scenario (4a, G10e): één naspeling hoort bij één revisie van het scenario (K4). `oordelen` per
# stap-id: {oordeel: klopt|klopt_niet|onduidelijk, reden, door, op, open_punt_id}. `afgerond` zodra elke stap een
# oordeel heeft; `begrippen` (V3) de geaccordeerde begrippen uit een naspeling waarin alles klopte, voor G6.
scenario_naspelingen = Table("scenario_naspelingen", metadata,
    Column("id", String(64), primary_key=True),
    Column("werkgebied_id", String(64), nullable=False, index=True),
    Column("scenario_id", String(64), nullable=False, index=True),
    Column("scenario_revisie", Integer, nullable=False),
    Column("door", String(64), nullable=False),
    Column("begonnen", _DT, nullable=False),
    Column("afgerond", _DT, nullable=True),
    Column("oordelen", _JSON, nullable=False),
    Column("begrippen", _JSON, nullable=True))

# --- Tokenbudget --------------------------------------------------------------
# Verbruik is een JOURNAAL, geen teller. Eén rij per LLM-call; de stand van nu is een som over het
# huidige venster. Dat heeft drie eigenschappen die een teller niet heeft:
#
#   1. Een verwijderd gesprek raakt het verbruik niet. `gesprek_store.verwijder_gesprek` gooit de
#      berichten hard weg en `annotatie_v2_store.verwijder_weergave` haalt een annotatie weg;
#      daarom is `userid` hier de enige harde sleutel en zijn `gesprek_id`/`run_id` losse metadata
#      ZONDER foreign key. Wat er verbruikt is, is verbruikt – ook als het werk eruit gaat.
#   2. De reset vraagt geen cronjob: het vensterbegin wordt uit het anker gerekend (zie
#      `verbruik.venster_start`), dus er is geen periodieke handeling die kan mislukken of dubbel
#      draaien.
#   3. Elk getal is herleidbaar: "waar zijn mijn tokens heen" is een SELECT.
#
# Alleen inserts; nooit update/delete. De tijdlijn = ORDER BY id. Ook een reset door een beheerder
# raakt deze tabel niet: die is een rij in `budget_audit`, en de som begint daarna later.
token_verbruik = Table(
    "token_verbruik",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("userid", String(64), nullable=False),
    # "agent" (een beurt van Lex) | "verbindingstest" (de admin-LLM-call)
    Column("bron", String(32), nullable=False, default=""),
    Column("model", String(128), nullable=False, default=""),
    # Bij Anthropic is `invoer` de NIET-gecachte rest: het volle promptvolume is
    # invoer + cache_lees + cache_schrijf. Alle vier apart bewaard, zodat een latere weging
    # (een cache-read kost ~0,1×) een rekenregel is en geen migratie.
    Column("invoer", Integer, nullable=False, default=0),
    Column("uitvoer", Integer, nullable=False, default=0),
    Column("cache_lees", Integer, nullable=False, default=0),
    Column("cache_schrijf", Integer, nullable=False, default=0),
    # Herkomst, puur als leesbare context. Geen foreign key – zie punt 1 hierboven.
    Column("gesprek_id", String(64), nullable=True),
    Column("run_id", String(64), nullable=True),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_token_verbruik_user_tijd", "userid", "tijdstip"),
    # Eén boeking per (run, bron): `verbruik.boek` toetst dat al, maar twee gelijktijdige meldingen van dezelfde beurt
    # komen allebei langs die toets. Partieel, want een boeking zonder run (de verbindingstest) ontdubbelt niet.
    Index("ux_token_verbruik_run_bron", "run_id", "bron", unique=True,
          sqlite_where=text("run_id IS NOT NULL AND run_id <> ''"),
          postgresql_where=text("run_id IS NOT NULL AND run_id <> ''")),
)

# Het budgetbeleid: één rij (id=1), voor wat voor iedereen gelijk is. Hoeveel tokens iemand heeft
# staat in `budget_rol`. Een tabel en geen env-knop, omdat de beheerder dit zonder
# redeploy moet kunnen wijzigen; de env levert alleen de beginwaarde bij de allereerste start
# (`verbruik.ensure_seeded`, hetzelfde patroon als bij de modelprofielen).
budget_beleid = Table(
    "budget_beleid",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("periode_dagen", Integer, nullable=False, default=7),
    # Groter dan 0: het venster duurt zoveel kalendermaanden en `periode_dagen` telt niet. Een maand is geen
    # vast aantal dagen, dus "elke 1e om 00:00" kan niet als `periode_dagen`.
    Column("periode_maanden", Integer, nullable=False, default=0, server_default="0"),
    # Vast startmoment. Alle vensters worden hiervandaan geteld, dus iedereen reset tegelijk en de
    # resetdatum is vooraf te noemen. Verschuif dit niet zonder reden: het verspringt ieders venster.
    Column("anker", _DT, nullable=False),
    # Uit = meten maar niet begrenzen (er wordt nog steeds geboekt).
    Column("actief", Boolean, nullable=False, default=True),
    Column("updated_by", String(128), nullable=False, default=""),
    Column("updated", _DT, nullable=False),
)

# Het budget per rol: de enige plek die bepaalt hoeveel tokens iemand heeft. Eén rij per rol, geseed
# door `verbruik.ensure_seeded`. Een budget per gebruiker bestaat niet.
budget_rol = Table(
    "budget_rol",
    metadata,
    Column("rol", String(16), primary_key=True),
    Column("tokens", Integer, nullable=False),
    Column("updated_by", String(128), nullable=False, default=""),
    Column("updated", _DT, nullable=False),
)

# Wie wat deed aan het budget: resets en gewijzigde instellingen. Net als `token_verbruik` alleen
# inserts. Een reset is hier ook de waarheid, niet alleen de melding ervan: de som van een gebruiker
# begint bij zijn laatste rij met `actie = 'verbruik_reset'` binnen het venster
# (`verbruik.reset_in_venster`). Zo is er geen tweede plek die kan afwijken van de audit.
#
# `doel` is de userid bij een reset, de rol bij een rolbudget en leeg bij het beleid.
# De bronconnectors (ADR-013): welke de beheerder heeft aangezet. Welke er bestaan, staat in de code
# (`app/connectors.py`, gelijk aan `tools.CONNECTORS` van graph-qa); een rij ontbreekt = uit.
connectors = Table(
    "connectors",
    metadata,
    Column("naam", String(64), primary_key=True),
    Column("aan", Boolean, nullable=False, default=False),
    Column("door", String(128), nullable=False, default=""),
    Column("bijgewerkt", _DT, nullable=False),
)

connector_audit = Table(
    "connector_audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("naam", String(64), nullable=False),
    Column("actie", String(32), nullable=False),
    Column("door", String(128), nullable=False),
    Column("details", _JSON, nullable=False, default=dict),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_connector_audit_naam", "naam", "id"),
)

# De plugins van Lex (plan contenttoets, C4): welke de beheerder aanbiedt. Welke er bestaan, staat in de code
# (`bronmodel.plugins`); een rij ontbreekt = uit. Hetzelfde patroon als de bronconnectors.
plugins = Table(
    "plugins",
    metadata,
    Column("naam", String(64), primary_key=True),
    Column("aan", Boolean, nullable=False, default=False),
    Column("door", String(128), nullable=False, default=""),
    Column("bijgewerkt", _DT, nullable=False),
)

plugin_audit = Table(
    "plugin_audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("naam", String(64), nullable=False),
    Column("actie", String(32), nullable=False),
    Column("door", String(128), nullable=False),
    Column("details", _JSON, nullable=False, default=dict),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_plugin_audit_naam", "naam", "id"),
)

# De modelkeuzes van Lex: welk modelprofiel een agentprofiel (`agent:<profiel>`) of een stap zonder profiel (`stap:<rol>`)
# gebruikt. Welke sleutels er zijn, staat in de code (`bronmodel.modelkeuzes`); een rij ontbreekt = de sleutel volgt het
# standaardprofiel. Graph-qa leest de stand (`GET /v1/modelkeuzes`) en neemt alleen de modelnaam over. Geen foreign key
# naar `llm_profiles`: het verwijderen van een profiel dat gekozen is weigert de code (`profiles.delete_profile`).
modelkeuzes = Table(
    "modelkeuzes",
    metadata,
    Column("sleutel", String(96), primary_key=True),
    Column("profiel", String(128), nullable=False),
    Column("door", String(128), nullable=False, default=""),
    Column("bijgewerkt", _DT, nullable=False),
)

# Wie welk profiel aan een sleutel gaf, append-only (zoals `connector_audit`). `details` = {"was": …, "wordt": …}, met
# `null` voor het standaardprofiel.
modelkeuze_audit = Table(
    "modelkeuze_audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("sleutel", String(96), nullable=False),
    Column("actie", String(32), nullable=False),
    Column("door", String(128), nullable=False),
    Column("details", _JSON, nullable=False, default=dict),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_modelkeuze_audit_sleutel", "sleutel", "id"),
)

# De werkplaats (ADR-016 deel B): wat een gebruiker zelf maakt. Eén levenscyclus voor elke soort (skill, agentprofiel,
# later een MCP-server): geen tabel per soort; wat een soort is, staat in `bronmodel.werkplaats`. Een onderdeel heeft een
# eigenaar; de naam is uniek per soort en eigenaar zolang het niet is ingetrokken (in code bewaakt, binnen de
# transactie). De stand (concept, ingetrokken, later voorgesteld en actief) wordt afgeleid en nergens opgeslagen.
werkplaats_onderdelen = Table(
    "werkplaats_onderdelen",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("soort", String(32), nullable=False),
    Column("naam", String(64), nullable=False),
    Column("eigenaar", String(64), nullable=False),
    # Door een beheerder gedeeld voor de proef van anderen (§B4).
    Column("gedeeld", Boolean, nullable=False, default=False),
    Column("ingetrokken_op", _DT, nullable=True),
    Column("ingetrokken_door", String(64), nullable=False, default=""),
    Column("gemaakt", _DT, nullable=False),
    Column("bijgewerkt", _DT, nullable=False),
    Index("ix_werkplaats_onderdelen_eigenaar", "eigenaar", "soort", "naam"),
    # Eén lopend concept per soort, naam en eigenaar: race-vrij tussen replica's. Een ingetrokken onderdeel telt niet.
    Index("ux_werkplaats_onderdelen_lopend", "soort", "naam", "eigenaar", unique=True,
          postgresql_where=text("ingetrokken_op IS NULL"), sqlite_where=text("ingetrokken_op IS NULL")),
)

# Een versie is een volledige snapshot (`bestanden`: pad → tekst) met één hash (`bronmodel.werkplaats.hash_van`). De
# tabel groeit alleen aan: een versie wordt nooit gewijzigd of verwijderd. `geldig` en `bevindingen` zijn de uitkomst
# van poort 1 bij het opslaan; een versie die de toets niet haalt, wordt bewaard maar kan niet naar de proef of een PR.
werkplaats_versies = Table(
    "werkplaats_versies",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("onderdeel_id", String(64), nullable=False),
    Column("nummer", Integer, nullable=False),
    Column("hash", String(64), nullable=False),
    # De hash van de versie in het image waarop dit concept voortbouwt; leeg bij een nieuw onderdeel.
    Column("basis_hash", String(64), nullable=False, default=""),
    Column("bestanden", _JSON, nullable=False),
    Column("toelichting", String(500), nullable=False, default=""),
    Column("geldig", Boolean, nullable=False),
    Column("bevindingen", _JSON, nullable=False, default=list),
    Column("door", String(64), nullable=False),
    Column("gemaakt", _DT, nullable=False),
    Index("ux_werkplaats_versies_nummer", "onderdeel_id", "nummer", unique=True),
)

# Elke handeling in de werkplaats, append-only, zonder de inhoud van een bestand: het onderdeel, de versie, de hash en
# wie. `onderdeel_id` is leeg bij het beleid.
werkplaats_audit = Table(
    "werkplaats_audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("onderdeel_id", String(64), nullable=False, default=""),
    Column("actie", String(32), nullable=False),
    Column("door", String(64), nullable=False),
    Column("details", _JSON, nullable=False, default=dict),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_werkplaats_audit_onderdeel", "onderdeel_id", "id"),
)

# Wat er aan skills en agentprofielen in het draaiende image van graph-qa zit (ADR-016 §B1): één rij (id 1), zoals
# graph-qa het bij het starten meldt. `hashes` (`<soort>/<naam>` → hash) is klein en genoeg voor de stand; `onderdelen`
# draagt ook de bestanden, voor *Bewerken* en de toets over de skills heen. Een kopie van een feit, geen oordeel: of een
# versie actief is, wordt bij het lezen afgeleid en nergens opgeslagen.
werkplaats_image = Table(
    "werkplaats_image",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("pakket_hash", String(64), nullable=False),
    # De commit waaruit het image is gebouwd, zoals graph-qa hem kent; leeg als het image hem niet draagt.
    Column("revisie", String(64), nullable=False, default=""),
    Column("hashes", _JSON, nullable=False),
    Column("onderdelen", _JSON, nullable=False),
    Column("gemeld_op", _DT, nullable=False),
)

# Het beleid van de werkplaats: één rij (id 1). Zonder rij geldt de standaard (`werkplaats_store.BELEID`).
werkplaats_beleid = Table(
    "werkplaats_beleid",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("analist_mag_maken", Boolean, nullable=False),
    Column("door", String(64), nullable=False, default=""),
    Column("bijgewerkt", _DT, nullable=False),
)

budget_audit = Table(
    "budget_audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("actie", String(32), nullable=False),
    Column("doel", String(64), nullable=False, default=""),
    Column("door", String(128), nullable=False),
    # De stand vlak vóór een reset; de oude en de nieuwe waarde bij een wijziging.
    Column("details", _JSON, nullable=False, default=dict),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_budget_audit_actie_doel_tijd", "actie", "doel", "tijdstip"),
)


# --- Gesprekken-domein (chat-werkruimte) --------------------------------------
# Persistente chatgeschiedenis van de werkplek. Anders dan het annotatie-domein (client-gescopet,
# gedeeld) zijn gesprekken **per gebruiker** gescopet via `user_id` – de identiteit die de BFF uit de
# ingelogde sessie als vertrouwde `X-User-Id`-header meegeeft (nooit uit browser-input). Eén rij per
# gesprek; de berichten staan als aparte, geordende rijen (append-only in de praktijk: de UI voegt toe).
gesprekken = Table(
    "gesprekken",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("user_id", String(64), nullable=False, default=""),
    Column("titel", Text, nullable=False, default=""),
    Column("created", _DT, nullable=False),
    Column("updated", _DT, nullable=False),
    # Het werkgebied waar dit gesprek bij hoort (leeg = een los gesprek). Geen foreign key: een
    # gewist werkgebied maakt het gesprek los (`werkgebied_store.wis`), het verslag blijft staan.
    Column("werkgebied_id", String(64), nullable=False, default="", server_default=""),
    # Het gesprek waar dit gesprek een deelgesprek van is (ADR-012, ADR-016 §A3; leeg = geen), de delegatie die het
    # startte, en het profiel van de subagent dat op het deelgesprek vastligt (leeg bij een regie). Zelfde werkgebied
    # (of allebei los) en dezelfde gebruiker; verdwijnt de ouder of verhuist het gesprek, dan wordt het weer los.
    Column("ouder_id", String(64), nullable=False, default="", server_default=""),
    Column("delegatie_id", String(64), nullable=False, default="", server_default=""),
    Column("profiel", String(64), nullable=False, default="", server_default=""),
    # Gearchiveerd = uit de navigatie, niet weg.
    Column("gearchiveerd", _DT, nullable=True),
    # ADR-013: de bronconnectors die in dit gesprek aanstaan (het menu boven het invoerveld); NULL = de standaard van
    # het werkgebied, en zonder werkgebied wat de beheerder aanzette.
    Column("connectors", _JSON, nullable=True),
    # De plugins die in dit gesprek aanstaan (plan contenttoets, C4); NULL = wat de beheerder aanbiedt.
    Column("plugins", _JSON, nullable=True),
    Index("ix_gesprekken_user_updated", "user_id", "updated"),
)

# Een delegatie (ADR-016 §A5, ADR-012): graph-qa zet werk uit in kindgesprekken – een regie (de regisseur verdeelt het
# werk in een werkgebied per deelvraag) of een subagent van de centrale agent (ook in een los gesprek, `werkgebied_id`
# leeg). De api houdt het object bij: het plan, de stand en de uitkomst. Er loopt hoogstens één delegatie per gebruiker
# en één regie per werkgebied (de partiële unieke indexen); een delegatie die `VERWEESD_NA` niets van zich liet horen,
# telt als mislukt en houdt geen slot meer vast (`delegatie_store`).
delegaties = Table(
    "delegaties",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("soort", String(16), nullable=False, default="regie", server_default="regie"),
    Column("werkgebied_id", String(64), nullable=False, default="", server_default=""),
    Column("gesprek_id", String(64), nullable=False),
    Column("user_id", String(64), nullable=False),
    Column("opdracht", String(32), nullable=False),
    Column("plan_id", String(64), nullable=False),
    Column("plan", _JSON, nullable=False, default=dict),
    Column("status", String(16), nullable=False),
    Column("uitkomst", _JSON, nullable=False, default=dict),
    Column("budget_aandeel", Integer, nullable=False, default=0, server_default="0"),
    # De jurist vroeg in een deelgesprek zelf door (ADR-016 §A4): wat er nu ligt, kan afwijken van het rapport.
    Column("later_gewijzigd", Boolean, nullable=False, default=False, server_default=text("false")),
    Column("gestart", _DT, nullable=False),
    Column("hartslag", _DT, nullable=False),
    Column("afgerond", _DT, nullable=True),
    Index("ix_delegaties_werkgebied", "werkgebied_id", "gestart"),
    Index("ix_delegaties_gesprek", "gesprek_id", "gestart"),
    Index("ux_delegaties_lopend_regie_werkgebied", "werkgebied_id", unique=True,
          sqlite_where=text("status = 'loopt' AND soort = 'regie'"),
          postgresql_where=text("status = 'loopt' AND soort = 'regie'")),
    Index("ux_delegaties_lopend_gebruiker", "user_id", unique=True,
          sqlite_where=text("status = 'loopt'"), postgresql_where=text("status = 'loopt'")),
)

# De berichten binnen een gesprek. `inhoud` (JSON) draagt de heterogene payload van één beurt – de
# velden van `gesprek_contracts.BerichtInvoer` die niet leeg zijn (tekst, denk, bronnen, artefact,
# annotatie_doel, reeks, …; zie `gesprek_store._inhoud`). De tijdlijn = ORDER BY id.
# Momentopnamen van artefacten (4 nov 2026): de stand van een artefact direct na de beurt van Lex die het opleverde,
# voor de versiekiezer (‹ versie n van m ›) zoals bij Claude. Eén rij per (run, artefact); het bericht verwijst ernaar
# met `artefact.ref.versie`. `werkgebied_id` is leeg bij een annotatie; `wis` van een werkgebied neemt de rest mee.
artefact_versies = Table("artefact_versies", metadata,
    Column("id", String(64), primary_key=True),
    Column("soort", String(32), nullable=False),
    Column("sleutel", String(600), nullable=False, index=True),
    Column("werkgebied_id", String(64), nullable=False, server_default="", default=""),
    Column("gesprek_id", String(64), nullable=False, server_default="", default=""),
    Column("run_id", String(64), nullable=False),
    Column("inhoud", _JSON, nullable=False),
    Column("gemaakt", _DT, nullable=False),
    Index("ux_artefact_versies_run_sleutel", "run_id", "sleutel", unique=True))

gesprek_berichten = Table(
    "gesprek_berichten",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("gesprek_id", String(64), nullable=False),
    Column("rol", String(16), nullable=False, default="user"),
    Column("inhoud", _JSON, nullable=False, default=dict),
    # De idempotentiesleutel van een agent-beurt. Als eigen kolom (en niet alleen in `inhoud`)
    # kan de database afdwingen dat één run maar één bericht oplevert. Leeg voor berichten die niet
    # uit een run komen (de vraag van de gebruiker), vandaar de partiële index hieronder.
    Column("run_id", String(64), nullable=False, server_default="", default=""),
    Column("created", _DT, nullable=False),
    Index("ix_gesprek_berichten_gesprek", "gesprek_id", "id"),
    # Twee tabbladen kunnen op dezelfde run meekijken en de api draait op maxReplicas 3: een
    # check-then-insert dekt die race niet. Partieel, want lege run_ids zijn er veel.
    Index(
        "ux_gesprek_berichten_run",
        "run_id",
        unique=True,
        sqlite_where=text("run_id <> ''"),
        postgresql_where=text("run_id <> ''"),
    ),
)


# --- Eigen documenten (ADR-019) ---------------------------------------------------
# Een document van een gebruiker (fase 1). `scope` is `gebruiker` (privé, K3) of `werkgebied` (gedeeld in het werkgebied
# `werkgebied_id`, plan fase 5, 5e); `platform` (spoor E) komt later op dezelfde tabellen. De status loopt `ontvangen → controle → verwerken → klaar |
# geweigerd`; `verwijderd` is de grafsteen: de metadata en de hash blijven, de inhoud is weg (D8). `verloopt_op` schuift
# bij elk gebruik op met de bewaartermijn van het beleid (K7).
documenten = Table(
    "documenten",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("scope", String(16), nullable=False, default="gebruiker"),
    Column("eigenaar", String(64), nullable=False),
    Column("titel", String(300), nullable=False),
    Column("bestandsnaam", String(255), nullable=False),
    Column("mimetype", String(100), nullable=False),
    Column("grootte", BigInteger, nullable=False),
    Column("sha256", String(64), nullable=False),
    Column("paginas", Integer, nullable=False, default=0),
    Column("tokens_geschat", Integer, nullable=False, default=0),
    Column("status", String(16), nullable=False),
    Column("weigerreden", Text, nullable=False, default=""),
    Column("extractor_versie", String(32), nullable=False, default=""),
    # De versie van de fulltext-index van de chunks (`documenten_store.INDEX_VERSIE`, plan fase 5, 5g). Een document met
    # een lagere versie indexeert de bewaartaak opnieuw (`documenten_store.herindexeer`), zonder nieuwe extractie.
    Column("index_versie", Integer, nullable=False, default=0, server_default="0"),
    # De versie van de herkende wetsverwijzingen (`document_verwijzingen.VERSIE`, plan kennis-retrieval X1a). Een document
    # met een lagere versie herkent de bewaartaak opnieuw (`document_verwijzingen.herken_open`); 0 = nog niet herkend, ook
    # als de graaf bij het verwerken niet te bereiken was.
    Column("verwijzingen_versie", Integer, nullable=False, default=0, server_default="0"),
    # De stand van de graaf waartegen de verwijzingen getoetst zijn (`document_verwijzingen.Graafstand.versie`, X1c): een
    # hash over de regelingen en hun toestand. Wijkt hij af na een import, dan toetst de bewaartaak het document opnieuw.
    Column("verwijzingen_graaf", String(32), nullable=False, default="", server_default=""),
    # Of er een virusscan was (`overgeslagen` tot fase 4, K6: ClamAV vóór productie).
    Column("virusscan", String(16), nullable=False, default=""),
    Column("geupload_op", _DT, nullable=False),
    Column("bijgewerkt_op", _DT, nullable=False),
    Column("laatst_gebruikt_op", _DT, nullable=False),
    Column("verloopt_op", _DT, nullable=False),
    Column("verwijderd_op", _DT, nullable=True),
    Column("verwijderd_door", String(64), nullable=False, default=""),
    # Welke pagina's een afbeelding dragen en welke alleen uit beeld bestaan (`documenten_store.beeldstand`);
    # NULL bij een document van vóór extractor `pypdfium2-2` (onbekend).
    Column("beelden", _JSON, nullable=True),
    # `pagina` (PDF) of `blok` (TXT, MD, DOCX; ADR-019 fase 4, 4c): wat een rij in `document_paginas` is, en de letter in
    # de vindplaats (`doc:<id>:p<n>` of `:b<n>`). NULL = pagina (een document van vóór 4c).
    Column("eenheid", String(8), nullable=True),
    # Het werkgebied waarin het document gedeeld is (scope `werkgebied`; leeg = privé). Een grafsteen houdt het, zodat
    # het rapport van het werkgebied hem toont. Geen foreign key: een gewist werkgebied maakt het document weer privé
    # (`documenten_store.los_van_werkgebied`), het document blijft van wie het uploadde.
    Column("werkgebied_id", String(64), nullable=False, default="", server_default=""),
    # De kennisbank (scope `platform`, plan fase 5, 5f; spoor E D8): versie en datum van het stuk, tot wanneer het geldt
    # (ISO-datum, leeg = onbepaald), de soort (`beleid`, `handleiding`, `overig`), het document dat het vervangt, wie
    # het uploadde (de eigenaar is daar `kennisbank_store.EIGENAAR`), en het intrekken: een ingetrokken stuk houdt zijn
    # inhoud, zodat een oud citaat verklaarbaar blijft. Leeg bij een eigen document.
    Column("versie", String(40), nullable=False, default="", server_default=""),
    Column("datum", String(10), nullable=False, default="", server_default=""),
    Column("geldig_tot", String(10), nullable=False, default="", server_default=""),
    # Het begin van de gelding (ADR-020 §7, R3): door de beoordelaar ingevuld bij opname, leeg = onbekend. `datum` (de
    # datum van het stuk) is geen terugval.
    Column("geldig_vanaf", String(10), nullable=False, default="", server_default=""),
    Column("soort", String(16), nullable=False, default="", server_default=""),
    Column("vervangt", String(64), nullable=False, default="", server_default=""),
    Column("geupload_door", String(64), nullable=False, default="", server_default=""),
    Column("ingetrokken_op", _DT, nullable=True),
    Column("ingetrokken_door", String(64), nullable=False, default="", server_default=""),
    Column("intrekreden", Text, nullable=False, default="", server_default=""),
    # Het kennisvoorstel waaruit een stuk in de kennisbank kwam (plan contenttoets-bronnen, T3): van een citaat terug naar
    # de toets. Leeg bij een stuk dat de beheerder zelf uploadde of een eigen document.
    Column("kennisvoorstel_id", String(64), nullable=False, default="", server_default=""),
    # Actueel houden (plan contenttoets-bronnen, P7): wie in de organisatie het stuk bijhoudt, en wanneer de beheerder het
    # opnieuw bekijkt (ISO-datum; standaard een jaar na opname bij een stuk zonder `geldig_tot`, leeg met een einddatum).
    Column("kennis_eigenaar", String(300), nullable=False, default="", server_default=""),
    Column("herbeoordelen_op", String(10), nullable=False, default="", server_default=""),
    Index("ix_documenten_eigenaar", "eigenaar", "status"),
    Index("ix_documenten_werkgebied", "werkgebied_id", "status"),
    Index("ix_documenten_verloopt", "verloopt_op"),
    # Hetzelfde bestand van dezelfde eigenaar is één document (D5), zolang het niet geweigerd of verwijderd is.
    Index("ux_documenten_eigenaar_sha", "eigenaar", "sha256", unique=True,
          postgresql_where=text("status NOT IN ('geweigerd', 'verwijderd')"),
          sqlite_where=text("status NOT IN ('geweigerd', 'verwijderd')")),
)

# Het origineel, apart, zodat het lezen van pagina's de bytes niet meeneemt (D5, K5: bytea tot Blob Storage nodig is).
document_bestanden = Table(
    "document_bestanden",
    metadata,
    Column("document_id", String(64), primary_key=True),
    Column("inhoud", LargeBinary, nullable=False),
)

# De canonieke tekst per pagina (D4): daartegen toetst de grounding. `masker` zijn de spans [start, eind) die kop- of
# voetregel zijn: gemaskeerd, niet weggeknipt, zodat offsets (Unicode-codepoints) blijven kloppen.
document_paginas = Table(
    "document_paginas",
    metadata,
    Column("document_id", String(64), nullable=False),
    Column("nummer", Integer, nullable=False),
    Column("tekst", Text, nullable=False),
    Column("teksthash", String(64), nullable=False),
    Column("masker", _JSON, nullable=False, default=list),
    # De afbeeldingen op de pagina (`documenten_extractie._beelden`): vak en pixelmaat. NULL = onbekend.
    Column("beelden", _JSON, nullable=True),
    # Bij een blok (4c): `kop`, `alinea`, `lijst`, `tabel` of `code`, voor de weergave. NULL bij een pagina.
    Column("soort", String(8), nullable=True),
    PrimaryKeyConstraint("document_id", "nummer"),
)

# Een chunk is alleen een span in de paginatekst, zonder eigen tekst die kan afwijken (D5). `tsv` is de fulltext
# (`dutch` en `simple`) op Postgres, gevuld bij het verwerken; op SQLite (de tests) blijft hij leeg en zoekt de store
# in Python.
document_chunks = Table(
    "document_chunks",
    metadata,
    Column("document_id", String(64), nullable=False),
    Column("pagina", Integer, nullable=False),
    Column("start", Integer, nullable=False),
    Column("eind", Integer, nullable=False),
    Column("kop", Text, nullable=True),
    Column("tsv", Text().with_variant(TSVECTOR(), "postgresql"), nullable=True),
    PrimaryKeyConstraint("document_id", "pagina", "start"),
    Index("ix_document_chunks_tsv", "tsv", postgresql_using="gin").ddl_if(dialect="postgresql"),
)

# De wetsverwijzingen in een chunk (plan kennis-retrieval X1a, KR2: in Postgres, bij de chunk; *noemt*, nooit *werkt uit*).
# Code herkent ze bij het verwerken, zonder model (`document_verwijzingen`). `start`/`eind` zijn offsets in de paginatekst
# (codepoints, zoals de chunk), `chunk_start` is de chunk waarin de verwijzing begint. `bron_iri` is de bronnode
# (`bronmodel.vindplaats`: het lid, het artikel of de regeling), leeg als de regeling onbekend is. `status`: `in_graaf`,
# `buiten_graaf` (BWB-id bekend, niet in de graaf), `vervallen`, `niet_in_regeling` (de regeling staat in de graaf, het
# artikel niet: vernummerd of geschrapt, X1c), `onbekend` of `afgeleid` (de titel of de kop noemt de regeling, de
# verwijzing niet). `graafstatus` is wat de graaf over het artikel zegt (`goed`, `vervallen`, `nogniet`).
document_verwijzingen = Table(
    "document_verwijzingen",
    metadata,
    Column("document_id", String(64), nullable=False),
    Column("pagina", Integer, nullable=False),
    Column("start", Integer, nullable=False),
    Column("eind", Integer, nullable=False),
    Column("chunk_start", Integer, nullable=False),
    Column("soort", String(16), nullable=False),
    Column("naam", String(300), nullable=False, default=""),
    Column("bwb_id", String(16), nullable=False, default=""),
    Column("artikel", String(32), nullable=False, default=""),
    Column("lid", String(16), nullable=False, default=""),
    Column("bron_iri", String(300), nullable=False, default=""),
    Column("status", String(16), nullable=False),
    Column("graafstatus", String(16), nullable=False, default=""),
    PrimaryKeyConstraint("document_id", "pagina", "start"),
    Index("ix_document_verwijzingen_bron", "bron_iri"),
)

# --- Kennisvoorstellen (plan contenttoets-bronnen, P2–P4) ---------------------------------------------------------
# Een redacteur behoudt een bewering op beleid en stelt de bron voor: een gepubliceerde regeling (een importverzoek voor
# de graaf) of een document (voor de kennisbank). Gedeeld werk met een eigen leven, los van het gesprek (P3). `sleutel`
# voegt voorstellen voor dezelfde bron samen (het BWB-id, de sha256 of de genormaliseerde titel), zolang ze open zijn.
# `gegevens` draagt de bron en wat de kennisbank vraagt; `besluit` het besluit van de beheerder (wie, wanneer, reden,
# waar het is opgenomen).
kennisvoorstellen = Table(
    "kennisvoorstellen",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("bronsoort", String(16), nullable=False),
    Column("status", String(24), nullable=False),
    Column("sleutel", String(320), nullable=False),
    Column("titel", String(300), nullable=False),
    Column("gegevens", _JSON, nullable=False, default=dict),
    Column("besluit", _JSON, nullable=True),
    Column("ingediend_door", String(64), nullable=False),
    Column("ingediend_op", _DT, nullable=False),
    Column("bijgewerkt_op", _DT, nullable=False),
    Index("ix_kennisvoorstellen_sleutel", "sleutel", "status"),
)

# De herkomst van een voorstel: per bevinding van een toets één rij (een bevinding stelt één bron voor). Alleen het citaat
# van de bewering, niet de content (privacy, plan §Procesafspraken).
kennisvoorstel_herkomst = Table(
    "kennisvoorstel_herkomst",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("voorstel_id", String(64), nullable=False),
    Column("gesprek_id", String(64), nullable=False),
    Column("run_id", String(128), nullable=False),
    Column("nr", Integer, nullable=False),
    Column("citaat", Text, nullable=False),
    Column("oordeel", String(32), nullable=False),
    Column("peildatum", String(10), nullable=False, default=""),
    Column("toelichting", Text, nullable=False, default=""),
    Column("passage", _JSON, nullable=True),
    Column("door", String(64), nullable=False),
    Column("op", _DT, nullable=False),
    UniqueConstraint("gesprek_id", "run_id", "nr", name="ux_kennisvoorstel_herkomst_bevinding"),
    Index("ix_kennisvoorstel_herkomst_voorstel", "voorstel_id"),
)

# De herkomst van een besloten voorstel waarvan de bevinding opnieuw is ingediend (review dec 2026, AD8): dezelfde
# kolommen, zonder de unieke index op de bevinding, zodat het besloten voorstel haar blijft tonen en de bevinding een
# nieuw voorstel kan dragen.
kennisvoorstel_herkomst_archief = Table(
    "kennisvoorstel_herkomst_archief",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("voorstel_id", String(64), nullable=False),
    Column("gesprek_id", String(64), nullable=False),
    Column("run_id", String(128), nullable=False),
    Column("nr", Integer, nullable=False),
    Column("citaat", Text, nullable=False),
    Column("oordeel", String(32), nullable=False),
    Column("peildatum", String(10), nullable=False, default=""),
    Column("toelichting", Text, nullable=False, default=""),
    Column("passage", _JSON, nullable=True),
    Column("door", String(64), nullable=False),
    Column("op", _DT, nullable=False),
    Column("gearchiveerd_op", _DT, nullable=False),
    Index("ix_kennisvoorstel_herkomst_archief_voorstel", "voorstel_id"),
    Index("ix_kennisvoorstel_herkomst_archief_door", "door"),
)

# De audit van de voorstellen: alleen inserts.
kennisvoorstel_audit = Table(
    "kennisvoorstel_audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("voorstel_id", String(64), nullable=False),
    Column("actie", String(32), nullable=False),
    Column("door", String(64), nullable=False),
    Column("details", _JSON, nullable=False, default=dict),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_kennisvoorstel_audit_voorstel", "voorstel_id", "id"),
)

# In gebruik: welk document bij welk gesprek hoort (D9). Hoogstens `max_per_gesprek` per gesprek.
document_gebruik = Table(
    "document_gebruik",
    metadata,
    Column("document_id", String(64), nullable=False),
    Column("gesprek_id", String(64), nullable=False),
    Column("gekoppeld_op", _DT, nullable=False),
    PrimaryKeyConstraint("document_id", "gesprek_id"),
    Index("ix_document_gebruik_gesprek", "gesprek_id"),
)

# Wat graph-qa na het verwijderen van een document nog moet opschonen (ADR-019 D8.2, plan fase 4, 4a): per gesprek
# waarin het document ooit hing een opdracht. graph-qa haalt ze op en meldt ze af (`documenten_store.opschoning`); de api
# kent graph-qa niet. Zonder inhoud: alleen het document, het gesprek en de telling.
document_opschoning = Table(
    "document_opschoning",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("document_id", String(64), nullable=False),
    Column("gesprek_id", String(64), nullable=False),
    Column("aangemaakt_op", _DT, nullable=False),
    Column("klaar_op", _DT, nullable=True),
    Column("telling", _JSON, nullable=True),
    Index("ix_document_opschoning_open", "klaar_op", "id"),
)

# Append-only: geupload, geweigerd, verwerkt, gekoppeld, ontkoppeld, verwijderd, verlopen, beleid. Zonder inhoud (D5):
# geen tekst, alleen wie, wat, waarom en de metadata. `document_id` is leeg bij een weigering vóór er een document was.
document_audit = Table(
    "document_audit",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("document_id", String(64), nullable=False, default=""),
    Column("eigenaar", String(64), nullable=False, default=""),
    Column("actie", String(16), nullable=False),
    Column("actor", String(64), nullable=False),
    Column("rol", String(16), nullable=False),
    Column("reden", Text, nullable=False, default=""),
    Column("details", _JSON, nullable=False, default=dict),
    Column("tijdstip", _DT, nullable=False),
    Index("ix_document_audit_eigenaar", "eigenaar", "id"),
    Index("ix_document_audit_document", "document_id", "id"),
)

# De limieten en de bewaartermijn (K4, K7): één rij (id 1), door de beheerder gezet. Zonder rij gelden de standaarden
# (`documenten_store.BELEID`).
documenten_beleid = Table(
    "documenten_beleid",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("waarden", _JSON, nullable=False),
    Column("door", String(64), nullable=False, default=""),
    Column("bijgewerkt", _DT, nullable=False),
)


# --- engine-beheer -------------------------------------------------------------

_engine: AsyncEngine | None = None


def init_engine(url: str, **kwargs) -> AsyncEngine:
    """(Her)initialiseer de globale async engine. Een in-memory SQLite-URL krijgt automatisch een
    StaticPool zodat alle verbindingen dezelfde database delen (anders is elke connectie leeg)."""
    global _engine
    # Normaliseer een kale Postgres-URL naar de async-driver. Zo is de connection-string die de
    # CloudNativePG-operator genereert (`postgresql://…`) rechtstreeks bruikbaar als DATABASE_URL.
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    elif url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    is_sqlite_mem = url.startswith("sqlite") and (":memory:" in url or url.endswith("://"))
    if is_sqlite_mem:
        kwargs.setdefault("poolclass", StaticPool)
        kwargs.setdefault("connect_args", {"check_same_thread": False})
    elif not url.startswith("sqlite"):
        kwargs.setdefault("pool_pre_ping", True)
    _engine = create_async_engine(url, **kwargs)
    event.listen(_engine.sync_engine, "commit", _na_commit)
    event.listen(_engine.sync_engine, "rollback", _na_rollback)
    return _engine


# --- Na de commit -----------------------------------------------------------------------------
# Een schrijfpad noteert op de verbinding wat er na de commit moet gebeuren (`noteer_na_commit`); een
# geregistreerde haak (`na_commit_haak`) krijgt het na de commit, een rollback gooit het weg. Zo hoeft
# niet elk schrijfpad zelf aan de projectie te denken (fase F3: elke audited werkgebiedmutatie). Het
# `commit`-event valt vóór de COMMIT op de database: een haak plant dus alleen werk in, en dat werk
# wacht met een leesslot tot de transactie echt klaar is (`begrip_projectie.projecteer`).
_NA_COMMIT = "wa_na_commit"
_haken: dict[str, Callable[[set], None]] = {}


def na_commit_haak(sleutel: str, haak: Callable[[set], None]) -> None:
    _haken[sleutel] = haak


def noteer_na_commit(conn, sleutel: str, waarde: str) -> None:
    """`conn` is een (Async)Connection; de notitie hangt aan de onderliggende DBAPI-verbinding."""
    sync = getattr(conn, "sync_connection", None) or conn
    sync.info.setdefault(_NA_COMMIT, {}).setdefault(sleutel, set()).add(waarde)


_COMMITS = 0


def commits() -> int:
    """Hoeveel commits dit proces heeft gezien: wie iets leest dat na een schrijfactie vers moet zijn, kan daaraan zien
    of er sinds een eerdere lezing iets is vastgelegd (`graaf.graaf_json`)."""
    return _COMMITS


def _na_commit(conn) -> None:
    global _COMMITS
    _COMMITS += 1
    for sleutel, waarden in (conn.info.pop(_NA_COMMIT, None) or {}).items():
        haak = _haken.get(sleutel)
        if haak is not None:
            try:
                haak(waarden)
            except Exception:  # noqa: BLE001 – een haak mag een commit nooit laten falen
                logging.getLogger(__name__).warning("na_commit_haak_mislukt", extra={"sleutel": sleutel})


def _na_rollback(conn) -> None:
    conn.info.pop(_NA_COMMIT, None)


def get_engine() -> AsyncEngine:
    if _engine is None:
        raise RuntimeError("DB-engine niet geïnitialiseerd (roep db.init_engine aan in de lifespan).")
    return _engine


async def dispose_engine() -> None:
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None


async def create_all() -> None:
    """Maak de tabellen aan (idempotent; er is geen migratietool).
    Idempotent: alleen ONTBREKENDE tabellen worden aangemaakt."""
    async with get_engine().begin() as conn:
        await conn.run_sync(metadata.create_all)


def _ontbrekende_kolommen(sync_conn, tabel: Table) -> list[Column]:
    """Kolommen die in de definitie staan maar (nog) niet in de DB. Lege lijst als de tabel ontbreekt
    (die maakt `create_all` compleet aan)."""
    insp = sa_inspect(sync_conn)
    if not insp.has_table(tabel.name):
        return []
    bestaand = {c["name"] for c in insp.get_columns(tabel.name)}
    return [col for col in tabel.columns if col.name not in bestaand]


async def bouw_schema() -> None:
    """Het schema bij de start: tabellen maken en bijwerken, per database één replica tegelijk.

    Zonder slot botsen twee gelijktijdige starts op dezelfde `CREATE TABLE` of `ADD COLUMN`. Een tweede replica
    wacht hier en vindt daarna niets meer te doen. Eén transactie, want een advisory lock tot het einde daarvan
    hoeft niemand los te laten, ook niet bij een crash."""
    async with get_engine().begin() as conn:
        if conn.dialect.name == "postgresql":
            await conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('wetsanalyse-schema'))"))
        await conn.run_sync(metadata.create_all)
        await _reconcile_in(conn)
        await wis_regels_v1(conn)


async def wis_regels_v1(conn) -> int:
    """Wist de afleidingsregels van vóór ADR-021 (§8), met hun revisies en dragers: op Azure stond alleen proefdata. Een
    regel van v1 herken je aan de invoerlijst (`invoer`) die elke v1-inhoud draagt en v2 niet kent. Idempotent: daarna is
    er niets meer te wissen, dus elke start daarna leest alleen de id's en de inhoud."""
    oud = [x.id for x in (await conn.execute(select(regels.c.id, regels.c.inhoud))).all() if "invoer" in (x.inhoud or {})]
    for i in range(0, len(oud), 500):
        deel = oud[i:i + 500]
        await conn.execute(delete(regel_dragers).where(regel_dragers.c.regel_id.in_(deel)))
        await conn.execute(delete(regel_revisies).where(regel_revisies.c.regel_id.in_(deel)))
        await conn.execute(delete(regels).where(regels.c.id.in_(deel)))
    return len(oud)


async def reconcile_schema() -> None:
    async with get_engine().begin() as conn:
        await _reconcile_in(conn)


def _nullable_in_db(sync_conn, tabel: str, kolom: str) -> bool:
    return next(c["nullable"] for c in sa_inspect(sync_conn).get_columns(tabel) if c["name"] == kolom)


async def _reconcile_in(conn) -> None:
    """Additieve kolom-migratie: voeg kolommen toe die in de tabeldefinitie staan maar in de DB
    ontbreken. `create_all` maakt alleen ontbrekende *tabellen*; zonder deze stap breekt een `SELECT`
    over een nieuw gedefinieerde kolom op een bestaande productie-tabel. **Alleen toevoegen** – nooit
    droppen of typewijzigen (dus dataverlies uitgesloten). Veilig op SQLite én Postgres; draait in de
    lifespan vóór het serveren."""
    engine = conn.engine
    preparer = engine.dialect.identifier_preparer
    for tabel in metadata.tables.values():
        for col in await conn.run_sync(_ontbrekende_kolommen, tabel):
            coltype = col.type.compile(dialect=engine.dialect)
            ddl = (
                f"ALTER TABLE {preparer.format_table(tabel)} "
                f"ADD COLUMN {preparer.format_column(col)} {coltype}"
            )
            # De server_default hoort mee: zonder DEFAULT krijgen bestaande rijen NULL, en dan
            # klopt niets wat op die kolom filtert. Een partiële index op `<> ''` sluit NULL
            # bijvoorbeeld stil uit (NULL <> '' is NULL, niet TRUE) en beschermt dan niets.
            if col.server_default is not None:
                standaard = col.server_default.arg
                ddl += f" DEFAULT {standaard!r}" if isinstance(standaard, str) else f" DEFAULT {standaard}"
            await conn.execute(text(ddl))
            await _na_kolom(conn, tabel, col)
    # Indexen komen niet uit `create_all` op een bestaande tabel; ze zijn idempotent aan te
    # maken en dat is precies wat een unieke constraint op een bestaande productietabel nodig
    # heeft.
    for tabel in metadata.tables.values():
        for index in tabel.indexes:
            if not index.unique:
                await conn.run_sync(lambda sync_conn, ix=index: ix.create(sync_conn, checkfirst=True))
                continue
            # Een unieke index op een tabel die al dubbelen heeft, faalt. Dat mag de start niet tegenhouden, en een
            # journaal ruimen we niet stil op: de index komt er dan niet, met een waarschuwing, en de toets in de code
            # blijft het werk doen.
            try:
                async with conn.begin_nested():
                    await conn.run_sync(lambda sync_conn, ix=index: ix.create(sync_conn, checkfirst=True))
            except IntegrityError:
                logger.warning("unieke index niet aangemaakt: de tabel heeft dubbelen",
                               extra={"categorie": "technisch", "index": index.name, "tabel": tabel.name})
    # Het budget volgt alleen uit de rol (`budget_rol`). De tweede uitzondering op "alleen toevoegen":
    # de oude kolommen dragen niets meer, en `budget_beleid.tokens` is NOT NULL, dus hij moet weg
    # voordat `ensure_seeded` op een lege tabel een rij zonder die kolom schrijft.
    for tabel_naam, kolom in (("users", "token_budget"), ("budget_beleid", "tokens")):
        if await conn.run_sync(_heeft_kolom, tabel_naam, kolom):
            await conn.execute(text(f"ALTER TABLE {tabel_naam} DROP COLUMN {kolom}"))
    await _wis_oude_zachte_verwijdering(conn)
    await _definities_zonder_slotpunt(conn)
    await _waardebereik_omzetten(conn)
    # Een generiek begrip heeft geen werkgebied (ADR-006). Geen kolom erbij maar de enige uitzondering op "alleen
    # toevoegen": er gaat niets verloren, en SQLite maakt de tabel in de tests vers aan.
    if engine.dialect.name == "postgresql":
        for naam in ("begrippen", "begrip_relaties"):
            # Alleen als het nog moet: ook een ALTER zonder effect neemt een exclusief tabelslot.
            if not await conn.run_sync(_nullable_in_db, naam, "werkgebied_id"):
                await conn.execute(text(f"ALTER TABLE {naam} ALTER COLUMN werkgebied_id DROP NOT NULL"))
    # Het besluit *later* bestaat niet meer (sinds spoor J kies je per deelvraag): een oude rij is een voorstel.
    # Idempotent; daarna kent de code de waarde niet meer.
    if await conn.run_sync(lambda c: sa_inspect(c).has_table("bron_kandidaten")):
        await conn.execute(text("UPDATE bron_kandidaten SET status = 'voorgesteld', besloten_door = NULL, "
                                "besloten_op = NULL WHERE status = 'later'"))
    if await conn.run_sync(lambda c: sa_inspect(c).has_table("bron_kandidaat_deelvragen")):
        await conn.execute(text("DELETE FROM bron_kandidaat_deelvragen WHERE status = 'later'"))


async def _wis_oude_zachte_verwijdering(conn) -> None:
    """De derde uitzondering op "alleen toevoegen": `werkgebieden.gearchiveerd` en `begrippen.verwijderd`. Sinds
    verwijderen echt wissen is, schrijft niemand ze nog. Een rij die er nog mee gemarkeerd is, verborg de code tot nu;
    zonder de kolom zou ze terugkomen. Dus eerst die rijen wissen zoals verwijderen dat nu doet (met alles wat eraan
    hangt; de audit blijft), dan de kolom weg. Idempotent: zonder de kolom gebeurt er niets."""
    from . import begrip_store, werkgebied_store  # die lezen deze module zelf; dus hier, niet bovenaan

    if await conn.run_sync(_heeft_kolom, "werkgebieden", "gearchiveerd"):
        for (wid,) in (await conn.execute(text("SELECT id FROM werkgebieden WHERE gearchiveerd IS NOT NULL"))).all():
            await werkgebied_store.wis(conn, wid)
        await conn.execute(text("ALTER TABLE werkgebieden DROP COLUMN gearchiveerd"))
    if await conn.run_sync(_heeft_kolom, "begrippen", "verwijderd"):
        ids = list((await conn.execute(text("SELECT id FROM begrippen WHERE verwijderd IS NOT NULL"))).scalars())
        if ids:
            await begrip_store.wis_begrippen(conn, ids)
        await conn.execute(text("ALTER TABLE begrippen DROP COLUMN verwijderd"))


async def _definities_zonder_slotpunt(conn) -> None:
    """Een definitie eindigt zonder punt (skill `references/begrippen.md`; besluit gebruiker 9 dec 2026). Sinds de api
    de punt bij elke schrijfactie weghaalt, haalt de start hem eenmalig weg bij wat er al stond: een typografische
    correctie, dus geen revisie en geen nieuwe accordering. De oude revisiekopieën blijven zoals ze waren. Idempotent."""
    from . import begrip_store  # die leest deze module zelf; dus hier, niet bovenaan

    if not await conn.run_sync(lambda c: sa_inspect(c).has_table("begrippen")):
        return
    b = begrippen
    for r in (await conn.execute(select(b.c.id, b.c.inhoud))).all():
        oud = r.inhoud or {}
        nieuw = begrip_store.met_definitie_zonder_punt(oud)
        if nieuw is not oud:
            await conn.execute(update(b).where(b.c.id == r.id).values(inhoud=nieuw))


async def _waardebereik_omzetten(conn) -> None:
    """Het waardebereik in de vorm van nu (besluit gebruiker 18 dec 2026): `ja_nee` heet `waar_onwaar`, en wat niet bij
    de soort past valt weg (`waardebereik.omgezet`). De code leest daarna alleen de nieuwe vorm, dus dit geldt voor alles
    wat een waardebereik draagt: de begrippen, hun revisiekopieën en de voorstellen van Lex voor een waardebereik. Een
    correctie van de vorm, dus geen revisie en geen nieuwe accordering; de projectie volgt vanzelf (`begrip_projectie`
    vergelijkt een hash over de inhoud). Idempotent."""
    from .waardebereik import omgezet

    def _inhoud(oud: dict | None) -> dict | None:
        """De inhoud met het omgezette waardebereik, of None als er niets verandert."""
        if not isinstance(oud, dict) or "waardebereik" not in oud:
            return None
        wb = omgezet(oud["waardebereik"])
        if wb is oud["waardebereik"]:
            return None
        nieuw = {k: v for k, v in oud.items() if k != "waardebereik"}
        return nieuw if wb is None else {**nieuw, "waardebereik": wb}

    for tabel, sleutels, kolom in ((begrippen, ("id",), "inhoud"), (begrip_revisies, ("begrip_id", "revisie"), "inhoud"),
                                   (begrip_voorstellen, ("id",), "waarde")):
        if not await conn.run_sync(lambda c, n=tabel.name: sa_inspect(c).has_table(n)):
            continue
        cols = [tabel.c[k] for k in sleutels]
        for r in (await conn.execute(select(*cols, tabel.c[kolom]))).all():
            if (nieuw := _inhoud(r[-1])) is not None:
                waar = and_(*(c == r[i] for i, c in enumerate(cols)))
                await conn.execute(update(tabel).where(waar).values({kolom: nieuw}))


def _heeft_kolom(sync_conn, tabel: str, kolom: str) -> bool:
    inspector = sa_inspect(sync_conn)
    return inspector.has_table(tabel) and kolom in {c["name"] for c in inspector.get_columns(tabel)}


async def _na_kolom(conn, tabel, col) -> None:
    """Vul een net toegevoegde kolom waar de waarde al ergens anders stond.

    `run_id` leefde in de JSON-kolom `inhoud`. Zonder deze backfill zou de unieke index alleen
    nieuwe rijen beschermen, en zouden bestaande dubbelen onopgemerkt blijven bestaan.
    """
    if tabel.name == "werkgebieden" and col.name == "praktijkvoorbeelden":
        await _praktijkvoorbeelden_uit_veld(conn)
        return
    if tabel.name != "gesprek_berichten" or col.name != "run_id":
        return
    dialect = conn.engine.dialect.name
    if dialect == "postgresql":
        haal = "COALESCE(inhoud->>'run_id', '')"
    else:  # sqlite
        haal = "COALESCE(json_extract(inhoud, '$.run_id'), '')"
    # Bestaande rijen hebben NULL (de DEFAULT geldt alleen voor nieuwe rijen op sommige versies);
    # allebei de gevallen meenemen.
    await conn.execute(text(
        f"UPDATE gesprek_berichten SET run_id = {haal} WHERE run_id IS NULL OR run_id = ''"))  # noqa: S608 – `haal` is een vaste expressie per dialect, geen invoer


async def _praktijkvoorbeelden_uit_veld(conn) -> None:
    """G7: het oude veld `praktijkvoorbeeld` wordt de eerste rij van de lijst. Idempotent: alleen een lege lijst."""
    t = werkgebieden
    rows = (await conn.execute(select(t.c.id, t.c.praktijkvoorbeeld, t.c.praktijkvoorbeelden))).all()
    for r in rows:
        if (r.praktijkvoorbeeld or "").strip() and not r.praktijkvoorbeelden:
            await conn.execute(update(t).where(t.c.id == r.id).values(
                praktijkvoorbeelden=[{"id": nieuw_voorbeeld_id(), "tekst": r.praktijkvoorbeeld}]))


def nieuw_voorbeeld_id() -> str:
    """Het id van een praktijkvoorbeeld: kort, want een scenario verwijst ernaar."""
    return "pv-" + uuid.uuid4().hex[:10]


@overload
def aware(dt: datetime) -> datetime: ...
@overload
def aware(dt: None) -> None: ...
def aware(dt: datetime | None) -> datetime | None:
    """Normaliseer een uit de DB gelezen datetime naar UTC-aware. SQLite geeft naïeve datetimes
    terug (geen tz-opslag); Postgres geeft al aware terug. Zo serialiseert .isoformat() altijd met
    offset en leest de browser de tijd niet als lokale tijd."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
