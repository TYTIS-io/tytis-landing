-- CI cost and latency from validation.completed.
-- tokens/cost live on task.trajectory and stay null when unknown.

SELECT
  repo,
  stage,
  tool,
  COUNT(*) AS runs,
  ROUND(AVG(duration_ms), 1) AS avg_duration_ms,
  MAX(duration_ms) AS max_duration_ms,
  COUNT(*) FILTER (WHERE status = 'fail') AS failures
FROM read_json_auto('telemetry/events.jsonl', format = 'newline_delimited')
WHERE event_type = 'validation.completed'
GROUP BY repo, stage, tool
ORDER BY avg_duration_ms DESC;
