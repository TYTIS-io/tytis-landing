#!/usr/bin/env python3
"""Detect language stacks and tool choices for harness CI and just recipes.

Prints JSON to stdout:

    python scripts/detect_stack.py
    python scripts/detect_stack.py --root .
    python scripts/detect_stack.py --env
"""

from __future__ import annotations

import argparse
import json
import shlex
from pathlib import Path
from typing import Any

NESTED_FRONTEND_GLOBS = (
    "apps/*/package.json",
    "packages/*/package.json",
    "frontend/package.json",
    "web/package.json",
)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _bootstrap_mode(root: Path) -> str | None:
    version = root / ".bootstrap-version"
    if not version.is_file():
        return None
    for line in version.read_text(encoding="utf-8").splitlines():
        if line.startswith("mode:"):
            return line.split(":", 1)[1].strip() or None
    return None


def find_frontend_dir(root: Path) -> str | None:
    if (root / "package.json").is_file():
        return "."
    matches: list[Path] = []
    for pattern in NESTED_FRONTEND_GLOBS:
        matches.extend(sorted(root.glob(pattern)))
    for path in matches:
        if path.is_file():
            return path.parent.relative_to(root).as_posix()
    return None


def _has_script(package: dict[str, Any], name: str) -> bool:
    scripts = package.get("scripts")
    return isinstance(scripts, dict) and isinstance(scripts.get(name), str)


def _is_next(package: dict[str, Any], frontend: Path) -> bool:
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        deps = package.get(key)
        if isinstance(deps, dict) and "next" in deps:
            return True
    return (
        (frontend / "next.config.js").is_file()
        or (frontend / "next.config.mjs").is_file()
        or (frontend / "next.config.ts").is_file()
    )


def _pyproject_text(root: Path) -> str:
    path = root / "pyproject.toml"
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def _ruff_configured(root: Path, text: str) -> bool:
    if (root / "ruff.toml").is_file() or (root / ".ruff.toml").is_file():
        return True
    return "[tool.ruff" in text


def _ruff_format_configured(root: Path, text: str) -> bool:
    if (root / "ruff.toml").is_file() or (root / ".ruff.toml").is_file():
        return True
    return "[tool.ruff.format]" in text


def detect(root: Path) -> dict[str, Any]:
    pyproject = _pyproject_text(root)
    python = any(
        (root / name).is_file()
        for name in ("pyproject.toml", "requirements.txt", "uv.lock")
    )
    manager = "uv" if (root / "uv.lock").is_file() else "pip"
    mode = _bootstrap_mode(root)
    adopt = mode == "adopt"
    ruff_configured = _ruff_configured(root, pyproject)
    format_configured = _ruff_format_configured(root, pyproject)
    mypy = (root / "mypy.ini").is_file() or "[tool.mypy]" in pyproject
    pyright = (root / "pyrightconfig.json").is_file() or "[tool.pyright]" in pyproject

    if mypy:
        typechecker = "mypy"
    elif pyright:
        typechecker = "pyright"
    elif adopt:
        typechecker = None
    elif python:
        typechecker = "pyright"
    else:
        typechecker = None

    if python and (not adopt or ruff_configured):
        python_lint = "ruff"
    else:
        python_lint = None

    if python and (not adopt or format_configured):
        python_format = "ruff"
    else:
        python_format = None

    frontend_rel = find_frontend_dir(root)
    frontend_lint = None
    nextjs = False
    has_test_script = False
    lockfile = None
    if frontend_rel is not None:
        frontend = root if frontend_rel == "." else root / frontend_rel
        package = _read_json(frontend / "package.json")
        nextjs = _is_next(package, frontend)
        has_test_script = _has_script(package, "test")
        if _has_script(package, "lint"):
            frontend_lint = "npm-run-lint"
        elif (frontend / "biome.json").is_file() or (
            frontend / "biome.jsonc"
        ).is_file():
            frontend_lint = "biome"
        elif any(
            (frontend / name).is_file()
            for name in (
                "eslint.config.js",
                "eslint.config.mjs",
                "eslint.config.cjs",
                "eslint.config.ts",
                ".eslintrc.json",
                ".eslintrc.js",
                ".eslintrc.cjs",
            )
        ):
            frontend_lint = "eslint"
        if (frontend / "package-lock.json").is_file():
            lockfile = (
                "package-lock.json"
                if frontend_rel == "."
                else f"{frontend_rel}/package-lock.json"
            )

    return {
        "python": python,
        "python_manager": manager if python else None,
        "python_lint": python_lint,
        "python_format": python_format,
        "python_types": typechecker,
        "frontend_dir": frontend_rel,
        "frontend_lint": frontend_lint,
        "frontend_lockfile": lockfile,
        "frontend_has_test": has_test_script,
        "nextjs": nextjs,
        "bootstrap_mode": mode,
        "adopt_mode": adopt,
    }


def _env_flag(value: object) -> str:
    return "1" if value else "0"


def emit_env(payload: dict[str, Any]) -> str:
    rows = {
        "PYTHON": _env_flag(payload.get("python")),
        "MANAGER": payload.get("python_manager") or "",
        "LINT": payload.get("python_lint") or "",
        "TYPES": payload.get("python_types") or "",
        "FORMAT": payload.get("python_format") or "",
        "FRONTEND": payload.get("frontend_dir") or "",
        "FLINT": payload.get("frontend_lint") or "",
        "FTEST": _env_flag(payload.get("frontend_has_test")),
        "NEXTJS": _env_flag(payload.get("nextjs")),
    }
    return "\n".join(f"{key}={shlex.quote(str(value))}" for key, value in rows.items())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--env",
        action="store_true",
        help="Print shell assignments for just recipes instead of JSON.",
    )
    args = parser.parse_args(argv)
    payload = detect(args.root.resolve())
    if args.env:
        print(emit_env(payload))
    else:
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
