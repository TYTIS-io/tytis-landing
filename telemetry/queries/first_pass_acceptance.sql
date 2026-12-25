-- First-pass acceptance: tasks whose trajectory finished with attempts = 1
-- and a successful outcome. On-demand only.

SELECT
  repo,
  COUNT(*) AS tasks,
  COUNT(*) FILTER (
    WHERE attempts = 1
      AND final_outcome IN ('accepted', 'merged', 'released')
  ) AS first_pass,
  ROUND(
    COUNT(*) FILTER (
      WHERE attempts = 1
        AND final_outcome IN ('accepted', 'merged', 'released')
    )::DOUBLE / NULLIF(COUNT(*), 0),
    3
  ) AS first_pass_rate
FROM read_json_auto('telemetry/events.jsonl', format = 'newline_delimited')
WHERE event_type = 'task.trajectory'
GROUP BY repo
ORDER BY repo;
