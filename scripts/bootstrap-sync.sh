#!/usr/bin/env bash
# Copy pinned harness templates into a target repo and record the pin.
# Idempotent: re-running with the same source and version is a no-op for
# files that already match. Existing files are left alone unless --update
# is set and the file still matches the last synced hash.

set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  scripts/bootstrap-sync.sh --target DIR --version TAG [options]

Options:
  --source DIR     Bootstrap checkout (default: repo that holds this script)
  --target DIR     Adopting repository root
  --version TAG    Pinned tag or version string written to .bootstrap-version
  --mode MODE      new | adopt | update   (default: adopt)
  --dry-run        Print actions without writing
  --force          Overwrite existing files (implies update)

Modes:
  new     Copy every template, standard, telemetry, and analytics file.
  adopt   Copy only files that are missing in the target.
  update  Refresh files whose content still matches the last recorded hash.
EOF
}

SOURCE=""
TARGET=""
VERSION=""
MODE="adopt"
DRY_RUN=0
FORCE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --source) SOURCE="${2:-}"; shift 2 ;;
    --target) TARGET="${2:-}"; shift 2 ;;
    --version) VERSION="${2:-}"; shift 2 ;;
    --mode) MODE="${2:-}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --force) FORCE=1; MODE="update"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [ -z "$TARGET" ] || [ -z "$VERSION" ]; then
  usage
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -z "$SOURCE" ]; then
  SOURCE="$(cd "$SCRIPT_DIR/.." && pwd)"
fi

if [ ! -d "$SOURCE/templates" ] || [ ! -d "$SOURCE/standards" ]; then
  echo "Source does not look like the bootstrap harness: $SOURCE" >&2
  exit 1
fi

mkdir -p "$TARGET"
TARGET="$(cd "$TARGET" && pwd)"
SOURCE="$(cd "$SOURCE" && pwd)"

hash_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

# Map of source path relative to SOURCE -> destination relative to TARGET.
declare -a MAP_SRC=()
declare -a MAP_DST=()

add_map() {
  MAP_SRC+=("$1")
  MAP_DST+=("$2")
}

add_map "templates/AGENTS.md" "AGENTS.md"
add_map "templates/CLAUDE.md" "CLAUDE.md"
add_map "templates/justfile" "justfile"
add_map "templates/.cursor/BUGBOT.md" ".cursor/BUGBOT.md"
add_map "templates/.github/ISSUE_TEMPLATE/work-item.yml" ".github/ISSUE_TEMPLATE/work-item.yml"
add_map "templates/.github/pull_request_template.md" ".github/pull_request_template.md"
add_map "templates/.github/workflows/pr-checks.yml" ".github/workflows/pr-checks.yml"
add_map "templates/.github/workflows/release-tests.yml" ".github/workflows/release-tests.yml"
add_map "templates/.github/workflows/telemetry-collect.yml" ".github/workflows/telemetry-collect.yml"
add_map "templates/.github/workflows/pr-issue-hygiene.yml" ".github/workflows/pr-issue-hygiene.yml"
add_map "templates/scripts/check_invariants.py" "scripts/check_invariants.py"
add_map "templates/scripts/detect_stack.py" "scripts/detect_stack.py"
add_map "templates/scripts/pip_audit_gate.py" "scripts/pip_audit_gate.py"
add_map "templates/scripts/pr_issue_hygiene.py" "scripts/pr_issue_hygiene.py"
add_map "scripts/bootstrap-sync.sh" "scripts/bootstrap-sync.sh"

while IFS= read -r -d '' file; do
  rel="${file#"$SOURCE"/}"
  add_map "$rel" "$rel"
done < <(find "$SOURCE/standards" -type f -print0 | sort -z)

while IFS= read -r -d '' file; do
  rel="${file#"$SOURCE"/}"
  add_map "$rel" "$rel"
done < <(find "$SOURCE/telemetry" -type f -print0 | sort -z)

if [ -d "$SOURCE/analytics" ]; then
  while IFS= read -r -d '' file; do
    rel="${file#"$SOURCE"/}"
    add_map "$rel" "$rel"
  done < <(find "$SOURCE/analytics" -type f -print0 | sort -z)
fi

VERSION_FILE="$TARGET/.bootstrap-version"
EXISTING_MODE=""
declare -A OLD_HASH=()
declare -A OLD_TEMPLATE=()
declare -A LOCAL_KEEP=()
if [ -f "$VERSION_FILE" ]; then
  while IFS= read -r line; do
    case "$line" in
      mode:*)
        EXISTING_MODE="${line#mode:}"
        EXISTING_MODE="${EXISTING_MODE#"${EXISTING_MODE%%[![:space:]]*}"}"
        EXISTING_MODE="${EXISTING_MODE%"${EXISTING_MODE##*[![:space:]]}"}"
        ;;
      hash\ *)
        # hash <sha> <path>
        set -- $line
        OLD_HASH["$3"]="$2"
        ;;
      template\ *)
        # template <sha> <path> — harness source hash at last sync
        set -- $line
        OLD_TEMPLATE["$3"]="$2"
        ;;
      local\ *)
        # local <path>  — adopt-mode overlay kept on the previous sync
        set -- $line
        LOCAL_KEEP["$2"]=1
        ;;
    esac
  done < "$VERSION_FILE"
fi

# --mode update refreshes harness files but must not rewrite the recorded
# adopt/new identity. detect_stack.py and check_invariants.py key off mode.
WRITE_MODE="$MODE"
if [ "$MODE" = "update" ] && [ -n "$EXISTING_MODE" ]; then
  WRITE_MODE="$EXISTING_MODE"
fi
ADOPT_PROTECTED=0
if [ "$EXISTING_MODE" = "adopt" ] || [ "$WRITE_MODE" = "adopt" ]; then
  ADOPT_PROTECTED=1
fi

copied=0
skipped=0
updated=0

for i in "${!MAP_SRC[@]}"; do
  src="$SOURCE/${MAP_SRC[$i]}"
  dst_rel="${MAP_DST[$i]}"
  dst="$TARGET/$dst_rel"
  if [ ! -f "$src" ]; then
    echo "Missing source file: $src" >&2
    exit 1
  fi

  action="copy"
  if [ -f "$dst" ]; then
    if cmp -s "$src" "$dst"; then
      skipped=$((skipped + 1))
      continue
    fi
    if [ "$FORCE" -eq 1 ]; then
      action="overwrite"
    elif [ "$MODE" = "new" ]; then
      action="overwrite"
    elif [ "$MODE" = "update" ]; then
      current="$(hash_file "$dst")"
      recorded="${OLD_HASH[$dst_rel]:-}"
      recorded_template="${OLD_TEMPLATE[$dst_rel]:-}"
      if [ "$ADOPT_PROTECTED" -eq 1 ]; then
        if [ -n "${LOCAL_KEEP[$dst_rel]:-}" ]; then
          echo "keep adopt overlay: $dst_rel"
          skipped=$((skipped + 1))
          continue
        fi
        # Older adopt pins hashed kept overlays as if they were harness files.
        # Refresh only when the destination still matches the last template hash.
        if [ -n "$recorded_template" ] && [ "$current" != "$recorded_template" ]; then
          echo "keep adopt overlay: $dst_rel"
          skipped=$((skipped + 1))
          continue
        fi
        if [ -z "$recorded_template" ] && [ -n "$recorded" ] && [ "$current" = "$recorded" ]; then
          # No template hash on the old pin: keep dest when it is not a harness copy
          # of a file that adopt would have left in place only if it already existed
          # and differed. If dest still equals the last recorded hash but we cannot
          # prove it was a template copy, keep overlay-style docs and recipes.
          case "$dst_rel" in
            AGENTS.md|CLAUDE.md|justfile|.cursor/BUGBOT.md|.github/ISSUE_TEMPLATE/work-item.yml|.github/pull_request_template.md)
              echo "keep adopt overlay: $dst_rel"
              skipped=$((skipped + 1))
              continue
              ;;
          esac
        fi
      fi
      if [ -n "$recorded" ] && [ "$current" = "$recorded" ]; then
        action="update"
      elif [ -n "$recorded_template" ] && [ "$current" = "$recorded_template" ]; then
        action="update"
      else
        echo "keep local override: $dst_rel"
        skipped=$((skipped + 1))
        continue
      fi
    else
      echo "keep existing: $dst_rel"
      skipped=$((skipped + 1))
      continue
    fi
  fi

  if [ "$DRY_RUN" -eq 1 ]; then
    echo "dry-run $action $dst_rel"
  else
    mkdir -p "$(dirname "$dst")"
    cp "$src" "$dst"
    if [ -x "$src" ]; then
      chmod +x "$dst"
    fi
  fi
  if [ "$action" = "copy" ]; then
    copied=$((copied + 1))
  else
    updated=$((updated + 1))
  fi
done

write_version() {
  {
    echo "source: Donnieboi03/bootstrap"
    echo "version: $VERSION"
    echo "mode: $WRITE_MODE"
    echo "synced_at: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    for i in "${!MAP_DST[@]}"; do
      src="$SOURCE/${MAP_SRC[$i]}"
      dst_rel="${MAP_DST[$i]}"
      dst="$TARGET/$dst_rel"
      if [ -f "$dst" ]; then
        if [ -f "$src" ]; then
          echo "template $(hash_file "$src") $dst_rel"
        fi
        if [ "$WRITE_MODE" = "adopt" ] && [ -f "$src" ] && ! cmp -s "$src" "$dst"; then
          echo "local $dst_rel"
        else
          echo "hash $(hash_file "$dst") $dst_rel"
        fi
      fi
    done
  }
}

if [ "$DRY_RUN" -eq 1 ]; then
  echo "dry-run write .bootstrap-version ($VERSION)"
else
  tmp="$(mktemp)"
  write_version > "$tmp"
  if [ -f "$VERSION_FILE" ] && cmp -s "$tmp" "$VERSION_FILE"; then
    rm -f "$tmp"
  else
    # Ignore synced_at when deciding idempotence of content hashes.
    if [ -f "$VERSION_FILE" ]; then
      if diff -q <(grep -v '^synced_at:' "$tmp") <(grep -v '^synced_at:' "$VERSION_FILE") >/dev/null; then
        rm -f "$tmp"
      else
        mv "$tmp" "$VERSION_FILE"
      fi
    else
      mv "$tmp" "$VERSION_FILE"
    fi
  fi
fi

echo "bootstrap-sync $VERSION: copied=$copied updated=$updated skipped=$skipped target=$TARGET"
