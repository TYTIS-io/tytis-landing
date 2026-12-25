#!/usr/bin/env python3
"""Shared helpers for telemetry collectors, emitters, and analytics.

Secret patterns match telemetry/validate_events.py. Collectors must never
write a secret value; they redact or reject instead.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_TELEMETRY_DIR = Path(__file__).resolve().parent
if str(_TELEMETRY_DIR) not in sys.path:
    sys.path.insert(0, str(_TELEMETRY_DIR))

from validate_events import SECRET_PATTERNS, validate_event  # noqa: E402

SCHEMA_VERSION = 1
REDACTED = "[redacted]"
ISO_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")
LINE_COL = re.compile(r":\d+(?::\d+)?\b")
HEX_SHA = re.compile(r"\b[0-9a-f]{7,40}\b", re.IGNORECASE)
WHITESPACE = re.compile(r"\s+")
VERSION_LINE = re.compile(r"^version:\s*(\S+)\s*$", re.MULTILINE)


class SecretRejected(ValueError):
    """Raised when a payload still contains a secret after redaction."""


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_timestamp(value: str | None) -> str | None:
    """Return a UTC ISO-8601 timestamp ending in Z, or None."""
    if not value:
        return None
    text = value.strip()
    if ISO_UTC.match(text):
        if "." in text:
            head, frac = text[:-1].split(".", 1)
            frac = "".join(ch for ch in frac if ch.isdigit())[:6]
            return f"{head}.{frac}Z" if frac else f"{head}Z"
        return text
    if text.endswith("+00:00"):
        text = text[: -len("+00:00")] + "Z"
        if ISO_UTC.match(text):
            return text
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    parsed = parsed.astimezone(UTC)
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def contains_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def redact_secrets(text: str) -> str:
    redacted = text
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub(REDACTED, redacted)
    return redacted


def reject_if_secret(payload: Any, context: str = "payload") -> None:
    blob = (
        payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=True)
    )
    if contains_secret(blob):
        raise SecretRejected(f"{context}: secret pattern detected")


def sanitize_text(text: str | None, limit: int | None = 500) -> str | None:
    if text is None:
        return None
    cleaned = redact_secrets(text)
    if contains_secret(cleaned):
        raise SecretRejected("text still contains a secret after redaction")
    cleaned = cleaned.strip()
    if limit is not None and len(cleaned) > limit:
        cleaned = cleaned[: limit - 1] + "…"
    return cleaned or None


def normalize_message(message: str | None) -> str:
    if not message:
        return ""
    text = redact_secrets(message)
    text = LINE_COL.sub(":#", text)
    text = HEX_SHA.sub("<sha>", text)
    text = WHITESPACE.sub(" ", text).strip().lower()
    return text[:240]


def failure_fingerprint(
    tool: str,
    rule: str | None,
    file: str | None,
    message: str | None,
) -> str:
    normalized = normalize_message(message)
    return f"{tool}+{rule or '-'}+{file or '-'}+{normalized or '-'}"


def stable_event_id(*parts: object) -> str:
    material = "|".join("" if part is None else str(part) for part in parts)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]


def parse_bootstrap_version(path: Path) -> str | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    match = VERSION_LINE.search(text)
    if match:
        return match.group(1)
    stripped = text.strip()
    return stripped.splitlines()[0] if stripped else None


def instruction_version_from(root: Path) -> str | None:
    version = parse_bootstrap_version(root / ".bootstrap-version")
    agents = root / "AGENTS.md"
    agents_sha = None
    if agents.is_file():
        agents_sha = hashlib.sha1(agents.read_bytes()).hexdigest()[:12]
    if not version and not agents_sha:
        return None
    return f"{version or 'unpinned'}+{agents_sha or 'no-agents'}"


def envelope(
    *,
    event_id: str,
    event_type: str,
    occurred_at: str,
    repo: str,
    instruction_version: str | None,
) -> dict[str, Any]:
    event: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "event_id": event_id,
        "event_type": event_type,
        "occurred_at": occurred_at,
        "repo": repo,
        "instruction_version": instruction_version,
    }
    return event


def validate_or_raise(event: dict[str, Any], seen_ids: set[str] | None = None) -> None:
    reject_if_secret(event, context=event.get("event_id", "event"))
    validate_event(event, seen_ids if seen_ids is not None else set(), 1)


def write_jsonl(
    path: Path, events: Iterable[dict[str, Any]], append: bool = False
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    if append and path.is_file():
        for existing in read_jsonl(path):
            event_id = existing.get("event_id")
            if isinstance(event_id, str):
                seen.add(event_id)
    mode = "a" if append else "w"
    written = 0
    with path.open(mode, encoding="utf-8") as handle:
        for event in events:
            validate_or_raise(event, seen)
            handle.write(
                json.dumps(event, separators=(",", ":"), ensure_ascii=True) + "\n"
            )
            written += 1
    return written


def append_event(path: Path, event: dict[str, Any]) -> None:
    write_jsonl(path, [event], append=True)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if not path.is_file():
        return events
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        item = json.loads(raw)
        if isinstance(item, dict):
            events.append(item)
    return events


def discover_jsonl(paths: Iterable[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        if path.is_file() and path.suffix == ".jsonl":
            found.append(path)
        elif path.is_dir():
            found.extend(
                sorted(
                    candidate
                    for candidate in path.rglob("*.jsonl")
                    if candidate.is_file() and "examples" not in candidate.parts
                )
            )
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in found:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def parse_since(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return datetime.fromisoformat(text).replace(tzinfo=UTC)
    normalized = normalize_timestamp(text)
    if not normalized:
        raise ValueError(f"invalid --since value: {value}")
    return datetime.fromisoformat(normalized.replace("Z", "+00:00"))


def is_on_or_after(timestamp: str | None, since: datetime | None) -> bool:
    if since is None:
        return True
    normalized = normalize_timestamp(timestamp)
    if not normalized:
        return True
    parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    return parsed >= since


def duration_ms(started: str | None, finished: str | None) -> int:
    start = normalize_timestamp(started)
    end = normalize_timestamp(finished)
    if not start or not end:
        return 0
    delta = datetime.fromisoformat(end.replace("Z", "+00:00")) - datetime.fromisoformat(
        start.replace("Z", "+00:00")
    )
    return max(0, int(delta.total_seconds() * 1000))
