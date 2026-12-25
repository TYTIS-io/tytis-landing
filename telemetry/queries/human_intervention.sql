-- Human intervention: repair rows flagged by a human, plus recorded corrections.

SELECT
  'repair' AS source,
  repo,
  task_id,
  strftime(occurred_at, '%Y-%m-%dT%H:%M:%SZ') AS occurred_at,
  CAST(attempt AS VARCHAR) AS detail
FROM read_json_auto('telemetry/events.jsonl', format = 'newline_delimited')
WHERE event_type = 'repair.completed'
  AND human_intervention = TRUE

UNION ALL

SELECT
  source,
  repo,
  task_id,
  strftime(occurred_at, '%Y-%m-%dT%H:%M:%SZ') AS occurred_at,
  correction_category AS detail
FROM read_json_auto('telemetry/events.jsonl', format = 'newline_delimited')
WHERE event_type = 'correction.recorded'

ORDER BY occurred_at;
