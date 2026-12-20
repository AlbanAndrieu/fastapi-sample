#!/usr/bin/env python3
"""Read-only split-DNS comparison from workstation or TrueNAS host.

Compare direct pfSense/Unbound answers to the operating system resolver.
This does not prove HTTP, TLS, Cloudflare Access or FastAPI application health.
"""

from __future__ import annotations

import argparse
import ipaddress
import shutil
import subprocess
import sys
import time


def ipv4_answers(text: str) -> list[str]:
    """Select valid IPv4 addresses from short dig or getent output."""
    addresses: set[str] = set()
    for line in text.splitlines():
        fields = line.split()
        # `dig +short` is one address per line; `getent ahostsv4` starts with it.
        for candidate in fields[:1]:
            try:
                address = ipaddress.ip_address(candidate)
            except ValueError:
                continue
            if isinstance(address, ipaddress.IPv4Address):
                addresses.add(str(address))
    return sorted(addresses)


def lookup(command: list[str], timeout: float) -> tuple[list[str] | None, str]:
    """None means no evidence; [] means query ran without an A answer."""
    if not shutil.which(command[0]):
        return None, f"{command[0]} unavailable"
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except OSError:
        return None, "command error"
    if result.returncode != 0:
        return None, f"command exited {result.returncode}"
    return ipv4_answers(result.stdout), "queried"


def classify_internal(direct: list[str] | None, system: list[str] | None, expected: str) -> str:
    if direct is None or system is None:
        return "unverified"
    if expected not in direct:
        return "pfsense_record_mismatch"
    if expected not in system:
        return "system_resolver_mismatch"
    return "matched"


def link_ipv4_servers(output: str) -> list[str]:
    """Extract DNS server addresses from resolvectl's link output."""
    addresses: set[str] = set()
    for token in output.replace(":", " ").split():
        try:
            address = ipaddress.ip_address(token)
        except ValueError:
            continue
        if isinstance(address, ipaddress.IPv4Address):
            addresses.add(str(address))
    return sorted(addresses)


def resolver_context(vantage: str, interface: str, resolver: str) -> str:
    """Bounded, read-only summary of per-link DNS; never print settings or secrets."""
    if not shutil.which("resolvectl"):
        return "RESOLVER_CONTEXT: resolvectl unavailable"

    def run(*args: str) -> str | None:
        try:
            result = subprocess.run(
                ["resolvectl", *args],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout if result.returncode == 0 else None

    dns_output = run("dns", interface)
    domain_output = run("domain", interface)
    status_output = run("status", interface)
    if dns_output is None:
        return f"RESOLVER_CONTEXT: interface={interface} DNS evidence unavailable"

    servers = link_ipv4_servers(dns_output)
    private_domain = "int.albandrieu.com" in (domain_output or "")
    tls = "unknown"
    for mode in ("yes", "opportunistic", "no"):
        if f"DNSOverTLS={mode}" in (status_output or ""):
            tls = mode
            break
    warning = ""
    if resolver not in servers:
        warning = " WARNING: pfSense not a DNS server on this link"
    elif not private_domain:
        warning = " WARNING: private domain routing not confirmed"
    return (
        f"RESOLVER_CONTEXT: observer={vantage} interface={interface} "
        f"link_dns={','.join(servers) or 'none'} "
        f"private_domain_route={'yes' if private_domain else 'no'} "
        f"link_dot={tls}{warning}"
    )


def _validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    try:
        ipaddress.IPv4Address(args.resolver)
        ipaddress.IPv4Address(args.expected_internal_ip)
    except ipaddress.AddressValueError:
        parser.error("resolver and expected internal IP must be IPv4")
    if not 0 < args.timeout <= 10:
        parser.error("timeout must be in (0, 10] seconds")
    if not 0 < args.system_timeout <= 20:
        parser.error("system-timeout must be in (0, 20] seconds")
    if args.slow_system_ms <= 0:
        parser.error("slow-system-ms must be positive")


def _compare_resolvers(label: str, host: str, args: argparse.Namespace) -> tuple[list[str] | None, list[str] | None, float]:
    """Resolve once through pfSense directly and once through host NSS."""
    # `+short` prints A answers only; an empty result is not proof of a
    # specific DNS failure mode (NXDOMAIN/SERVFAIL require a separate dig).
    direct_start = time.perf_counter()
    direct, direct_reason = lookup(
        ["dig", f"@{args.resolver}", host, "A", "+short", "+tries=1", "+time=2"],
        args.timeout,
    )
    direct_ms = (time.perf_counter() - direct_start) * 1000
    system_start = time.perf_counter()
    system, system_reason = lookup(["getent", "ahostsv4", host], args.system_timeout)
    system_ms = (time.perf_counter() - system_start) * 1000
    direct_elapsed = f"{direct_ms:.1f}ms" if direct is not None else "unavailable"
    print(
        f"{label}: pfSense={direct if direct is not None else 'NOT_RUN'} "
        f"({direct_reason}, {direct_elapsed}); "
        f"system={system if system is not None else 'NOT_RUN'} "
        f"({system_reason}, {system_ms:.1f}ms)",
    )
    return direct, system, system_ms


def _print_internal_diagnosis(
    outcome: str,
    direct_internal: list[str] | None,
    system_internal: list[str] | None,
    expected_ip: str,
) -> None:
    if system_internal is None:
        if direct_internal is not None and expected_ip in direct_internal:
            print(
                "DIAGNOSIS: direct pfSense DNS works, but host NSS/getent "
                "could not resolve the internal name. "
                "Check /etc/nsswitch.conf hosts, /etc/resolv.conf, "
                "and per-link resolver routing on THIS host.",
            )
        else:
            print("DIAGNOSIS: direct pfSense or system DNS evidence is missing.")
    elif outcome == "matched_slow":
        print("WARNING: host resolver returned the expected internal IP, but NSS lookup was slow; inspect resolver routing and retries.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vantage", choices=("workstation", "truenas"), required=True)
    parser.add_argument("--resolver", default="172.17.0.1")
    # Aucun nom *.int par défaut : sample.int.albandrieu.com est retiré (20/12).
    parser.add_argument("--internal-name", default=None)
    parser.add_argument("--public-name", default="fastapi-sample.albandrieu.com")
    parser.add_argument("--expected-internal-ip", default="172.17.0.24")
    parser.add_argument("--timeout", type=float, default=3.0)
    parser.add_argument("--system-timeout", type=float, default=10.0)
    parser.add_argument("--slow-system-ms", type=float, default=2000.0)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--resolver-context", action="store_true")
    parser.add_argument("--interface", default=None)
    args = parser.parse_args(argv)
    _validate_args(parser, args)
    print(f"Observer={args.vantage}; DNS server={args.resolver}; expected internal A={args.expected_internal_ip} (declared)")
    results: dict[str, tuple[list[str] | None, list[str] | None]] = {}
    system_elapsed_ms: dict[str, float] = {}
    names = (("internal", args.internal_name), ("public", args.public_name))
    for label, host in names:
        if host:
            direct, system, system_elapsed_ms[label] = _compare_resolvers(label, host, args)
            results[label] = direct, system
    if args.internal_name:
        direct_internal, system_internal = results["internal"]
        outcome = classify_internal(direct_internal, system_internal, args.expected_internal_ip)
        if outcome == "matched" and system_elapsed_ms["internal"] > args.slow_system_ms:
            outcome = "matched_slow"
        print(f"Internal DNS comparison={outcome}")
        _print_internal_diagnosis(outcome, direct_internal, system_internal, args.expected_internal_ip)
    else:
        # Pas de nom interne demandé : rien à comparer, ce n'est pas un échec.
        outcome = "not_requested"
        print("Internal DNS comparison=not_requested (pass --internal-name to check a *.int record)")
    if args.resolver_context and outcome not in ("matched", "not_requested"):
        interface = args.interface or ("eno1" if args.vantage == "workstation" else "br0")
        if not all(c.isalnum() or c in "_.:-" for c in interface) or len(interface) > 32:
            parser.error("Invalid interface")
        print(resolver_context(args.vantage, interface, args.resolver))
    print("Public DNS A values can change behind Cloudflare; no fixed public IP is required.")
    print("DNS answers do not prove TCP, TLS, HTTP/API, WebSocket or origin health.")
    if args.strict and (outcome not in ("matched", "not_requested") or any(direct is None or not direct or system is None or not system for direct, system in results.values())):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
