#!/usr/bin/env python3
"""Pluggable repo invariant checks.

Run from the repo root:

    python scripts/check_invariants.py
    python scripts/check_invariants.py --json

Add a function named check_* that takes the repo root and returns a list of
finding dicts: rule, file, line, message. Register it in CHECKS.

Exit 0 means every check passed.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections.abc import Callable
from pathlib import Path

Finding = dict[str, object]
Check = Callable[[Path], list[Finding]]

SKIP_DIR_NAMES = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__"})


def repo_root_from(start: Path | None = None) -> Path:
    if start is not None:
        return start.resolve()
    return Path(__file__).resolve().parents[1]


def relative_posix(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def iter_files(root: Path, suffix: str | None = None) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if suffix is not None and path.suffix != suffix:
            continue
        files.append(path)
    return sorted(files)


def finding(rule: str, file: str, message: str, line: int | None = None) -> Finding:
    item: Finding = {"rule": rule, "file": file, "message": message}
    if line is not None:
        item["line"] = line
    return item


def check_python_parses(root: Path) -> list[Finding]:
    """Every Python file under src/, scripts/, and tests/ must parse."""
    findings: list[Finding] = []
    for folder in ("src", "scripts", "tests"):
        directory = root / folder
        if not directory.is_dir():
            continue
        for path in iter_files(directory, ".py"):
            rel = relative_posix(root, path)
            try:
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except (OSError, UnicodeDecodeError) as exc:
                findings.append(finding("python-parses", rel, f"could not read: {exc}"))
            except SyntaxError as exc:
                findings.append(
                    finding(
                        "python-parses",
                        rel,
                        f"syntax error: {exc.msg}",
                        exc.lineno,
                    )
                )
    return findings


def check_no_committed_env(root: Path) -> list[Finding]:
    """A committed .env file is a secret leak waiting to happen."""
    findings: list[Finding] = []
    for path in iter_files(root):
        if path.name == ".env" or path.name.startswith(".env."):
            if path.name == ".env.example":
                continue
            findings.append(
                finding(
                    "no-committed-env",
                    relative_posix(root, path),
                    "do not commit .env files; keep an .env.example with names only",
                )
            )
    return findings


def _adopt_mode(root: Path) -> bool:
    version = root / ".bootstrap-version"
    if not version.is_file():
        return False
    for line in version.read_text(encoding="utf-8").splitlines():
        if line.strip() == "mode: adopt":
            return True
    return False


def check_agents_points_at_standards(root: Path) -> list[Finding]:
    """AGENTS.md should point at the canonical standards, not duplicate them."""
    # Adopt mode keeps a pre-existing AGENTS.md overlay untouched.
    if _adopt_mode(root):
        return []
    agents = root / "AGENTS.md"
    if not agents.is_file():
        return []
    text = agents.read_text(encoding="utf-8")
    findings: list[Finding] = []
    if "ENGINEERING_STANDARDS.md" not in text:
        findings.append(
            finding(
                "agents-points-at-standards",
                "AGENTS.md",
                "point at standards/ENGINEERING_STANDARDS.md "
                "instead of copying the rules",
            )
        )
    if "ORCHESTRATION.md" not in text:
        findings.append(
            finding(
                "agents-points-at-standards",
                "AGENTS.md",
                "point at standards/ORCHESTRATION.md for the pipeline",
            )
        )
    return findings


def check_public_config_secrets(root: Path) -> list[Finding]:
    """Public landing config may hold only the Loops form id and PostHog phc_ key."""
    findings: list[Finding] = []
    config = root / "redesign" / "config.js"
    if not config.is_file():
        return findings
    rel = relative_posix(root, config)
    for line_number, line in enumerate(config.read_text(encoding="utf-8").splitlines(), start=1):
        code = line.split("//", 1)[0]
        lowered = code.lower()
        if "phx_" in lowered:
            findings.append(
                finding(
                    "public-config-secrets",
                    rel,
                    "PostHog personal API keys stay out of the public repo",
                    line_number,
                )
            )
        if "loopsapikey" in lowered.replace("_", "") or "api_key" in lowered or "apikey" in lowered:
            findings.append(
                finding(
                    "public-config-secrets",
                    rel,
                    "API keys stay out of the public repo",
                    line_number,
                )
            )
        if "posthogkey" in lowered.replace("_", "") and "phc_" not in lowered and "posthogkey:" in lowered.replace(" ", ""):
            findings.append(
                finding(
                    "public-config-secrets",
                    rel,
                    "posthogKey must be the public phc_ project key",
                    line_number,
                )
            )
    return findings


# Extension point: append check_* functions here.
CHECKS: list[Check] = [
    check_python_parses,
    check_no_committed_env,
    check_agents_points_at_standards,
    check_public_config_secrets,
]


def run_checks(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for check in CHECKS:
        findings.extend(check(root))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help=(
            "Repository root to scan (defaults to the checkout that holds this script)."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Write a structured JSON report to stdout.",
    )
    args = parser.parse_args(argv)
    root = repo_root_from(args.root)
    findings = run_checks(root)
    report = {
        "ok": not findings,
        "root": str(root),
        "checks": [check.__name__ for check in CHECKS],
        "finding_count": len(findings),
        "findings": findings,
    }
    if args.json:
        json.dump(report, sys.stdout, indent=2)
        sys.stdout.write("\n")
    elif findings:
        print("Invariant checks failed:", file=sys.stderr)
        for item in findings:
            line = f":{item['line']}" if "line" in item else ""
            print(
                f"{item['file']}{line}: [{item['rule']}] {item['message']}",
                file=sys.stderr,
            )
    else:
        print("Invariant checks passed.")
    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
