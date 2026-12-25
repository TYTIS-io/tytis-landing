#!/usr/bin/env python3
"""On-demand DuckDB analytics over engineering-process telemetry JSONL.

    python3 analytics/run_analytics.py --events telemetry --out telemetry/analytics.json

Reads one or more JSONL files or directories. Prints a concise summary table
and writes structured JSON. Not a scheduled job.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

try:
    import duckdb
except ImportError:  # pragma: no cover - install path
    print(
        "duckdb is required. Install with: python3 -m pip install duckdb",
        file=sys.stderr,
    )
    raise SystemExit(2) from None

_ROOT = Path(__file__).resolve().parents[1]
_TELEMETRY = _ROOT / "telemetry"
if str(_TELEMETRY) not in sys.path:
    sys.path.insert(0, str(_TELEMETRY))

from common import discover_jsonl  # noqa: E402


def load_events(paths: list[Path]) -> Any:
    files = discover_jsonl(paths)
    if not files:
        raise FileNotFoundError("no JSONL telemetry files found")
    con = duckdb.connect(database=":memory:")
    file_list = [str(path) for path in files]
    con.execute(
        """
        CREATE TABLE events AS
        SELECT * FROM read_json(
            ?,
            format = 'newline_delimited',
            union_by_name = true,
            ignore_errors = false
        )
        """,
        [file_list],
    )
    _ensure_optional_columns(con)
    _normalize_timestamp_columns(con)
    return con


OPTIONAL_COLUMNS = {
    "instruction_version": "VARCHAR",
    "final_outcome": "VARCHAR",
    "finished_at": "VARCHAR",
    "failure_fingerprint": "VARCHAR",
    "stage": "VARCHAR",
    "tool": "VARCHAR",
    "status": "VARCHAR",
    "task_id": "VARCHAR",
    "attempt": "INTEGER",
    "repair_successful": "BOOLEAN",
    "human_intervention": "BOOLEAN",
    "previous_failure": "VARCHAR",
    "early_stop": "BOOLEAN",
    "early_stop_reason": "VARCHAR",
    "bot_run": "BOOLEAN",
    "source": "VARCHAR",
    "ref": "VARCHAR",
    "workflow_event": "VARCHAR",
    "correction_kind": "VARCHAR",
    "review_id": "VARCHAR",
    "pull_request_number": "INTEGER",
    "issue_number": "INTEGER",
    "started_at": "VARCHAR",
}


TIMESTAMP_COLUMNS = ("occurred_at", "started_at", "finished_at")


def _normalize_timestamp_columns(con: duckdb.DuckDBPyConnection) -> None:
    existing = {row[0]: row[1] for row in con.execute("DESCRIBE events").fetchall()}
    for name in TIMESTAMP_COLUMNS:
        sql_type = str(existing.get(name) or "")
        if not sql_type:
            continue
        if "TIMESTAMP" in sql_type.upper() or sql_type.upper() in {"DATE", "TIME"}:
            con.execute(
                f"""
                ALTER TABLE events ALTER {name} TYPE VARCHAR
                USING CASE
                  WHEN {name} IS NULL THEN NULL
                  ELSE strftime({name}, '%Y-%m-%dT%H:%M:%SZ')
                END
                """
            )
        else:
            con.execute(
                f"""
                UPDATE events
                SET {name} = CASE
                  WHEN {name} IS NULL THEN NULL
                  WHEN CAST({name} AS VARCHAR) LIKE '%Z' THEN CAST({name} AS VARCHAR)
                  WHEN CAST({name} AS VARCHAR) LIKE '%+00:00'
                    THEN replace(CAST({name} AS VARCHAR), '+00:00', 'Z')
                  WHEN CAST({name} AS VARCHAR) LIKE '%+00'
                    THEN replace(CAST({name} AS VARCHAR), '+00', 'Z')
                  ELSE CAST({name} AS VARCHAR)
                END
                """
            )


def _ensure_optional_columns(con: duckdb.DuckDBPyConnection) -> None:
    existing = {row[0] for row in con.execute("DESCRIBE events").fetchall()}
    for name, sql_type in OPTIONAL_COLUMNS.items():
        if name not in existing:
            con.execute(f"ALTER TABLE events ADD COLUMN {name} {sql_type}")


def _rows(con: Any, sql: str) -> list[dict[str, Any]]:
    result = con.execute(sql)
    columns = [item[0] for item in result.description]
    out: list[dict[str, Any]] = []
    for row in result.fetchall():
        item = {}
        for key, value in zip(columns, row, strict=True):
            item[key] = _jsonable(value)
        out.append(item)
    return out


def _jsonable(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        stamp = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
        stamp = stamp.astimezone(UTC)
        if stamp.microsecond:
            frac = f"{stamp.microsecond:06d}".rstrip("0")
            return stamp.strftime("%Y-%m-%dT%H:%M:%S") + f".{frac}Z"
        return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    text = str(value)
    if text.endswith("+00:00"):
        return text[: -len("+00:00")].replace(" ", "T") + "Z"
    return text


def compute_metrics(con: Any) -> dict[str, Any]:
    pr_merge = _rows(
        con,
        """
        SELECT
          COUNT(*) AS pull_requests,
          COUNT(*) FILTER (WHERE final_outcome = 'merged') AS merged,
          COUNT(*) FILTER (WHERE final_outcome = 'abandoned') AS abandoned,
          COUNT(*) FILTER (WHERE finished_at IS NULL) AS open,
          ROUND(
            COUNT(*) FILTER (WHERE final_outcome = 'merged')::DOUBLE
              / NULLIF(COUNT(*) FILTER (WHERE finished_at IS NOT NULL), 0),
            3
          ) AS merge_rate
        FROM events
        WHERE event_type = 'task.trajectory'
        """,
    )
    ci_pass = _rows(
        con,
        """
        SELECT
          COUNT(*) FILTER (WHERE status IN ('pass', 'fail', 'error')) AS runs,
          COUNT(*) FILTER (WHERE status = 'pass') AS passed,
          COUNT(*) FILTER (WHERE status IN ('fail', 'error')) AS failed,
          COUNT(*) FILTER (WHERE status = 'skip') AS skipped,
          ROUND(
            COUNT(*) FILTER (WHERE status = 'pass')::DOUBLE
              / NULLIF(
                COUNT(*) FILTER (WHERE status IN ('pass', 'fail', 'error')),
                0
              ),
            3
          ) AS pass_rate
        FROM events
        WHERE event_type = 'validation.completed'
          AND stage IN ('tier2', 'tier3')
          AND COALESCE(bot_run, FALSE) = FALSE
        """,
    )
    ci_pass_bots = _rows(
        con,
        """
        SELECT
          COUNT(*) FILTER (WHERE status IN ('pass', 'fail', 'error')) AS runs,
          COUNT(*) FILTER (WHERE status = 'pass') AS passed,
          COUNT(*) FILTER (WHERE status IN ('fail', 'error')) AS failed,
          COUNT(*) FILTER (WHERE status = 'skip') AS skipped,
          ROUND(
            COUNT(*) FILTER (WHERE status = 'pass')::DOUBLE
              / NULLIF(
                COUNT(*) FILTER (WHERE status IN ('pass', 'fail', 'error')),
                0
              ),
            3
          ) AS pass_rate
        FROM events
        WHERE event_type = 'validation.completed'
          AND stage IN ('tier2', 'tier3')
          AND COALESCE(bot_run, FALSE) = TRUE
        """,
    )
    push_ci = _rows(
        con,
        """
        SELECT
          COUNT(*) AS runs,
          COUNT(*) FILTER (WHERE status = 'pass') AS passed,
          COUNT(*) FILTER (WHERE status IN ('fail', 'error')) AS failed
        FROM events
        WHERE event_type = 'validation.completed'
          AND COALESCE(workflow_event, '') = 'push'
          AND pull_request_number IS NULL
        """,
    )
    review_rounds = _rows(
        con,
        """
        WITH per_pr AS (
          SELECT
            task_id,
            COUNT(DISTINCT COALESCE(review_id, ref)) AS rounds
          FROM events
          WHERE event_type = 'correction.recorded'
            AND COALESCE(correction_kind, 'review_round') = 'review_round'
            AND source IN ('review', 'bugbot')
          GROUP BY task_id
        )
        SELECT
          COUNT(*) AS pull_requests_with_reviews,
          ROUND(AVG(rounds), 3) AS avg_review_rounds,
          MAX(rounds) AS max_review_rounds
        FROM per_pr
        """,
    )
    fingerprints = _rows(
        con,
        """
        SELECT
          failure_fingerprint,
          tool,
          COUNT(*) AS occurrences,
          MIN(occurred_at) AS first_seen,
          MAX(occurred_at) AS last_seen,
          LIST(DISTINCT task_id) AS task_ids,
          LIST(DISTINCT event_id) AS event_ids
        FROM events
        WHERE event_type = 'validation.completed'
          AND status IN ('fail', 'error')
          AND failure_fingerprint IS NOT NULL
        GROUP BY failure_fingerprint, tool
        ORDER BY occurrences DESC, last_seen DESC
        LIMIT 10
        """,
    )
    failure_rates = _rows(
        con,
        """
        SELECT
          stage,
          tool,
          COUNT(*) AS runs,
          COUNT(*) FILTER (WHERE status IN ('fail', 'error')) AS failures,
          ROUND(
            COUNT(*) FILTER (WHERE status IN ('fail', 'error'))::DOUBLE
              / NULLIF(COUNT(*), 0),
            3
          ) AS failure_rate
        FROM events
        WHERE event_type = 'validation.completed'
        GROUP BY stage, tool
        ORDER BY failure_rate DESC, runs DESC
        """,
    )
    repairs = _rows(
        con,
        """
        SELECT
          COUNT(*) AS repairs,
          COUNT(*) FILTER (WHERE repair_successful = TRUE) AS successful,
          COUNT(*) FILTER (WHERE human_intervention = TRUE) AS human_intervention,
          COUNT(DISTINCT task_id) AS tasks,
          ROUND(AVG(attempt), 3) AS avg_attempt,
          MAX(attempt) AS max_attempt
        FROM events
        WHERE event_type = 'repair.completed'
        """,
    )
    early_stops = _rows(
        con,
        """
        SELECT
          COALESCE(early_stop_reason, 'inferred') AS reason,
          COUNT(*) AS count,
          LIST(DISTINCT task_id) AS task_ids,
          LIST(DISTINCT event_id) AS event_ids
        FROM events
        WHERE event_type = 'repair.completed'
          AND (
            COALESCE(early_stop, FALSE) = TRUE
            OR (attempt >= 3 AND repair_successful = FALSE)
          )
        GROUP BY 1
        ORDER BY count DESC
        """,
    )
    inferred_repeats = _rows(
        con,
        """
        WITH ordered AS (
          SELECT
            task_id,
            event_id,
            previous_failure,
            repair_successful,
            occurred_at,
            LAG(previous_failure) OVER (
              PARTITION BY task_id ORDER BY occurred_at, event_id
            ) AS prior_failure,
            LAG(repair_successful) OVER (
              PARTITION BY task_id ORDER BY occurred_at, event_id
            ) AS prior_success
          FROM events
          WHERE event_type = 'repair.completed'
        )
        SELECT
          task_id,
          event_id,
          previous_failure
        FROM ordered
        WHERE prior_failure IS NOT NULL
          AND prior_failure = previous_failure
          AND COALESCE(prior_success, FALSE) = FALSE
          AND COALESCE(repair_successful, FALSE) = FALSE
        """,
    )
    by_version = _rows(
        con,
        """
        SELECT
          COALESCE(instruction_version, 'unknown') AS instruction_version,
          COUNT(*) FILTER (WHERE event_type = 'task.trajectory') AS pull_requests,
          COUNT(*) FILTER (
            WHERE event_type = 'task.trajectory' AND final_outcome = 'merged'
          ) AS merged,
          ROUND(
            COUNT(*) FILTER (
              WHERE event_type = 'task.trajectory' AND final_outcome = 'merged'
            )::DOUBLE / NULLIF(
              COUNT(*) FILTER (
                WHERE event_type = 'task.trajectory' AND finished_at IS NOT NULL
              ),
              0
            ),
            3
          ) AS merge_rate,
          COUNT(*) FILTER (WHERE event_type = 'validation.completed') AS validations,
          ROUND(
            COUNT(*) FILTER (
              WHERE event_type = 'validation.completed' AND status = 'pass'
            )::DOUBLE / NULLIF(
              COUNT(*) FILTER (WHERE event_type = 'validation.completed'),
              0
            ),
            3
          ) AS validation_pass_rate,
          COUNT(*) FILTER (WHERE event_type = 'repair.completed') AS repairs
        FROM events
        GROUP BY 1
        ORDER BY 1
        """,
    )
    event_counts = _rows(
        con,
        """
        SELECT event_type, COUNT(*) AS count
        FROM events
        GROUP BY event_type
        ORDER BY event_type
        """,
    )
    return {
        "schema_version": 1,
        "event_counts": event_counts,
        "pr_merge_rate": pr_merge[0] if pr_merge else {},
        "ci_pass_rate": ci_pass[0] if ci_pass else {},
        "ci_pass_rate_bots": ci_pass_bots[0] if ci_pass_bots else {},
        "push_ci_runs": push_ci[0] if push_ci else {},
        "review_rounds_per_pr": review_rounds[0] if review_rounds else {},
        "top_failure_fingerprints": fingerprints,
        "validation_failure_rates": failure_rates,
        "repair_loops": repairs[0] if repairs else {},
        "early_stop_triggers": early_stops,
        "repeated_fingerprint_stops": inferred_repeats,
        "by_instruction_version": by_version,
        "source_event_ids": _rows(
            con,
            """
            SELECT event_id, event_type, task_id, occurred_at
            FROM events
            ORDER BY occurred_at, event_id
            LIMIT 50
            """,
        ),
    }


def render_table(metrics: dict[str, Any]) -> str:
    merge = metrics.get("pr_merge_rate") or {}
    ci = metrics.get("ci_pass_rate") or {}
    reviews = metrics.get("review_rounds_per_pr") or {}
    repairs = metrics.get("repair_loops") or {}
    lines = [
        "metric                         value",
        "-----------------------------  ----------------",
        f"{'PR merge rate':<29}  {merge.get('merge_rate')}",
        f"{'PRs merged / closed':<29}  {merge.get('merged')} / "
        f"{(merge.get('merged') or 0) + (merge.get('abandoned') or 0)}",
        f"{'CI pass rate':<29}  {ci.get('pass_rate')}",
        f"{'CI skipped / cancelled':<29}  {ci.get('skipped')}",
        f"{'avg review rounds / PR':<29}  {reviews.get('avg_review_rounds')}",
        f"{'repair success':<29}  "
        f"{repairs.get('successful')} / {repairs.get('repairs')}",
        f"{'early-stop groups':<29}  {len(metrics.get('early_stop_triggers') or [])}",
        "",
        "top failure fingerprints",
    ]
    fingerprints = metrics.get("top_failure_fingerprints") or []
    if not fingerprints:
        lines.append("  (none)")
    for item in fingerprints[:5]:
        lines.append(f"  {item.get('occurrences')}x  {item.get('failure_fingerprint')}")
    lines.append("")
    lines.append("by instruction_version")
    versions = metrics.get("by_instruction_version") or []
    if not versions:
        lines.append("  (none)")
    for item in versions:
        lines.append(
            "  {instruction_version}: merge_rate={merge_rate} "
            "validation_pass_rate={validation_pass_rate} "
            "repairs={repairs}".format(
                **{
                    k: item.get(k)
                    for k in (
                        "instruction_version",
                        "merge_rate",
                        "validation_pass_rate",
                        "repairs",
                    )
                }
            )
        )
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--events",
        nargs="+",
        type=Path,
        required=True,
        help="JSONL files or directories of telemetry events",
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="Write structured JSON here"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Do not print the summary table",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        con = load_events(args.events)
        metrics = compute_metrics(con)
    except (FileNotFoundError, OSError, duckdb.Error, ValueError) as exc:
        print(f"analytics failed: {exc}", file=sys.stderr)
        return 1
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    if not args.quiet:
        sys.stdout.write(render_table(metrics))
        if args.out:
            print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
