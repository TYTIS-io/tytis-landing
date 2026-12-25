#!/usr/bin/env python3
"""Record a bounded repair attempt as repair.completed JSONL.

    python3 telemetry/emit_repair.py --task-id repo#1 --attempt 1 \\
        --previous-failure "ruff+E501+README.md+line too long" \\
        --previous-commit abc --corrected-commit def --successful \\
        --out telemetry/events.jsonl

Secret patterns in fingerprints or notes are rejected. Early-stop triggers
from the orchestration bounds can be recorded with --early-stop.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

_TELEMETRY_DIR = Path(__file__).resolve().parent
if str(_TELEMETRY_DIR) not in sys.path:
    sys.path.insert(0, str(_TELEMETRY_DIR))

from common import (  # noqa: E402
    SecretRejected,
    append_event,
    envelope,
    instruction_version_from,
    sanitize_text,
    stable_event_id,
    utc_now,
)
from validate_events import ValidationError  # noqa: E402

EARLY_STOP_REASONS = (
    "repeated_fingerprint",
    "unchanged_failing_files",
    "attempt_cap",
    "time_cap",
    "cost_cap",
)


def build_event(
    *,
    repo: str,
    task_id: str,
    attempt: int,
    previous_failure: str,
    previous_commit: str,
    corrected_commit: str | None,
    repair_successful: bool,
    human_intervention: bool,
    instruction_version: str | None,
    early_stop: bool = False,
    early_stop_reason: str | None = None,
    notes: str | None = None,
    occurred_at: str | None = None,
) -> dict[str, Any]:
    occurred = occurred_at or utc_now()
    safe_failure = sanitize_text(previous_failure, limit=400) or previous_failure
    event = envelope(
        event_id=stable_event_id(
            repo,
            "repair.completed",
            task_id,
            attempt,
            previous_commit,
            corrected_commit,
            occurred,
        ),
        event_type="repair.completed",
        occurred_at=occurred,
        repo=repo,
        instruction_version=instruction_version,
    )
    event.update(
        {
            "task_id": task_id,
            "attempt": attempt,
            "previous_failure": safe_failure,
            "previous_commit": previous_commit,
            "corrected_commit": corrected_commit,
            "repair_successful": repair_successful,
            "human_intervention": human_intervention,
            "early_stop": early_stop,
            "early_stop_reason": early_stop_reason,
            "notes": sanitize_text(notes, limit=300) if notes else None,
        }
    )
    return event


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--attempt", required=True, type=int)
    parser.add_argument("--previous-failure", required=True)
    parser.add_argument("--previous-commit", required=True)
    parser.add_argument("--corrected-commit", default=None)
    parser.add_argument("--successful", action="store_true")
    parser.add_argument("--failed", action="store_true")
    parser.add_argument("--human-intervention", action="store_true")
    parser.add_argument("--early-stop", action="store_true")
    parser.add_argument("--early-stop-reason", choices=EARLY_STOP_REASONS, default=None)
    parser.add_argument("--notes", default=None)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--repo", default=os.environ.get("GITHUB_REPOSITORY", "local/repo")
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--instruction-version", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.attempt < 1:
        print("--attempt must be >= 1", file=sys.stderr)
        return 2
    if args.successful and args.failed:
        print("pass only one of --successful or --failed", file=sys.stderr)
        return 2
    repair_successful = bool(args.successful) and not args.failed
    if not args.successful and not args.failed:
        repair_successful = bool(args.corrected_commit)
    early_stop = bool(
        args.early_stop
        or args.early_stop_reason
        or args.attempt >= 3
        and not repair_successful
    )
    reason = args.early_stop_reason
    if early_stop and reason is None and args.attempt >= 3 and not repair_successful:
        reason = "attempt_cap"

    try:
        event = build_event(
            repo=args.repo,
            task_id=args.task_id,
            attempt=args.attempt,
            previous_failure=args.previous_failure,
            previous_commit=args.previous_commit,
            corrected_commit=args.corrected_commit,
            repair_successful=repair_successful,
            human_intervention=args.human_intervention,
            instruction_version=args.instruction_version
            or instruction_version_from(args.root),
            early_stop=early_stop,
            early_stop_reason=reason,
            notes=args.notes,
        )
        append_event(args.out, event)
    except (SecretRejected, ValidationError, OSError) as exc:
        print(f"emit_repair rejected event: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote repair.completed to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
