"""Réduit un rapport ZAP au profil DefectDojo partagé : origines et règles HIGH seulement.

Copie volontaire de ``project``/``validate_minimized`` de nabla-compose
(``scripts/security/zap_report_contract.py``) : le collecteur rejette toute
sortie qui ne serait pas identique à sa propre projection canonique.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

HOSTS = frozenset({"fastapi-sample.albandrieu.com", "fastapi-sample.fastapicloud.dev"})
MAX_ALERTS = 500
MAX_SITES = 20
MAX_RAW_BYTES = 20_000_000  # même budget que zap_access_scan.py pour le rapport brut
MAX_SAFE_BYTES = 1_000_000
RULE_ID = re.compile(r"[0-9]{1,10}")


def decode(raw: bytes) -> dict:
    """Refuse clés dupliquées et constantes NaN/Infinity, comme le collecteur."""

    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate ZAP JSON key")
            value[key] = item
        return value

    def reject_constant(_value):
        raise ValueError("invalid ZAP JSON constant")

    report = json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)
    if not isinstance(report, dict):
        raise ValueError("invalid ZAP envelope")
    return report


def origin(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("invalid ZAP origin")
    hostname = urlsplit(value).hostname
    canonical = f"https://{hostname}"
    if hostname not in HOSTS or value not in {canonical, canonical + "/", canonical + ":443", canonical + ":443/"}:
        raise ValueError("ZAP origin outside allowlist")
    return canonical


def high_rule(alert: object) -> str | None:
    """Identifiant de règle d'une alerte HIGH, None sinon ; types stricts (pas de bool)."""
    if not isinstance(alert, dict):
        raise ValueError("invalid ZAP alert")
    risk = alert.get("riskcode")
    if type(risk) not in (int, str) or str(risk) not in {"0", "1", "2", "3"}:
        raise ValueError("invalid ZAP riskcode")
    if str(risk) != "3":
        return None
    rule = alert.get("pluginid")
    if type(rule) not in (int, str) or not RULE_ID.fullmatch(str(rule)):
        raise ValueError("invalid ZAP rule ID")
    return str(rule)


def project(report: dict) -> dict:
    """Ne recopie jamais URL, instance, preuve, requête/réponse, cookie ni en-tête."""
    sites = report.get("site")
    if not isinstance(sites, list) or not 1 <= len(sites) <= MAX_SITES:
        raise ValueError("missing or oversized ZAP site set")
    by_origin: dict[str, dict] = {}
    count = 0
    for site in sites:
        if not isinstance(site, dict):
            raise ValueError("invalid ZAP site")
        kept = by_origin.setdefault(origin(site.get("@name")), {})
        alerts = site.get("alerts")
        if not isinstance(alerts, list) or len(alerts) > 2000:
            raise ValueError("invalid ZAP alerts")
        for alert in alerts:
            rule = high_rule(alert)
            if rule is not None and rule not in kept:
                count += 1
                if count > MAX_ALERTS:
                    raise ValueError("too many ZAP rules")
                kept[rule] = {"pluginid": rule, "riskcode": "3", "alert": f"ZAP passive rule {rule}"}
    return {"site": [{"@name": key, "alerts": list(kept.values())} for key, kept in by_origin.items()]}


def validate_minimized(report: dict) -> None:
    if set(report) != {"site"}:
        raise ValueError("unexpected minimized ZAP fields")
    if project(report) != report:
        raise ValueError("noncanonical or unminimized ZAP report")


def https_origin(site: dict) -> dict:
    """Rattache le port 80 d'un hôte ciblé à son origine HTTPS, seule admise par le collecteur.

    Le scan actif visite aussi ``http://`` : écarter ce site perdrait une alerte HIGH.
    """
    hostname = urlsplit(site["@name"]).hostname
    plain = f"http://{hostname}"
    if site["@name"] not in {plain, plain + "/", plain + ":80", plain + ":80/"}:
        return site
    return {**site, "@name": f"https://{hostname}"}


def minimize(raw_report: dict) -> dict:
    """Écarte les sites tiers visités par le spider, puis projette les origines ciblées."""
    sites = raw_report.get("site")
    if not isinstance(sites, list):
        raise ValueError("missing ZAP site set")
    in_scope = [https_origin(s) for s in sites if isinstance(s, dict) and isinstance(s.get("@name"), str) and urlsplit(s["@name"]).hostname in HOSTS]
    safe = project({"site": in_scope})
    validate_minimized(safe)
    return safe


def merge(parts: list[dict]) -> dict:
    for part in parts:
        validate_minimized(part)
    merged = project({"site": [site for part in parts for site in part["site"]]})
    validate_minimized(merged)
    return merged


def dump(report: dict, out: Path) -> None:
    text = json.dumps(report, separators=(",", ":")) + "\n"
    if len(text.encode()) > MAX_SAFE_BYTES:
        raise ValueError("minimized ZAP report exceeds budget")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


def read(path: Path, limit: int) -> dict:
    if path.stat().st_size > limit:
        raise ValueError("ZAP report exceeds budget")
    return decode(path.read_bytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("minimize")
    one.add_argument("raw", type=Path)
    one.add_argument("out", type=Path)
    many = sub.add_parser("merge")
    many.add_argument("out", type=Path)
    many.add_argument("parts", type=Path, nargs="+")
    args = parser.parse_args(argv)
    try:
        # Le fichier de sortie n'est écrit qu'après validation complète.
        if args.command == "minimize":
            dump(minimize(read(args.raw, MAX_RAW_BYTES)), args.out)
        else:
            dump(merge([read(part, MAX_SAFE_BYTES) for part in args.parts]), args.out)
    except (OSError, ValueError, TypeError, KeyError):
        # Aucun détail du rapport brut dans les journaux GitHub.
        print("ZAP minimization failed; nothing published", file=sys.stderr)
        return 1
    print(f"ZAP minimized report written: {args.out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
