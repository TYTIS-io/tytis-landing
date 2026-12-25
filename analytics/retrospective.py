#!/usr/bin/env python3
"""Generate an on-demand Markdown retrospective from telemetry analytics.

    python3 analytics/retrospective.py --analytics telemetry/analytics.json \\
        --out telemetry/retrospective.md
    python3 analytics/retrospective.py --events telemetry \\
        --out telemetry/retrospective.md

Highlights bottlenecks, recurring fingerprints, and candidate harness
improvements with supporting PR or event IDs. Not a scheduled job.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_ANALYTICS_DIR = Path(__file__).resolve().parent
if str(_ANALYTICS_DIR) not in sys.path:
    sys.path.insert(0, str(_ANALYTICS_DIR))

from run_analytics import compute_metrics, load_events  # noqa: E402

EVIDENCE_CAP = 8
TEST_NAME = re.compile(r"(?:^|[\s+./])(test_[A-Za-z0-9_]+)|::")


def _fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    return str(value)


def _cap_list(values: Any, limit: int = EVIDENCE_CAP) -> list[Any]:
    if not isinstance(values, list):
        return []
    return values[:limit]


def cap_evidence(value: Any, limit: int = EVIDENCE_CAP) -> Any:
    if isinstance(value, list):
        capped = [_cap_item(item, limit) for item in value[:limit]]
        if len(value) > limit:
            capped.append(f"... {len(value) - limit} more")
        return capped
    if isinstance(value, dict):
        return {str(key): cap_evidence(item, limit) for key, item in value.items()}
    return value


def _cap_item(value: Any, limit: int) -> Any:
    if isinstance(value, (dict, list)):
        return cap_evidence(value, limit)
    return value


def _generic_pytest_failure(item: dict[str, Any]) -> bool:
    tool = str(item.get("tool") or "").lower()
    fingerprint = str(item.get("failure_fingerprint") or "")
    blob = f"{tool} {fingerprint}".lower()
    if "pytest" not in blob and tool not in {"tests", "test"}:
        return False
    return TEST_NAME.search(fingerprint) is None


def candidate_improvements(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    fingerprints = metrics.get("top_failure_fingerprints") or []
    for item in fingerprints:
        if (item.get("occurrences") or 0) < 2:
            continue
        fingerprint = item.get("failure_fingerprint") or ""
        tool = item.get("tool") or "check"
        if _generic_pytest_failure(item):
            continue
        promotion = "invariant or architecture check"
        tool_l = str(tool).lower()
        fingerprint_l = str(fingerprint).lower()
        if tool_l in {"ruff", "eslint", "biome"} or "ruff" in fingerprint_l:
            promotion = "linter"
        elif "format" in tool_l:
            promotion = "formatter"
        elif "pytest" in tool_l or "test" in tool_l or "pytest" in fingerprint_l:
            promotion = "regression or contract test"
        candidates.append(
            {
                "title": f"Promote recurring {tool} failure into a cheaper check",
                "detail": (
                    f"Fingerprint `{fingerprint}` occurred "
                    f"{item.get('occurrences')} times. "
                    f"Promote the lesson to a {promotion} before adding agent prose."
                ),
                "evidence": {
                    "task_ids": _cap_list(item.get("task_ids") or []),
                    "event_ids": _cap_list(item.get("event_ids") or []),
                },
            }
        )

    rates = metrics.get("validation_failure_rates") or []
    for item in rates:
        rate = item.get("failure_rate") or 0
        if rate < 0.3 or (item.get("runs") or 0) < 2:
            continue
        candidates.append(
            {
                "title": (
                    f"Investigate {item.get('tool')} failures at {item.get('stage')}"
                ),
                "detail": (
                    f"{item.get('tool')} failed {item.get('failures')} "
                    f"of {item.get('runs')} "
                    f"runs (rate {rate}). Tighten the worker Tier 1 loop "
                    "or the fixture that "
                    "reproduces this check."
                ),
                "evidence": cap_evidence(
                    {"stage": item.get("stage"), "tool": item.get("tool")}
                ),
            }
        )

    reviews = metrics.get("review_rounds_per_pr") or {}
    avg_rounds = reviews.get("avg_review_rounds") or 0
    if avg_rounds and avg_rounds >= 2:
        candidates.append(
            {
                "title": "Reduce review rounds before the pull request is opened",
                "detail": (
                    f"Average review rounds per reviewed task is {avg_rounds}. "
                    "Run Bugbot-facing checks locally and keep nits "
                    "inside the overlay cap."
                ),
                "evidence": cap_evidence(reviews),
            }
        )

    repairs = metrics.get("repair_loops") or {}
    if (repairs.get("repairs") or 0) and (repairs.get("successful") or 0) < (
        repairs.get("repairs") or 0
    ):
        candidates.append(
            {
                "title": "Stop repair loops that do not change the fingerprint",
                "detail": (
                    "Some repair attempts did not succeed. "
                    "Honour the early-stop rules: "
                    "repeated fingerprint, unchanged failing files, or the attempt cap."
                ),
                "evidence": cap_evidence(
                    {
                        "early_stop_triggers": metrics.get("early_stop_triggers") or [],
                        "repeated_fingerprint_stops": metrics.get(
                            "repeated_fingerprint_stops"
                        )
                        or [],
                    }
                ),
            }
        )

    versions = metrics.get("by_instruction_version") or []
    if len(versions) >= 2:
        ranked = sorted(
            versions,
            key=lambda item: (
                item.get("validation_pass_rate") is None,
                -(item.get("validation_pass_rate") or 0),
            ),
        )
        best = ranked[0]
        worst = ranked[-1]
        if (best.get("validation_pass_rate") or 0) > (
            worst.get("validation_pass_rate") or 0
        ):
            candidates.append(
                {
                    "title": "Compare harness versions before promoting a standard",
                    "detail": (
                        f"{best.get('instruction_version')} validation pass rate "
                        f"{best.get('validation_pass_rate')} vs "
                        f"{worst.get('instruction_version')} "
                        f"{worst.get('validation_pass_rate')}. "
                        "Keep a held-out set before "
                        "promoting a template or check."
                    ),
                    "evidence": cap_evidence({"best": best, "worst": worst}),
                }
            )
    if not candidates:
        candidates.append(
            {
                "title": "No repeated bottleneck stood out",
                "detail": (
                    "Keep collecting telemetry. Re-run this retrospective "
                    "after the next batch of merged work."
                ),
                "evidence": {},
            }
        )
    return candidates


def render_markdown(metrics: dict[str, Any]) -> str:
    merge = metrics.get("pr_merge_rate") or {}
    ci = metrics.get("ci_pass_rate") or {}
    reviews = metrics.get("review_rounds_per_pr") or {}
    repairs = metrics.get("repair_loops") or {}
    lines = [
        "# Retrospective",
        "",
        "On-demand report from engineering-process telemetry. Not a cron job.",
        "",
        "## Snapshot",
        "",
        f"- PR merge rate: {_fmt(merge.get('merge_rate'))} "
        f"({_fmt(merge.get('merged'))} merged, "
        f"{_fmt(merge.get('abandoned'))} abandoned)",
        f"- CI pass rate: {_fmt(ci.get('pass_rate'))} "
        f"({_fmt(ci.get('passed'))} passed / {_fmt(ci.get('runs'))} completed runs; "
        f"{_fmt(ci.get('skipped'))} skipped or cancelled)",
        "- Average review rounds per reviewed task: "
        f"{_fmt(reviews.get('avg_review_rounds'))}",
        "- Repair success: "
        f"{_fmt(repairs.get('successful'))} / {_fmt(repairs.get('repairs'))}",
        "",
        "## Top bottlenecks",
        "",
    ]
    bottlenecks: list[str] = []
    if (ci.get("pass_rate") is not None) and (ci.get("pass_rate") or 0) < 0.9:
        bottlenecks.append(
            f"CI pass rate is {_fmt(ci.get('pass_rate'))} across "
            f"{_fmt(ci.get('runs'))} Tier 2/3 runs."
        )
    if (reviews.get("avg_review_rounds") or 0) >= 2:
        bottlenecks.append(
            f"Review takes {_fmt(reviews.get('avg_review_rounds'))} rounds on average "
            f"(max {_fmt(reviews.get('max_review_rounds'))})."
        )
    if (repairs.get("max_attempt") or 0) >= 3:
        bottlenecks.append(
            f"Repair loops reached attempt {_fmt(repairs.get('max_attempt'))}."
        )
    rates = metrics.get("validation_failure_rates") or []
    for item in rates[:3]:
        if (item.get("failure_rate") or 0) > 0:
            bottlenecks.append(
                f"{item.get('tool')} at {item.get('stage')} fails at rate "
                f"{item.get('failure_rate')}."
            )
    if not bottlenecks:
        bottlenecks.append("No dominant bottleneck in this window.")
    lines.extend(f"- {item}" for item in bottlenecks)

    lines.extend(["", "## Recurring failure fingerprints", ""])
    fingerprints = metrics.get("top_failure_fingerprints") or []
    if not fingerprints:
        lines.append("None recorded.")
    for item in fingerprints:
        task_ids = (
            ", ".join(str(x) for x in _cap_list(item.get("task_ids") or [])) or "n/a"
        )
        event_ids = (
            ", ".join(str(x) for x in _cap_list(item.get("event_ids") or [])) or "n/a"
        )
        lines.append(
            f"- `{item.get('failure_fingerprint')}` × {item.get('occurrences')} "
            f"(tasks: {task_ids}; events: {event_ids})"
        )

    lines.extend(["", "## Instruction version comparison", ""])
    versions = metrics.get("by_instruction_version") or []
    if not versions:
        lines.append("No instruction_version stamps in this window.")
    for item in versions:
        lines.append(
            f"- `{item.get('instruction_version')}`: "
            f"merge_rate={_fmt(item.get('merge_rate'))}, "
            f"validation_pass_rate={_fmt(item.get('validation_pass_rate'))}, "
            f"repairs={_fmt(item.get('repairs'))}"
        )

    lines.extend(["", "## Candidate harness improvements", ""])
    for index, item in enumerate(candidate_improvements(metrics), start=1):
        evidence = item.get("evidence") or {}
        lines.append(f"{index}. **{item.get('title')}** — {item.get('detail')}")
        if evidence:
            lines.append(
                "   Evidence: `"
                + json.dumps(cap_evidence(evidence), ensure_ascii=True)
                + "`"
            )

    lines.extend(["", "## Supporting event IDs", ""])
    sources = metrics.get("source_event_ids") or []
    if not sources:
        lines.append("None.")
    for item in sources[:20]:
        lines.append(
            f"- `{item.get('event_id')}` {item.get('event_type')} "
            f"{item.get('task_id') or ''} {item.get('occurred_at')}"
        )
    lines.append("")
    return "\n".join(lines)


def load_metrics(args: argparse.Namespace) -> dict[str, Any]:
    if args.analytics:
        return json.loads(Path(args.analytics).read_text(encoding="utf-8"))
    if not args.events:
        raise ValueError("provide --analytics or --events")
    con = load_events(args.events)
    return compute_metrics(con)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--analytics",
        type=Path,
        default=None,
        help="Analytics JSON from run_analytics.py",
    )
    parser.add_argument(
        "--events",
        nargs="+",
        type=Path,
        default=None,
        help="JSONL files or directories; used when --analytics is omitted",
    )
    parser.add_argument("--out", type=Path, required=True, help="Markdown report path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        metrics = load_metrics(args)
        report = render_markdown(metrics)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"retrospective failed: {exc}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
