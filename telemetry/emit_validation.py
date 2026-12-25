#!/usr/bin/env python3
"""Wrap a validation command or record a result as validation.completed JSONL.

    python3 telemetry/emit_validation.py --task-id repo#1 --stage tier1 --tool ruff \\
        --out telemetry/events.jsonl -- ruff check .
    python3 telemetry/emit_validation.py --record --task-id repo#1 --stage tier2 \\
        --tool pytest --status fail --duration-ms 1200 --message "assert failed" \\
        --out telemetry/events.jsonl

Secret patterns are redacted from stored messages. If a secret remains, the
event is rejected and nothing is written.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_TELEMETRY_DIR = Path(__file__).resolve().parent
if str(_TELEMETRY_DIR) not in sys.path:
    sys.path.insert(0, str(_TELEMETRY_DIR))

from common import (  # noqa: E402
    SecretRejected,
    append_event,
    envelope,
    failure_fingerprint,
    instruction_version_from,
    sanitize_text,
    stable_event_id,
    utc_now,
)
from validate_events import ValidationError  # noqa: E402

STATUSES = ("pass", "fail", "error", "skip")
STAGES = ("tier1", "tier2", "tier3", "on_demand")


def infer_rule_and_file(output: str) -> tuple[str | None, str | None]:
    rule = None
    file = None
    for raw in output.splitlines():
        line = raw.strip()
        if not line:
            continue
        if ":" in line:
            head = line.split(":", 1)[0]
            if "/" in head or head.endswith((".py", ".ts", ".tsx", ".js", ".md")):
                file = head
        parts = line.replace(":", " ").split()
        for part in parts:
            if part[:1] in {"E", "F", "W"} and part[1:].isdigit():
                rule = part
                break
        if rule or file:
            break
    return rule, file


def last_message(output: str, fallback: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        return fallback
    return lines[-1]


def build_event(
    *,
    repo: str,
    task_id: str,
    stage: str,
    tool: str,
    status: str,
    duration_ms: int,
    exit_code: int | None,
    rule: str | None,
    file: str | None,
    message: str | None,
    failure_category: str | None,
    instruction_version: str | None,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    occurred = occurred_at or utc_now()
    safe_message = sanitize_text(message, limit=400) if message else None
    fingerprint = None
    category = failure_category
    if status in {"fail", "error"}:
        fingerprint = failure_fingerprint(tool, rule, file, safe_message)
        category = category or "validation"
    event = envelope(
        event_id=stable_event_id(
            repo,
            "validation.completed",
            task_id,
            stage,
            tool,
            occurred,
            fingerprint,
            status,
            safe_message,
            duration_ms,
        ),
        event_type="validation.completed",
        occurred_at=occurred,
        repo=repo,
        instruction_version=instruction_version,
    )
    event.update(
        {
            "task_id": task_id,
            "stage": stage,
            "tool": tool,
            "status": status,
            "duration_ms": int(duration_ms),
            "rule": rule,
            "file": file,
            "failure_category": category if status in {"fail", "error"} else None,
            "failure_fingerprint": fingerprint,
            "exit_code": exit_code,
            "message": safe_message,
        }
    )
    return event


def run_command(command: list[str]) -> tuple[int, str, int]:
    started = time.perf_counter()
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    duration = int((time.perf_counter() - started) * 1000)
    output = (
        (result.stdout or "")
        + ("\n" if result.stdout and result.stderr else "")
        + (result.stderr or "")
    )
    return result.returncode, output, duration


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--stage", required=True, choices=STAGES)
    parser.add_argument("--tool", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--repo", default=os.environ.get("GITHUB_REPOSITORY", "local/repo")
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--instruction-version", default=None)
    parser.add_argument(
        "--record",
        action="store_true",
        help="Record a result without wrapping a command",
    )
    parser.add_argument("--status", choices=STATUSES)
    parser.add_argument("--duration-ms", type=int, default=0)
    parser.add_argument("--exit-code", type=int, default=None)
    parser.add_argument("--rule", default=None)
    parser.add_argument("--file", default=None)
    parser.add_argument("--message", default=None)
    parser.add_argument("--failure-category", default=None)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]

    instruction_version = args.instruction_version or instruction_version_from(
        args.root
    )
    exit_code = args.exit_code
    duration = args.duration_ms
    message = args.message
    rule = args.rule
    file = args.file
    status = args.status
    wrapped_code = 0

    try:
        if args.record:
            if not status:
                print("--record requires --status", file=sys.stderr)
                return 2
        else:
            if not command:
                print("provide a command after -- or pass --record", file=sys.stderr)
                return 2
            wrapped_code, output, duration = run_command(command)
            exit_code = wrapped_code
            inferred_rule, inferred_file = infer_rule_and_file(output)
            rule = rule or inferred_rule
            file = file or inferred_file
            message = message or last_message(
                output, f"{args.tool} exited {wrapped_code}"
            )
            status = "pass" if wrapped_code == 0 else "fail"

        event = build_event(
            repo=args.repo,
            task_id=args.task_id,
            stage=args.stage,
            tool=args.tool,
            status=status or "error",
            duration_ms=duration,
            exit_code=exit_code,
            rule=rule,
            file=file,
            message=message,
            failure_category=args.failure_category,
            instruction_version=instruction_version,
        )
        append_event(args.out, event)
    except (SecretRejected, ValidationError, OSError) as exc:
        print(f"emit_validation rejected event: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote validation.completed to {args.out}")
    return wrapped_code if not args.record else 0


if __name__ == "__main__":
    raise SystemExit(main())
