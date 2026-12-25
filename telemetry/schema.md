# Telemetry schema

Versioned, append-only JSONL for engineering-process telemetry. This is not runtime product observability.

`schema_version` is `1`. One JSON object per line. Collect passively. Analyse on demand.

## Envelope

Every event has:

| Field | Type | Notes |
| :--- | :--- | :--- |
| `schema_version` | integer | Must be `1` |
| `event_id` | string | Unique. Duplicates are rejected |
| `event_type` | string | See categories below |
| `occurred_at` | string | UTC ISO-8601 |
| `repo` | string | `owner/name` |

Optional on every event: `instruction_version`, stamped from `.bootstrap-version` plus the git SHA of `AGENTS.md`.

Issue numbers and pull request numbers stay distinct. Collector `task_id` values use `owner/name#issue-N` when the pull request body says `Closes #N` or `Refs #N`, otherwise `owner/name#pr-N`. Non-PR `push` workflow runs use `owner/name#push-<sha>`.

## A. Task trajectories — `task.trajectory`

Stable `task_id` for the issue or owner-given task.

| Field | Required | Notes |
| :--- | :--- | :--- |
| `task_id` | yes | Stable across attempts |
| `instruction_version` | yes | `.bootstrap-version` + `AGENTS.md` SHA |
| `agent_provider` | nullable | Missing or `null` means unknown, not empty string |
| `model_version` | nullable | Same |
| `session_id` | nullable | Same |
| `base_commit` | yes | |
| `branch` | yes | |
| `started_at` | yes | |
| `finished_at` | nullable | `null` while open |
| `final_outcome` | nullable | `accepted`, `merged`, `released`, `handed_off`, `abandoned`, or `null` |
| `attempts` | yes | Integer ≥ 1 |
| `tokens` | nullable | `null` means unknown. `0` means measured zero |
| `cost` | nullable | Same distinction as `tokens` |

## B. Validation — `validation.completed`

| Field | Required | Notes |
| :--- | :--- | :--- |
| `task_id` | yes | |
| `stage` | yes | `tier1`, `tier2`, `tier3`, `on_demand` |
| `tool` | yes | |
| `status` | yes | `pass`, `fail`, `error`, `skip` |
| `duration_ms` | yes | |
| `rule` | nullable | |
| `file` | nullable | |
| `failure_category` | nullable | |
| `failure_fingerprint` | nullable | `tool + rule + file + normalized message`. Failed job and step names belong here, not in `tool` |
| `failed_jobs` | nullable | Job names that failed in the workflow run |
| `failed_steps` | nullable | Step names that failed in the workflow run |

## C. Repair — `repair.completed`

| Field | Required | Notes |
| :--- | :--- | :--- |
| `task_id` | yes | |
| `attempt` | yes | 1 = first repair after the initial attempt |
| `previous_failure` | yes | Fingerprint |
| `previous_commit` | yes | |
| `corrected_commit` | nullable | `null` if the repair did not produce a commit |
| `repair_successful` | yes | Boolean |
| `human_intervention` | yes | Boolean |

## D. Human and reviewer corrections — `correction.recorded`

| Field | Required | Notes |
| :--- | :--- | :--- |
| `task_id` | yes | |
| `source` | yes | `commit`, `pr`, `review`, `bugbot` |
| `ref` | yes | SHA, PR number, or review id |
| `sanitized_patch` | nullable | Include only when the intermediate state would otherwise vanish. Secrets stripped |
| `correction_category` | yes | `defect`, `nit`, `contract`, `test`, `scope`, `other` |
| `rationale` | nullable | |
| `rationale_kind` | yes | `explicit` or `inferred` |

## E. Post-merge / post-release — `outcome.post_merge`, `outcome.post_release`

| Field | Required | Notes |
| :--- | :--- | :--- |
| `task_id` | yes | |
| `kind` | yes | `reopened_issue`, `regression`, `rollback`, `corrective_pr` |
| `ref` | yes | Issue, PR, or release id |
| `notes` | nullable | No secrets, no personal data |

## Passive GitHub capture — `github.event`

`telemetry-collect.yml` may emit a thin `github.event` row (`github_event`, `github_action`, issue/PR/workflow ids). It still uses the envelope.

## Redaction

Do not write secrets, tokens, `.env` values, private keys, or personal data. The validator rejects common secret patterns. Prefer IDs and counts. Sanitize patches before storing them.

## Out of order and duplicates

Consumers sort by `occurred_at`, then `event_id`. Arrival order is not authoritative. The same `event_id` must appear once; the validator fails on duplicates. Collectors should hash a stable key so retries do not mint a second id for the same fact.

## Retention

Keep raw JSONL for 90 days in CI artifacts, longer in the repo only if the owner asks. Aggregates from the DuckDB queries may be kept with the retrospective that produced them. Do not keep sanitized patches after the retrospective unless an issue needs them.

## Nullable metadata

A missing provider field and a JSON `null` are both unknown. Do not coerce unknown tokens or cost to `0`.
