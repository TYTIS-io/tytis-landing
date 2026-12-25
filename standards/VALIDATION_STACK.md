# Validation stack

Checks are split by cost. Workers run Tier 1 before pushing. Pull requests run Tier 2. The expensive matrix runs on the release path. Mutation testing is on-demand.

A repo overlay may keep `mypy` instead of the `Pyright` default. It may not drop a tier.

## Python

Default tools: `uv`, `Ruff`, `Pyright` (or `mypy` when the overlay says so), `import-linter`, `Semgrep`, `Gitleaks`, `pytest`, `Hypothesis`, `Schemathesis`, `Playwright`, `pytest-benchmark`, `mutmut`, `pip-audit`, Dependabot.

## TypeScript

Default tools: `Biome` or `Prettier` for format, `ESLint` or `Biome` for lint, `TypeScript`, `dependency-cruiser`, `Semgrep`, `Gitleaks`, `Vitest`, `fast-check`, `Schemathesis`, `Playwright`, `Tinybench`, `Stryker`, `npm audit`, Dependabot.

Pick one formatter and one linter in the overlay. Do not run two formatters.

## Tier 1 — Worker local

Run on the changed files before pushing.

| Check | Python | TypeScript |
| :--- | :--- | :--- |
| Format | `ruff format` | `biome format` or `prettier` |
| Lint | `ruff check` | `eslint` or `biome lint` |
| Types | `pyright` or `mypy` | `tsc --noEmit` |
| Invariants | `python scripts/check_invariants.py` | same |
| Unit tests | `pytest` on the affected tests | `vitest` on the affected tests |

## Tier 2 — PR CI (fast)

Runs on every pull request. Target: minutes, not the full matrix.

- Format and lint
- Static types
- `scripts/check_invariants.py`
- `Gitleaks`
- High/Critical dependency audit (`pip-audit` or `npm audit`)
- Lightweight SAST (`Semgrep` CI rules)
- Check-weakening guard (fail if tests, thresholds, or required jobs were removed or skipped)
- Structured JSON validation summary uploaded as an artifact

`concurrency.cancel-in-progress: true`. Cache dependencies.

## Tier 3 — Release (`develop` → `prod`, or `workflow_dispatch`)

Batched expensive matrix. Not on every pull request into `develop`. Small `main`-only repos may run this on `workflow_dispatch` or on a release tag.

- Full unit and integration suite
- `Hypothesis` / `fast-check`
- `Schemathesis` against the API contract when one exists
- `Playwright` for user-visible flows
- `pytest-benchmark` / `Tinybench` when the overlay names a budget
- `import-linter` / `dependency-cruiser`
- OS matrix the product actually ships on
- Structured test report artifact

## On-demand / opt-in

- `mutmut` (Python) and `Stryker` (TypeScript)
- Full Semgrep rule packs beyond the CI set
- Analytics and retrospectives over telemetry

Do not add these to Tier 2.
