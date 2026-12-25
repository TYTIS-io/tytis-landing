-- Recurring failure fingerprints from validation.completed.

SELECT
  repo,
  failure_fingerprint,
  tool,
  rule,
  COUNT(*) AS occurrences,
  strftime(MIN(occurred_at), '%Y-%m-%dT%H:%M:%SZ') AS first_seen,
  strftime(MAX(occurred_at), '%Y-%m-%dT%H:%M:%SZ') AS last_seen
FROM read_json_auto('telemetry/events.jsonl', format = 'newline_delimited')
WHERE event_type = 'validation.completed'
  AND status IN ('fail', 'error')
  AND failure_fingerprint IS NOT NULL
GROUP BY repo, failure_fingerprint, tool, rule
HAVING COUNT(*) > 1
ORDER BY occurrences DESC, last_seen DESC;
