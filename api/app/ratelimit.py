"""Lichtgewicht misbruik-/kostenbeheersing – in-process, geen extra dependency.

- Per-client sliding-window rate limit op de muterende endpoints (een FastAPI-dependency).
- `QuotaExceeded` voor beleidsgrenzen die dieper in de engine worden afgedwongen
  (max gelijktijdige analyses, token-budget).

Per proces (in-process): elke uvicorn-worker heeft zijn eigen tellers, en bij >1 replica elke
replica ook. De remmen tegen raden (login, 2FA/wachtwoord, registratie) delen hun grens daarom door
het aantal workers (`WEB_CONCURRENCY`, zie `_per_worker`), zodat één replica samen niet meer
pogingen toelaat dan de knop zegt. Over replica's heen schaalt de grens nog mee. De engine-grenzen
(max-active-jobs, token-budget) zijn wél DB-/provenance-gebaseerd en daarmee accuraat over
replica's heen.
"""

from __future__ import annotations

import logging
import math
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status

from .auth import require_admin, require_client
from .config import get_settings

logger = logging.getLogger(__name__)

_hits: dict[str, deque[float]] = defaultdict(deque)

# Harde cap op het aantal bijgehouden sleutels. De login-route voedt de teller met
# aanvaller-gekozen userids; zonder cap groeit _hits onbegrensd (memory-DoS). Bij het
# bereiken van de cap worden eerst alle verlopen sleutels geveegd; blijft hij vol, dan
# weigeren we nieuwe sleutels (fail-closed: een aanvaller kan de limiter niet omzeilen
# door 'm vol te pompen – bestaande, legitieme sleutels blijven gewoon werken).
_MAX_KEYS = 10_000


def _sweep(now: float, window_s: float) -> None:
    """Verwijder sleutels waarvan alle hits buiten het venster liggen."""
    for key in [k for k, dq in _hits.items() if not dq or dq[0] <= now - window_s]:
        dq = _hits[key]
        while dq and dq[0] <= now - window_s:
            dq.popleft()
        if not dq:
            del _hits[key]


def _ruimte(key: str, max_requests: int, window_s: float, now: float) -> bool:
    """Is er op `key` nog ruimte voor één hit? Telt zelf niets, en maakt geen sleutel aan."""
    if key not in _hits:
        if len(_hits) >= _MAX_KEYS:
            _sweep(now, window_s)
        return len(_hits) < _MAX_KEYS
    dq = _hits[key]
    while dq and dq[0] <= now - window_s:
        dq.popleft()
    return len(dq) < max_requests


def _allow(key: str, max_requests: int, window_s: float) -> bool:
    now = time.monotonic()
    if not _ruimte(key, max_requests, window_s, now):
        return False
    _hits[key].append(now)
    return True


def _workers() -> int:
    """Het aantal uvicorn-workers in deze container (`WEB_CONCURRENCY`, zoals uvicorn hem leest); minimaal 1."""
    try:
        return max(1, int(os.environ.get("WEB_CONCURRENCY", "1")))
    except ValueError:
        return 1


def _per_worker(grens: int) -> int:
    """De grens die één worker mag toelaten, zodat alle workers van een replica samen op `grens` uitkomen.

    Elke worker telt in zijn eigen geheugen; zonder deling mocht een aanvaller met 2 of 4 workers
    (`apiMaat` in de bicep) 2–4× zoveel pogingen doen (codereview I2, dec 2026). Naar boven afgerond en
    minimaal 1, zodat een rem nooit dichtzit: de som komt hoogstens `workers - 1` boven de grens uit."""
    return max(1, math.ceil(grens / _workers()))


def reset() -> None:
    """Wis de telstaat (voor tests)."""
    _hits.clear()


def rate_limited_client(client_id: str = Depends(require_client)) -> str:
    """Als require_client, maar met per-client rate limit op muterende endpoints."""
    s = get_settings()
    if s.rate_limit_max > 0 and not _allow(client_id, s.rate_limit_max, s.rate_limit_window_s):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Te veel verzoeken; probeer later opnieuw.",
            headers={"Retry-After": str(int(s.rate_limit_window_s))},
        )
    return client_id


# De login-rem telt **missers**, niet pogingen, op de sleutel (client-IP, userid). Telde hij elke poging per
# userid, dan kon wie de userid van een ander kent die persoon buitensluiten door fout in te loggen; met het IP in
# de sleutel remmen de missers van een aanvaller alleen zijn eigen pogingen, en een geslaagde login telt niet mee.
# Het IP komt van de BFF (`vertrouwd_client_ip` in `routers/auth.py`); zonder vertrouwd IP valt de sleutel terug op
# de userid alleen.
#
# Daarnaast een teller per client-IP over alle userids heen, op een veelvoud van de limiet per sleutel: een
# password-spray vanaf één adres raakt dat plafond, legitiem verkeer niet. Bewust géén globale teller die weigert:
# die liet iedereen buitensluiten met een paar honderd foute pogingen per minuut (review api, 28 nov 2026). Een spray
# over veel adressen remt de proxy/WAF; hier wordt het globale aantal missers alleen gelogd. In-process: elke worker
# telt apart, dus de grenzen zijn gedeeld door het aantal workers (`_per_worker`); per replica, dus defense-in-depth.
_LOGIN_GLOBAL_FACTOR = 20
_LOGIN_GLOBAAL = "login:__global__"
_LOGIN_IP = "login-ip:"
_LOGIN_PREFIXEN = ("login:", _LOGIN_IP)


@dataclass(frozen=True)
class Inlogpoging:
    """Een poging die de rem doorliet. Ze telt voorlopig als misser; `login_telt_niet` neemt dat terug.

    Eerst tellen en bij succes terugnemen, in plaats van pas na de controle tellen: anders komen gelijktijdige
    pogingen allemaal langs de rem voordat er één geteld is."""

    sleutels: tuple[tuple[str, float], ...] = ()


def _login_sleutel(userid: str, client_ip: str | None) -> str:
    return f"login:{client_ip or '-'}|{userid.strip().lower()}"


def _login_ruimte(now: float, window_s: float) -> None:
    """Een volle tabel mag de login niet dichtzetten (dat deed eerst de globale teller): eerst vegen, en blijft hij vol,
    dan wijken de oudste login-sleutels. Wie de tabel vult, verliest zo zijn eigen oude tellingen, niet de toegang van
    een ander."""
    if len(_hits) < _MAX_KEYS:
        return
    _sweep(now, window_s)
    for key in [k for k in _hits if k.startswith(_LOGIN_PREFIXEN)]:
        if len(_hits) < _MAX_KEYS:
            break
        del _hits[key]


def login_allowed(userid: str, client_ip: str | None = None) -> Inlogpoging | None:
    """Brute-force-rem op de login-verificatie: per (client-IP, userid) ÉN, met een vertrouwd IP, per client-IP over
    alle userids, beide op missers. Geeft de poging terug, of None als de rem dicht is (dan telt er niets). Hergebruikt
    de muterende-rate-knoppen (`WETSANALYSE_RATE_LIMIT_MAX`/`_WINDOW`); 0 = uit. In-process (per replica)."""
    s = get_settings()
    if s.rate_limit_max <= 0:
        return Inlogpoging()
    now = time.monotonic()
    grenzen = [(_login_sleutel(userid, client_ip), _per_worker(s.rate_limit_max))]
    if client_ip:
        grenzen.append((_LOGIN_IP + client_ip, _per_worker(s.rate_limit_max * _LOGIN_GLOBAL_FACTOR)))
    _login_ruimte(now, s.rate_limit_window_s)
    # Eerst alle toetsen, dan pas tellen: een poging die op de ene grens strandt, telt ook op de andere niet.
    if not all(_ruimte(sleutel, grens, s.rate_limit_window_s, now) for sleutel, grens in grenzen):
        return None
    for sleutel, _ in grenzen:
        _hits[sleutel].append(now)
    # Alleen een signaal: het globale aantal voorlopige missers, zonder te weigeren.
    globaal = _hits[_LOGIN_GLOBAAL]
    while globaal and globaal[0] <= now - s.rate_limit_window_s:
        globaal.popleft()
    globaal.append(now)
    if len(globaal) == s.rate_limit_max * _LOGIN_GLOBAL_FACTOR:
        logger.warning("inlogrem: veel missers over alle sleutels", extra={
            "categorie": "security", "actie": "inlogrem_globaal", "aantal": len(globaal)})
    grenzen.append((_LOGIN_GLOBAAL, 0))
    return Inlogpoging(tuple((sleutel, now) for sleutel, _ in grenzen))


def login_telt_niet(poging: Inlogpoging) -> None:
    """Neem de voorlopige telling van een poging terug die geen misser was: alleen missers remmen."""
    for sleutel, moment in poging.sleutels:
        dq = _hits.get(sleutel)
        if dq is None:
            continue
        try:
            dq.remove(moment)
        except ValueError:
            pass  # al buiten het venster geveegd
        if not dq:
            del _hits[sleutel]


def sensitive_allowed(userid: str) -> bool:
    """Brute-force-rem op de gevoelige, geauthenticeerde self-service-endpoints (2FA aan/uit,
    wachtwoord wijzigen) – gelijkgetrokken met `/verify`. Zonder deze rem zou een gekaapte sessie
    onbeperkt TOTP-codes of het huidige wachtwoord kunnen raden. Per-userid; hergebruikt de
    muterende-rate-knoppen (`WETSANALYSE_RATE_LIMIT_MAX`/`_WINDOW`); 0 = uit. In-process, gedeeld door het aantal
    workers (`_per_worker`)."""
    s = get_settings()
    if s.rate_limit_max <= 0:
        return True
    return _allow(f"sensitive:{userid.strip().lower()}", _per_worker(s.rate_limit_max), s.rate_limit_window_s)


# Zelfregistratie is een publiek (onauth) formulier: krapper dan de login-rem, want een legitieme
# bezoeker vraagt één keer toegang aan. Per e-mailadres tegen herhaald indienen, en een globale
# teller tegen een spervuur van adressen. In-process, gedeeld door het aantal workers – defense-in-depth naast de proxy.
_REGISTRATIE_PER_EMAIL = 3
_REGISTRATIE_GLOBAAL = 30


def registratie_allowed(email: str) -> bool:
    """Rem op het aanvraagformulier: per e-mailadres én globaal. Hergebruikt het venster van de
    muterende-rate-knop (`WETSANALYSE_RATE_LIMIT_WINDOW`); `_MAX = 0` zet de rem uit."""
    s = get_settings()
    if s.rate_limit_max <= 0:
        return True
    per_email = _allow(
        f"registratie:{email.strip().lower()}", _per_worker(_REGISTRATIE_PER_EMAIL), s.rate_limit_window_s
    )
    globaal = _allow("registratie:__global__", _per_worker(_REGISTRATIE_GLOBAAL), s.rate_limit_window_s)
    return per_email and globaal


def rate_limited_admin_test(admin_id: str = Depends(require_admin)) -> str:
    """Als require_admin, maar met een krappe rate limit op de verbindingstest (betaalde LLM-call)."""
    s = get_settings()
    if s.admin_test_rate_max > 0 and not _allow(
        f"admin-test:{admin_id}", s.admin_test_rate_max, s.admin_test_rate_window_s
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Te veel verbindingstests; probeer later opnieuw.",
            headers={"Retry-After": str(int(s.admin_test_rate_window_s))},
        )
    return admin_id
