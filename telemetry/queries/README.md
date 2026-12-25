# On-demand DuckDB queries

Run only when asked. These queries read newline-delimited JSON.

```bash
duckdb -c ".read telemetry/queries/first_pass_acceptance.sql"
```

Each file expects events at `telemetry/events.jsonl`. Point the path at the concatenated collect artifacts.

Prefer `python3 analytics/run_analytics.py --events telemetry` for the Phase 2 summary metrics, then `python3 analytics/retrospective.py`. These SQL files remain available for ad-hoc DuckDB sessions.

| Query | Question |
| :--- | :--- |
| `first_pass_acceptance.sql` | How often did a task finish on the first attempt? |
| `human_intervention.sql` | Where did a human or reviewer have to step in? |
| `recurring_failures.sql` | Which failure fingerprints keep coming back? |
| `repair_effectiveness.sql` | Did bounded repair actually fix the fingerprint? |
| `ci_cost_latency.sql` | How long did validation stages take? |
