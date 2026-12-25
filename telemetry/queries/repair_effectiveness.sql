-- Repair effectiveness: success rate by attempt number.

SELECT
  repo,
  attempt,
  COUNT(*) AS repairs,
  COUNT(*) FILTER (WHERE repair_successful = TRUE) AS successful,
  COUNT(*) FILTER (WHERE human_intervention = TRUE) AS human_intervention,
  ROUND(
    COUNT(*) FILTER (WHERE repair_successful = TRUE)::DOUBLE / NULLIF(COUNT(*), 0),
    3
  ) AS success_rate
FROM read_json_auto('telemetry/events.jsonl', format = 'newline_delimited')
WHERE event_type = 'repair.completed'
GROUP BY repo, attempt
ORDER BY repo, attempt;
