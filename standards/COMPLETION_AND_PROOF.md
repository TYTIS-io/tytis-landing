# Completion and proof

"The agent finished replying" is not done. These states are distinct. A later state requires the earlier ones.

## Lifecycle

| State | Meaning | Evidence |
| :--- | :--- | :--- |
| `claimed` | One worker owns the issue | Assignee, `in-progress`, claim comment |
| `in_progress` | Code is being written | Branch `<N>-<slug>` exists |
| `replied` | The agent finished its turn | Chat or run ended. **Not validated.** |
| `validated` | Local or CI checks for this risk level passed | Command output or CI run |
| `pr_open` | Pull request is open with Done-when proof | PR body |
| `reviewed` | Bugbot (and any required human) has reviewed | Review comments read, findings handled |
| `accepted` | Merge rules for this repo are satisfied | Supervisor or owner approval as required |
| `merged` | The pull request is on the working branch | Merge commit or squash on `develop` or `main` |
| `released` | Production has the change and stayed healthy | `prod` merge (or `main` deploy) plus the release checks |

A worker that stops at `replied` leaves a handoff. It does not close the issue.

`Closes #N` means the issue's "Done when" is proven on the merged pull request. Use `Refs #N` when the pull request does not finish the issue.

## Proof table

Use the lightest check that catches the risk.

| Change | Proof |
| :--- | :--- |
| Docs, copy, config values | Links and commands work |
| How it looks | Screenshots, plus a short checklist |
| Behaviour | Tests written from the contract, with real output |
| Agents and providers | One real call with its output, not only a fixture |
| Privacy, security, deletion, roles, money | The same, plus the owner's approval |

Say what you did not check. Label sample or fallback output as such.

## Risk level

The work-item form records `low`, `medium`, or `high`.

| Risk | Typical change | Extra proof |
| :--- | :--- | :--- |
| `low` | Docs, CI, lint, isolated bug with a test | Tier 1 local checks |
| `medium` | Behaviour inside an existing module | Tests from the contract |
| `high` | Contract, auth, data leaving a boundary, migration, money | Tests, real call if a provider is involved, owner approval |

The repo overlay may raise a change to `high`. It may not lower privacy, security, deletion, roles, or money below owner approval unless a dated decision says so.
