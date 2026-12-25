# Bugbot review rules

Review against `AGENTS.md` and `standards/ENGINEERING_STANDARDS.md`. Report real defects. Skip style that the linter covers.

## Severity

| Severity | What it is | What to do |
| :--- | :--- | :--- |
| **Blocker** | Secret, check weakened, contract drift, missing required proof, security or privacy break | Must be fixed before merge |
| **Defect** | Wrong behaviour, silent error, missing test for changed behaviour | Fix in this pull request when it fits |
| **Nit** | Subjective naming, comment wording, optional cleanup | See nit handling below |

Separate objective defects from subjective nits. Do not treat a nit as a blocker.

## Always flag

- Secrets in code, logs, tests, samples, or docs
- A required check skipped, a threshold lowered, or a test deleted to get green
- Behaviour changed without updating the contract doc the repo names
- Changed behaviour without proof against "Done when"
- A caught error reported as success, or fallback output presented as live
- The pull request leaving the issue's files without saying why

Say how the failure happens, with the input that triggers it.

## Nit handling

Default: small nits that can be fixed in the same pull request stay there. A finding that cannot be fixed there becomes a linked issue.

Repos may override nit handling in `AGENTS.md` or the orchestration overlay. Follow that override.
