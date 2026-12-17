#!/usr/bin/env python3
"""Genereer een Bicep-parameterbestand en rol de Wetsanalyse-stack uit op Azure.

Gebruik:
    python3 deploy/azure/gen-deploy.py "<azure-ai-key>" \\
        --llm-api-base https://<resource>.services.ai.azure.com \\
        --license-file /pad/naar/graphdb.license \\
        [--resource-group rg-wetsanalyse] [--location westeurope] \\
        [--what-if | --run]

Drie modi:
    (geen vlag)   genereer params.json en print het az-commando – verandert niets
    --what-if     laat Azure tonen wat de deployment zou wijzigen – maakt niets aan
    --run         voer de deployment daadwerkelijk uit

Vereisten:
    - az (Azure CLI) geïnstalleerd en ingelogd: az login
    - Resource group bestaat: az group create -n rg-wetsanalyse -l westeurope

LET OP: elke run genereert VERSE tokens en wachtwoorden. Op een draaiende omgeving betekent
opnieuw deployen dus dat sessies vervallen en de admin-tokens wijzigen. Voor een omgeving die je
aan- en uitzet is dat juist wenselijk; wil je ze stabiel houden, zet dan de `WA_*`-variabelen: die
neemt het script over (zie `_secret`). `--params-file` kiest alleen waar het gegenereerde bestand
komt: het wordt elke run overschreven en na `--run` of `--what-if` weggehaald.
"""
import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

# De padcontrole is één bestand voor de hele repo (`packages/bronmodel/bronmodel/padcontrole.py`, alleen stdlib). Dit
# script draait zonder geïnstalleerd pakket, dus het laadt dat bestand uit de checkout. Achteraan op het pad, zodat het
# niets van de standaardbibliotheek overschaduwt.
sys.path.append(str(Path(__file__).resolve().parents[2] / "packages" / "bronmodel" / "bronmodel"))
from padcontrole import OnveiligPad, veilig_argument, veilig_pad  # noqa: E402

TEMPLATE = Path(__file__).parent / "main.bicep"
DEFAULT_PARAMS = Path(__file__).parent / "params.json"

#: Een Azure-naam (resource group, app, regio): begint met een letter of cijfer, dus nooit als optie van `az` te lezen.
_AZURE_NAAM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._()-]{0,89}")


def azure_naam(waarde: str) -> str:
    """Argparse-type: alleen een geldige Azure-naam gaat het `az`-commando in (SonarQube S8705)."""
    if not _AZURE_NAAM.fullmatch(waarde):
        raise argparse.ArgumentTypeError(f"geen geldige Azure-naam: {waarde!r}")
    return waarde


def _secret(env: str, maak):
    """Neem het secret uit de omgeving over, of genereer een verse als het er niet is.

    Dit is wat een infra-deploy op een DRAAIENDE omgeving ongevaarlijk maakt. Zonder deze
    overname kreeg elke deploy verse waarden, en dat is niet alleen "opnieuw inloggen":
    `WA_LLM_CONFIG_SECRET` is de Fernet-sleutel waarmee de api de API-keys van modelprofielen én de
    2FA-secrets van gebruikers versleutelt. Roteert die, dan is dat versleutelde materiaal
    onherstelbaar onleesbaar.

    Bewust via de OMGEVING en niet via een `--vlag`: argumenten staan in de process list van de
    machine waar dit draait. Voor een verse straat blijft de env-var leeg en genereren we gewoon,
    zoals altijd.
    """
    return os.environ.get(env) or maak()


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("azure_ai_key", nargs="?", default=os.environ.get("AZURE_AI_KEY"),
                   help="Azure AI Foundry API-key (of via AZURE_AI_KEY env-variabele)")
    p.add_argument("--llm-api-base", required=True,
                   help="Azure AI Foundry base-URL (bijv. https://<resource>.services.ai.azure.com)")
    p.add_argument("--llm-model", default="claude-sonnet-4-6")
    p.add_argument("--license-file", default=os.environ.get("GRAPHDB_LICENSE_FILE"),
                   help="Pad naar graphdb.license. Zonder licentie komt de graaf read-only op en "
                        "faalt de import-job – GraphDB 11 staat schrijven alleen met licentie toe.")
    p.add_argument("--resource-group", default="rg-wetsanalyse", type=azure_naam)
    p.add_argument("--location", default="westeurope", type=azure_naam)
    p.add_argument("--app-name", default="wetsanalyse", type=azure_naam)
    p.add_argument("--db-server-name", default=None)
    # Image-refs. Meegeven houdt een infra-deploy IMAGE-NEUTRAAL: zonder deze vlaggen vallen de
    # bicep-defaults (`:latest`) terug op hun plek en zet een infra-deploy de digest-pins van de
    # publish-workflows overboord. Infra en image horen losse assen te zijn.
    # Per straat verschillend: acceptatie mag koud en kort bewaren, productie niet.
    p.add_argument("--backup-retention-days", type=int, default=None)
    p.add_argument("--min-replicas-apps", type=int, default=None)
    p.add_argument("--min-replicas-api", type=int, default=None)
    p.add_argument("--api-cpu", choices=("0.5", "1.0", "2.0"), default=None)
    # `default=None` en niet de gewone store_true-default (False): de lus hieronder stuurt alleen
    # mee wat niet None is, zodat een weggelaten vlag de bicep-default laat staan. Met False zou de
    # parameter áltijd meegaan en zou de bicep-default nooit gelden.
    p.add_argument("--api-extern", action="store_true", default=None,
                   help="Api-ingress publiek maken (alleen acceptatie; zie main.bicep:apiExtern).")
    p.add_argument("--api-token-login", action="store_true", default=None,
                   help="Inloggen met een accounttoken toestaan (alleen acceptatie; zie "
                        "main.bicep:apiTokenLogin).")
    p.add_argument("--connectoren", default=None,
                   help="De bronconnectors die de straat aanbiedt, komma-gescheiden bij naam uit bronmodel.connectors "
                        "(zie main.bicep:connectoren). Weglaten laat de bicep-default (geen).")
    p.add_argument("--relatie-voorstellen", action="store_true", default=None,
                   help="De annotatieketen relaties laten voorstellen (proefvlag, alleen acceptatie; zie "
                        "main.bicep:relatieVoorstellen).")
    p.add_argument("--contenttoets", action="store_true", default=None,
                   help="De contenttoets van graph-qa aanzetten (proefvlag, alleen acceptatie; zie main.bicep:contenttoets).")
    p.add_argument("--ankerstap", action="store_true", default=None,
                   help="De ankerstap van graph-qa aanzetten (proefvlag, alleen acceptatie; zie main.bicep:ankerstap).")
    p.add_argument("--skill-regels", action="store_true", default=None,
                   help="De regels uit methode-skills meenemen in de ketens (proefvlag, alleen acceptatie; zie "
                        "main.bicep:skillRegels).")
    p.add_argument("--werkplaats", action="store_true", default=None,
                   help="De werkplaats van de api aanzetten (ADR-016 deel B; alleen acceptatie; zie main.bicep:werkplaats).")
    p.add_argument("--documenten", action="store_true", default=None,
                   help="Eigen documenten in de api aanzetten (ADR-019; proefvlag, alleen acceptatie; zie "
                        "main.bicep:documenten).")
    p.add_argument("--virusscan", action="store_true", default=None,
                   help="De virusscan van eigen documenten uitrollen: clamd als interne app (ADR-019 fase 4, 4b; alleen "
                        "acceptatie; zie main.bicep:virusscan).")
    p.add_argument("--graphdb-proxy-extern", action="store_true", default=None,
                   help="De externe GraphDB-MCP-proxy uitrollen (alleen acceptatie; zie "
                        "main.bicep:graphdbProxyExtern). Vereist WA_GRAPHDB_PROXY_TOKEN.")
    p.add_argument("--api-image", default=None)
    p.add_argument("--frontend-image", default=None)
    p.add_argument("--graph-qa-image", default=None)
    p.add_argument("--bwb-import-image", default=None)
    p.add_argument("--params-file", default=str(DEFAULT_PARAMS))
    p.add_argument("--what-if", action="store_true",
                   help="Toon wat de deployment zou wijzigen; maak niets aan.")
    p.add_argument("--run", action="store_true",
                   help="Voer de deployment direct uit na het genereren van de params")
    args = p.parse_args()

    if not args.azure_ai_key:
        p.error("azure_ai_key is vereist – geef het als argument of zet AZURE_AI_KEY in de omgeving.")
    if args.what_if and args.run:
        p.error("--what-if en --run sluiten elkaar uit.")

    licentie_b64 = ""
    if args.license_file:
        try:
            lic = veilig_pad(args.license_file)
        except OnveiligPad as exc:
            p.error(str(exc))
        if not lic.is_file():
            p.error(f"licentiebestand niet gevonden: {lic}")
        licentie_b64 = base64.b64encode(lic.read_bytes()).decode()
    else:
        print("! Geen --license-file: de graaf komt read-only op en de import-job zal falen.",
              file=sys.stderr)

    tok_frontend = _secret("WA_API_TOKEN", lambda: secrets.token_hex(24))
    tok_admin = _secret("WA_ADMIN_TOKEN", lambda: secrets.token_hex(24))
    tok_qa = _secret("WA_QA_API_TOKEN", lambda: secrets.token_hex(24))   # frontend ↔ graph-qa
    # graph-qa ↔ api: een EIGEN client-token, niet dat van de frontend. De api doet per-client
    # bearer-auth, dus een eigen token laat het auditspoor zien wie er schreef – en intrekken raakt
    # dan alleen de agent. Zonder dit kan graph-qa de uitkomst van een beurt niet vastleggen; zie
    # `legt_zelf_vast` in tools/graph-qa/agent/config.py.
    tok_qa_api = _secret("WA_GRAPH_QA_API_TOKEN", lambda: secrets.token_hex(24))
    # graph-qa eist fail-closed een GRAPHDB_TOKEN (require_graph). Binnen deze omgeving is de graaf
    # alleen intern bereikbaar en draait GraphDB zonder eigen security, dus dit token is daar geen
    # slot – het wordt wel meegestuurd. Zelf genereren is beter dan het token van de zelfgehoste opzet hierheen kopiëren.
    tok_graphdb = _secret("WA_GRAPHDB_TOKEN", lambda: secrets.token_hex(24))
    # Het token voor de EXTERNE MCP-proxy wordt bewust NIET gegenereerd. Anders dan de tokens
    # hierboven moet een mens deze waarde kennen – hij gaat in de MCP-configuratie van een
    # werkstation – en een GitHub-secret kun je niet teruglezen. Dus: zelf zetten, of geen proxy.
    tok_graphdb_proxy = os.environ.get("WA_GRAPHDB_PROXY_TOKEN", "")
    if args.graphdb_proxy_extern and not tok_graphdb_proxy:
        p.error("--graphdb-proxy-extern vereist WA_GRAPHDB_PROXY_TOKEN in de omgeving; "
                "zonder token zou de proxy stil worden overgeslagen en denk je dat hij draait.")
    db_pass = _secret("WA_DB_ADMIN_PASSWORD", lambda: secrets.token_hex(24))
    fernet = _secret("WA_LLM_CONFIG_SECRET",
                     lambda: base64.urlsafe_b64encode(os.urandom(32)).decode())
    auth = _secret("WA_AUTH_SECRET", lambda: base64.b64encode(os.urandom(32)).decode())
    db_server = args.db_server_name or f"{args.app_name}-db"

    params: dict = {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
        "contentVersion": "1.0.0.0",  # NOSONAR: ARM-veld contentVersion, geen IP-adres
        "parameters": {
            "location": {"value": args.location},
            "appName": {"value": args.app_name},
            "dbServerName": {"value": db_server},
            "llmModel": {"value": args.llm_model},
            "llmApiBase": {"value": args.llm_api_base},
            "llmApiKey": {"value": args.azure_ai_key},
            "llmConfigSecret": {"value": fernet},
            "apiTokens": {"value": f"frontend:{tok_frontend},graph-qa:{tok_qa_api}"},
            "adminTokens": {"value": f"admin:{tok_admin}"},
            "authSecret": {"value": auth},
            "frontendApiToken": {"value": tok_frontend},
            "frontendAdminToken": {"value": tok_admin},
            "dbAdminPassword": {"value": db_pass},
            "graphdbToken": {"value": tok_graphdb},
            "graphdbProxyToken": {"value": tok_graphdb_proxy},
            "qaApiToken": {"value": tok_qa},
            "graphQaApiToken": {"value": tok_qa_api},
            "graphdbLicenseBase64": {"value": licentie_b64},
        },
    }

    # Alleen meesturen wat is opgegeven; een ontbrekende vlag laat de bicep-default staan.
    for vlag, param in (
        (args.backup_retention_days, "backupRetentionDays"),
        (args.min_replicas_apps, "minReplicasApps"),
        (args.min_replicas_api, "minReplicasApi"),
        (args.api_cpu, "apiCpu"),
        (args.api_extern, "apiExtern"),
        (args.api_token_login, "apiTokenLogin"),
        (None if args.connectoren is None else [n.strip() for n in args.connectoren.split(",") if n.strip()],
         "connectoren"),
        (args.relatie_voorstellen, "relatieVoorstellen"),
        (args.contenttoets, "contenttoets"),
        (args.ankerstap, "ankerstap"),
        (args.skill_regels, "skillRegels"),
        (args.werkplaats, "werkplaats"),
        (args.documenten, "documenten"),
        (args.virusscan, "virusscan"),
        (args.graphdb_proxy_extern, "graphdbProxyExtern"),
        (args.api_image, "apiImage"),
        (args.frontend_image, "frontendImage"),
        (args.graph_qa_image, "graphQaImage"),
        (args.bwb_import_image, "bwbImportImage"),
    ):
        # Expliciet tegen None vergelijken: `if vlag:` zou 0 wegfilteren, en 0 is voor
        # `minReplicasApps` juist een geldige (en de meest gebruikte) waarde.
        if vlag is not None:
            params["parameters"][param] = {"value": vlag}

    try:
        params_path = veilig_pad(args.params_file)
        resource_group = veilig_argument(args.resource_group)
        app_name = veilig_argument(args.app_name)
    except OnveiligPad as exc:
        p.error(str(exc))
    params_path.write_text(json.dumps(params, indent=2, ensure_ascii=False), encoding="utf-8")
    params_path.chmod(0o600)
    print(f"✓ Parameterbestand: {params_path}", file=sys.stderr)
    print("  LET OP: bevat geheimen – verwijder na gebruik.", file=sys.stderr)

    verb = "what-if" if args.what_if else "create"
    cmd = [
        "az", "deployment", "group", verb,
        "--resource-group", resource_group,
        "--template-file", str(TEMPLATE),
        "--parameters", f"@{params_path}",
        "--name", f"{app_name}-infra",
    ]
    if not args.what_if:
        cmd += ["--output", "json"]

    print(f"\nCommando:\n  {' '.join(cmd)}\n", file=sys.stderr)

    if not (args.run or args.what_if):
        print("Voer het commando hierboven uit, of herstart met --what-if of --run.", file=sys.stderr)
        print(f"Verwijder daarna: rm {params_path}", file=sys.stderr)
        return

    if args.what_if:
        print("→ what-if: Azure toont de voorgenomen wijzigingen; er wordt niets aangemaakt.",
              file=sys.stderr)
    else:
        print("→ Deployment gestart (10–15 minuten; PostgreSQL is de trage stap)…", file=sys.stderr)

    result = subprocess.run(cmd)  # noqa: S603 – vaste az-aanroep als lijst, zonder shell; de argumenten komen van de eigen CLI
    params_path.unlink(missing_ok=True)
    print(f"\n✓ {params_path} verwijderd.", file=sys.stderr)

    if result.returncode != 0:
        print("✗ Mislukt – zie de fout hierboven.", file=sys.stderr)
        sys.exit(result.returncode)

    if args.run:
        print("\n✓ Deployment voltooid. Twee stappen om de omgeving bruikbaar te maken:", file=sys.stderr)
        print(f"  1. Vul de graaf:  az containerapp job start -n {args.app_name}-bwb-import "
              f"-g {args.resource_group}", file=sys.stderr)
        print("  2. Maak de eerste beheerder aan op <frontendUrl>/setup", file=sys.stderr)


if __name__ == "__main__":
    main()
