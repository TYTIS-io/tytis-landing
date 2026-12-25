# tytis-landing overlay on the bootstrap harness recipes.
# Product checks: static `npm run build` into dist/. No Python package and no TypeScript project.
# Analytics and retrospectives are on-demand. Do not add a cron job.

python := "python3"
repo := env_var_or_default("GITHUB_REPOSITORY", "")

check:
    #!/usr/bin/env bash
    set -euo pipefail
    {{python}} scripts/check_invariants.py
    eval "$({{python}} scripts/detect_stack.py --env)"
    if [ "$PYTHON" = "1" ]; then
      if [ "$MANAGER" = "uv" ]; then
        [ "$LINT" = "ruff" ] && uv run ruff check .
        [ "$TYPES" = "mypy" ] && uv run mypy .
        [ "$TYPES" = "pyright" ] && uv run pyright
      else
        [ "$LINT" = "ruff" ] && ruff check .
        [ "$TYPES" = "mypy" ] && mypy .
        [ "$TYPES" = "pyright" ] && pyright
      fi
    else
      echo "No Python package detected; skip Python lint and types."
    fi
    if [ ! -d node_modules ]; then
      npm ci
    fi
    npm run build
    if [ -f tsconfig.json ]; then
      npx tsc --noEmit
    else
      echo "No tsconfig.json; skip tsc."
    fi
    if [ "$FLINT" = "npm-run-lint" ]; then
      npm run lint
    fi
    {{python}} telemetry/validate_events.py --self-test

fmt:
    #!/usr/bin/env bash
    set -euo pipefail
    eval "$({{python}} scripts/detect_stack.py --env)"
    if [ "$FORMAT" = "ruff" ]; then
      if [ "$MANAGER" = "uv" ]; then uv run ruff format .; else ruff format .; fi
    else
      echo "No Python formatter configured; skip ruff format."
    fi
    if [ -f biome.json ] || [ -f biome.jsonc ]; then
      npx biome format --write .
    elif [ -f .prettierrc ] || [ -f .prettierrc.json ] || [ -f prettier.config.js ]; then
      npx prettier --write .
    else
      echo "No JS formatter configured; skip frontend format."
    fi

test:
    #!/usr/bin/env bash
    set -euo pipefail
    eval "$({{python}} scripts/detect_stack.py --env)"
    if [ "$PYTHON" = "1" ]; then
      if [ "$MANAGER" = "uv" ]; then
        uv run pytest -q
      else
        {{python}} -m pytest -q
      fi
    else
      echo "No Python package detected; skip pytest."
    fi
    if [ "$FTEST" = "1" ]; then
      npm test --silent
    else
      echo "No npm test script; skip frontend unit tests."
    fi
    if [ ! -d node_modules ]; then
      npm ci
    fi
    npm run build

test-release:
    #!/usr/bin/env bash
    set -euo pipefail
    just test

telemetry-collect since="":
    #!/usr/bin/env bash
    set -euo pipefail
    mkdir -p telemetry
    repo="{{repo}}"
    if [ -z "$repo" ]; then
      repo="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
    fi
    args=(--repo "$repo" --out telemetry/events.jsonl --root .)
    if [ -n "{{since}}" ]; then
      args+=(--since "{{since}}")
    fi
    if [ -f uv.lock ]; then
      uv run python telemetry/collect_github.py "${args[@]}"
    else
      {{python}} telemetry/collect_github.py "${args[@]}"
    fi

telemetry-validate:
    {{python}} telemetry/validate_events.py telemetry/events.jsonl

analytics:
    {{python}} analytics/run_analytics.py --events telemetry --out telemetry/analytics.json

retrospective:
    {{python}} analytics/retrospective.py --events telemetry --out telemetry/retrospective.md

bootstrap-sync version:
    bash scripts/bootstrap-sync.sh --target . --version {{version}}
