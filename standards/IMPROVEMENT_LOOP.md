# Improvement loop

Two loops. One is synchronous and bounded. The other is asynchronous and runs only when asked.

## Synchronous: bounded repair

While a pull request is open, the worker repairs failing checks inside the bounds in [ORCHESTRATION.md](ORCHESTRATION.md): one initial attempt, up to three repairs, failure fingerprints, early stop on repeated non-progress, time and cost caps.

Repair changes the code or the test that was wrong. It does not weaken the check.

## Asynchronous: on-demand retrospective

Analytics and retrospectives run when the owner or the supervisor asks. They are not a cron job by default.

When asked:

1. Collect or refresh telemetry (`just telemetry-collect`, `just telemetry-validate`).
2. Run `just analytics` (`analytics/run_analytics.py`) and the DuckDB queries in `telemetry/queries/`.
3. Write a short retrospective with `just retrospective` (`analytics/retrospective.py`): what failed, what humans corrected, what to promote into a cheaper check.
4. Open issues for changes. Do not edit standards in the same breath as the analysis.

## Knowledge promotion

Promote a repeated lesson to the cheapest enforcement that can hold it. Agent prose is last.

1. Formatter
2. Linter
3. Invariant or architecture check
4. Regression or contract test
5. Issue template
6. Agent prose (`AGENTS.md`, Bugbot checklist, standards)

A sentence in `AGENTS.md` is a stopgap until one of the earlier steps can own the rule.

## Held-out evaluation

Before promoting a change to a standard, a template, or a check:

1. Keep a small held-out set of past tasks or diffs the change was not tuned on.
2. Run the current harness and the proposed harness on that set.
3. Promote only if the held-out result is better or equal, and no required check got weaker.

Do not promote on a single anecdote.

## Risk-tiered autonomy

| Level | What may happen without a new owner decision | Examples |
| :--- | :--- | :--- |
| **1** | Autonomous analysis | Read telemetry, draft a retrospective, propose issues |
| **2** | Bounded low-risk validated fixes, with rollback | Docs, lint, a failing test whose contract is already written, a repair inside the attempt cap |
| **3** | Human decision required | Architecture, security, product behaviour, financial spend, anything that weakens a check or redefines acceptance criteria |

Level 2 still follows the repo merge rules. Level 3 waits for the owner.
