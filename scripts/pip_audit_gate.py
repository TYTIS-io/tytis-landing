#!/usr/bin/env python3
"""Run pip-audit and fail only on configured severities.

Lower-severity findings are printed and do not fail the process.
Severities come from the pip-audit payload when present, otherwise from
OSV metadata (database severity or CVSS). Tests can supply offline OSV
fixtures so CI does not need the network.

    python scripts/pip_audit_gate.py
    python scripts/pip_audit_gate.py --fail-severity high
    python scripts/pip_audit_gate.py --osv-fixture-dir tests/fixtures/osv
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SEVERITY_RANK = {
    "none": 0,
    "low": 1,
    "moderate": 2,
    "medium": 2,
    "high": 3,
    "critical": 4,
}

OSV_API = "https://api.osv.dev/v1/vulns/"


def _rank(value: str | None) -> int:
    if not value:
        return -1
    return SEVERITY_RANK.get(value.strip().lower(), -1)


def _normalize_severity(value: str | None) -> str | None:
    if not value:
        return None
    lowered = value.strip().lower()
    if lowered == "medium":
        return "moderate"
    if lowered in SEVERITY_RANK:
        return lowered
    return None


def _cvss3_score(vector: str) -> float | None:
    metrics: dict[str, str] = {}
    for part in vector.split("/"):
        if ":" not in part:
            continue
        key, raw = part.split(":", 1)
        metrics[key] = raw
    required = ("AV", "AC", "PR", "UI", "S", "C", "I", "A")
    if any(key not in metrics for key in required):
        return None
    av = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}.get(metrics["AV"])
    ac = {"L": 0.77, "H": 0.44}.get(metrics["AC"])
    ui = {"N": 0.85, "R": 0.62}.get(metrics["UI"])
    scope_changed = metrics["S"] == "C"
    pr_table = (
        {"N": 0.85, "L": 0.68, "H": 0.5}
        if scope_changed
        else {"N": 0.85, "L": 0.62, "H": 0.27}
    )
    pr = pr_table.get(metrics["PR"])
    cia = {"H": 0.56, "L": 0.22, "N": 0.0}
    conf = cia.get(metrics["C"])
    integ = cia.get(metrics["I"])
    avail = cia.get(metrics["A"])
    if (
        av is None
        or ac is None
        or ui is None
        or pr is None
        or conf is None
        or integ is None
        or avail is None
    ):
        return None
    iss = 1 - ((1 - conf) * (1 - integ) * (1 - avail))
    if scope_changed:
        impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15
    else:
        impact = 6.42 * iss
    exploit = 8.22 * av * ac * pr * ui
    if impact <= 0:
        return 0.0
    if scope_changed:
        score = min(1.08 * (impact + exploit), 10.0)
    else:
        score = min(impact + exploit, 10.0)
    return math.ceil(score * 10) / 10


def _severity_from_cvss(score: float) -> str:
    if score <= 0:
        return "none"
    if score < 4:
        return "low"
    if score < 7:
        return "moderate"
    if score < 9:
        return "high"
    return "critical"


def _severity_from_osv(payload: dict[str, Any]) -> str | None:
    database = payload.get("database_specific")
    if isinstance(database, dict):
        named = _normalize_severity(
            str(database.get("severity")) if database.get("severity") else None
        )
        if named:
            return named
    ecosystem = payload.get("ecosystem_specific")
    if isinstance(ecosystem, dict):
        named = _normalize_severity(
            str(ecosystem.get("severity")) if ecosystem.get("severity") else None
        )
        if named:
            return named
    best = None
    best_rank = -1
    ratings = payload.get("severity")
    if isinstance(ratings, list):
        for rating in ratings:
            if not isinstance(rating, dict):
                continue
            named = _normalize_severity(
                str(rating.get("severity")) if rating.get("severity") else None
            )
            score_text = str(rating.get("score") or "")
            if named is None and score_text:
                try:
                    named = _severity_from_cvss(float(score_text))
                except ValueError:
                    computed = _cvss3_score(score_text)
                    if computed is not None:
                        named = _severity_from_cvss(computed)
            rank = _rank(named)
            if rank > best_rank:
                best_rank = rank
                best = named
    return best


def _severity_from_vuln(vuln: dict[str, Any]) -> str | None:
    ratings = vuln.get("ratings")
    if isinstance(ratings, list):
        best = None
        best_rank = -1
        for rating in ratings:
            if not isinstance(rating, dict):
                continue
            severity = rating.get("severity")
            named = _normalize_severity(str(severity) if severity is not None else None)
            rank = _rank(named)
            if rank > best_rank:
                best_rank = rank
                best = named
        if best:
            return best
    severity = vuln.get("severity")
    if isinstance(severity, str):
        named = _normalize_severity(severity)
        if named:
            return named
    if isinstance(severity, list):
        named = _severity_from_osv({"severity": severity})
        if named:
            return named
    return _severity_from_osv(vuln)


def _iter_vulns(payload: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(payload, dict) and isinstance(payload.get("vulnerabilities"), list):
        for item in payload["vulnerabilities"]:
            if isinstance(item, dict):
                found.append(item)
        return found
    raw_dependencies: Any = []
    if isinstance(payload, dict):
        raw_dependencies = payload.get("dependencies") or []
    elif isinstance(payload, list):
        raw_dependencies = payload
    dependencies: list[Any] = (
        raw_dependencies if isinstance(raw_dependencies, list) else []
    )
    for dep in dependencies:
        if not isinstance(dep, dict):
            continue
        for vuln in dep.get("vulns") or dep.get("vulnerabilities") or []:
            if isinstance(vuln, dict):
                item = dict(vuln)
                item.setdefault("package", dep.get("name"))
                found.append(item)
    return found


def _load_osv_fixture(fixture_dir: Path, ident: str) -> dict[str, Any] | None:
    for candidate in (ident, ident.replace("/", "_")):
        path = fixture_dir / f"{candidate}.json"
        if path.is_file():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
            return payload if isinstance(payload, dict) else None
    return None


def _fetch_osv(ident: str, timeout: float = 15.0) -> dict[str, Any] | None:
    request = urllib.request.Request(
        f"{OSV_API}{ident}",
        headers={
            "Accept": "application/json",
            "User-Agent": "bootstrap-pip-audit-gate",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None
    return payload if isinstance(payload, dict) else None


def resolve_severity(
    vuln: dict[str, Any],
    *,
    fixture_dir: Path | None,
    offline: bool,
    cache: dict[str, str | None],
) -> str | None:
    direct = _severity_from_vuln(vuln)
    if direct:
        return direct
    idents: list[str] = []
    for key in ("id", "bom-ref"):
        value = vuln.get(key)
        if isinstance(value, str) and value and value not in idents:
            idents.append(value)
    aliases = vuln.get("aliases") or []
    if isinstance(aliases, list):
        for alias in aliases:
            if isinstance(alias, str) and alias and alias not in idents:
                idents.append(alias)
    for ident in idents:
        if ident in cache:
            cached = cache[ident]
            if cached:
                return cached
            continue
        payload = None
        if fixture_dir is not None:
            payload = _load_osv_fixture(fixture_dir, ident)
        if payload is None and not offline:
            payload = _fetch_osv(ident)
        severity = _severity_from_osv(payload) if payload else None
        cache[ident] = severity
        if severity:
            return severity
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fail-severity",
        default=os.environ.get("PIP_AUDIT_FAIL_SEVERITY", "high"),
        help="Minimum severity that fails the gate (default: high).",
    )
    parser.add_argument(
        "--pip-audit",
        default=os.environ.get("PIP_AUDIT_BIN", "pip-audit"),
        help="pip-audit executable.",
    )
    parser.add_argument(
        "--osv-fixture-dir",
        type=Path,
        default=(
            Path(os.environ["PIP_AUDIT_OSV_FIXTURE_DIR"])
            if os.environ.get("PIP_AUDIT_OSV_FIXTURE_DIR")
            else None
        ),
        help="Offline OSV JSON directory keyed by advisory id.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        default=os.environ.get("PIP_AUDIT_OFFLINE") == "1",
        help="Do not query the live OSV API.",
    )
    args = parser.parse_args(argv)
    threshold = _rank(args.fail_severity)
    if threshold < 0:
        print(f"unknown fail severity: {args.fail_severity}", file=sys.stderr)
        return 2

    command = [
        args.pip_audit,
        "--progress-spinner",
        "off",
        "--format",
        "json",
        "--desc",
        "on",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    stdout = result.stdout or ""
    stderr = result.stderr or ""
    if stderr.strip():
        print(stderr.rstrip(), file=sys.stderr)
    payload: Any
    try:
        payload = json.loads(stdout) if stdout.strip() else {}
    except json.JSONDecodeError:
        print(stdout)
        print("pip-audit did not return JSON", file=sys.stderr)
        return result.returncode or 1

    vulns = _iter_vulns(payload)
    blocking: list[str] = []
    if not vulns:
        if result.returncode == 0:
            print("pip-audit: no known vulnerabilities.")
            return 0
        print(
            "pip-audit exited nonzero and no vulnerability findings were parsed.",
            file=sys.stderr,
        )
        return result.returncode or 1

    cache: dict[str, str | None] = {}
    print(f"pip-audit findings ({len(vulns)}):")
    for vuln in vulns:
        severity = (
            resolve_severity(
                vuln,
                fixture_dir=args.osv_fixture_dir,
                offline=args.offline or args.osv_fixture_dir is not None,
                cache=cache,
            )
            or "unknown"
        )
        ident = vuln.get("id") or vuln.get("bom-ref") or "advisory"
        package = vuln.get("package") or ""
        affects = vuln.get("affects")
        if not package and isinstance(affects, list) and affects:
            first = affects[0]
            if isinstance(first, dict):
                package = str(first.get("ref") or "")
        line = f"  {severity:8} {ident} {package}".rstrip()
        print(line)
        rank = _rank(severity)
        if rank < 0 or rank >= threshold:
            blocking.append(line)

    if blocking:
        print(
            f"pip-audit gate failed on {args.fail_severity}+ findings:",
            file=sys.stderr,
        )
        for line in blocking:
            print(line, file=sys.stderr)
        return 1
    print(f"pip-audit gate passed: no findings at {args.fail_severity} or above.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
