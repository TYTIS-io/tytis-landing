#!/usr/bin/env python3
"""Validate engineering-process telemetry JSONL.

    python3 telemetry/validate_events.py telemetry/examples/valid.jsonl
    python3 telemetry/validate_events.py --self-test

Exit 0 when every event is valid. Exit 1 on the first file that fails.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCHEMA_VERSION = 1
EVENT_TYPES = frozenset(
    {
        "task.trajectory",
        "validation.completed",
        "repair.completed",
        "correction.recorded",
        "outcome.post_merge",
        "outcome.post_release",
        "github.event",
    }
)
ENVELOPE_REQUIRED = ("schema_version", "event_id", "event_type", "occurred_at", "repo")
TYPE_REQUIRED = {
    "task.trajectory": (
        "task_id",
        "instruction_version",
        "base_commit",
        "branch",
        "started_at",
        "attempts",
    ),
    "validation.completed": ("task_id", "stage", "tool", "status", "duration_ms"),
    "repair.completed": (
        "task_id",
        "attempt",
        "previous_failure",
        "previous_commit",
        "repair_successful",
        "human_intervention",
    ),
    "correction.recorded": (
        "task_id",
        "source",
        "ref",
        "correction_category",
        "rationale_kind",
    ),
    "outcome.post_merge": ("task_id", "kind", "ref"),
    "outcome.post_release": ("task_id", "kind", "ref"),
    "github.event": ("github_event",),
}
NULLABLE = {
    "task.trajectory": (
        "agent_provider",
        "model_version",
        "session_id",
        "finished_at",
        "final_outcome",
        "tokens",
        "cost",
    ),
    "validation.completed": (
        "rule",
        "file",
        "failure_category",
        "failure_fingerprint",
    ),
    "repair.completed": ("corrected_commit",),
    "correction.recorded": ("sanitized_patch", "rationale"),
    "outcome.post_merge": ("notes",),
    "outcome.post_release": ("notes",),
    "github.event": (
        "instruction_version",
        "github_action",
        "issue_number",
        "pull_request_number",
        "workflow_name",
        "workflow_conclusion",
    ),
}
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(
        r"(?i)\b(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{12,}"
    ),
)
ISO_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")


class ValidationError(Exception):
    pass


def _is_missing(event: dict, field: str) -> bool:
    return field not in event


def validate_event(event: object, seen_ids: set[str], line_number: int) -> None:
    if not isinstance(event, dict):
        raise ValidationError(f"line {line_number}: event must be a JSON object")

    for field in ENVELOPE_REQUIRED:
        if field not in event or event[field] in ("", None):
            raise ValidationError(f"line {line_number}: missing required field {field}")

    if event["schema_version"] != SCHEMA_VERSION:
        raise ValidationError(
            f"line {line_number}: schema_version must be {SCHEMA_VERSION}"
        )

    event_id = event["event_id"]
    if not isinstance(event_id, str) or not event_id:
        raise ValidationError(
            f"line {line_number}: event_id must be a non-empty string"
        )
    if event_id in seen_ids:
        raise ValidationError(f"line {line_number}: duplicate event_id {event_id}")
    seen_ids.add(event_id)

    event_type = event["event_type"]
    if event_type not in EVENT_TYPES:
        raise ValidationError(f"line {line_number}: unknown event_type {event_type}")

    if not isinstance(event["occurred_at"], str) or not ISO_UTC.match(
        event["occurred_at"]
    ):
        raise ValidationError(
            f"line {line_number}: occurred_at must be UTC ISO-8601 ending in Z"
        )

    for field in TYPE_REQUIRED[event_type]:
        if field not in event or event[field] in ("", None):
            raise ValidationError(
                f"line {line_number}: {event_type} missing required field {field}"
            )

    # Nullable fields may be absent or null. Present values still have to be sane.
    if event_type == "task.trajectory":
        if not isinstance(event["attempts"], int) or event["attempts"] < 1:
            raise ValidationError(
                f"line {line_number}: attempts must be an integer >= 1"
            )
        for field in ("tokens", "cost"):
            if field in event and event[field] is not None:
                if not isinstance(event[field], (int, float)):
                    raise ValidationError(
                        f"line {line_number}: {field} must be a number or null"
                    )

    blob = json.dumps(event, ensure_ascii=True)
    for pattern in SECRET_PATTERNS:
        if pattern.search(blob):
            raise ValidationError(f"line {line_number}: secret pattern detected")


def validate_file(path: Path) -> list[str]:
    errors: list[str] = []
    seen_ids: set[str] = set()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{path}: could not read ({exc})"]

    if not text.strip():
        return [f"{path}: file is empty"]

    for line_number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
            validate_event(event, seen_ids, line_number)
        except json.JSONDecodeError as exc:
            errors.append(f"{path}: line {line_number}: invalid JSON ({exc.msg})")
        except ValidationError as exc:
            errors.append(f"{path}: {exc}")
    return errors


def self_test(examples: Path) -> int:
    cases = (
        (examples / "valid.jsonl", True),
        (examples / "valid-null-metadata.jsonl", True),
        (examples / "invalid-secret.jsonl", False),
        (examples / "invalid-duplicate-event-id.jsonl", False),
        (examples / "invalid-missing-required.jsonl", False),
    )
    failed = 0
    for path, should_pass in cases:
        errors = validate_file(path)
        passed = not errors
        if passed != should_pass:
            failed += 1
            expected = "pass" if should_pass else "fail"
            print(f"SELF-TEST FAIL: {path.name} expected {expected}", file=sys.stderr)
            for error in errors:
                print(f"  {error}", file=sys.stderr)
        else:
            print(
                f"SELF-TEST OK: {path.name} "
                f"{'passed' if passed else 'failed as expected'}"
            )
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="JSONL files to validate")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run the fixtures in telemetry/examples/ and check pass/fail behaviour.",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        examples = Path(__file__).resolve().parent / "examples"
        return self_test(examples)

    if not args.paths:
        parser.error("provide JSONL paths or --self-test")

    errors: list[str] = []
    for path in args.paths:
        errors.extend(validate_file(path))
    if errors:
        print("Telemetry validation failed:", file=sys.stderr)
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(f"Telemetry validation passed ({len(args.paths)} file(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
