#!/usr/bin/env python3
"""Require a linked issue unless the pull request is explicitly exempt.

Casual mentions of bootstrap, chore, or maintenance in prose do not exempt a
pull request. Exemption requires either an exempt label or a dedicated
``Issue-link exempt:`` line in the body.

    python scripts/pr_issue_hygiene.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

EXEMPT_LABELS = frozenset(
    {"owner-directed", "bootstrap", "chore", "maintenance"}
)
EXEMPT_LINE = re.compile(r"^Issue-link exempt:\s*\S+", re.IGNORECASE | re.MULTILINE)
ISSUE_LINK = re.compile(r"\b(Closes|Refs)\s+#(\d+)\b", re.IGNORECASE)
API_ROOT = "https://api.github.com"


def is_issue_link_exempt(body: str, labels: list[str]) -> bool:
    if any(str(label).strip().lower() in EXEMPT_LABELS for label in labels):
        return True
    return bool(EXEMPT_LINE.search(body or ""))


def linked_issues(body: str) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []
    seen: set[int] = set()
    for match in ISSUE_LINK.finditer(body or ""):
        number = int(match.group(2))
        if number in seen:
            continue
        seen.add(number)
        found.append((match.group(1).lower(), number))
    return found


def _issue_labels(repo: str, number: int, token: str) -> list[str]:
    request = urllib.request.Request(
        f"{API_ROOT}/repos/{repo}/issues/{number}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "bootstrap-pr-issue-hygiene",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub API HTTP {exc.code} for issue #{number}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub API request failed: {exc.reason}") from None
    labels = payload.get("labels") if isinstance(payload, dict) else []
    names: list[str] = []
    if isinstance(labels, list):
        for item in labels:
            if isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]))
            elif isinstance(item, str):
                names.append(item)
    return names


def evaluate(
    body: str,
    labels: list[str],
    *,
    issue_labels: dict[int, list[str]] | None = None,
) -> str | None:
    """Return an error message, or None when the pull request is hygienic."""
    if is_issue_link_exempt(body, labels):
        return None
    links = linked_issues(body)
    if not links:
        return "Pull request body must say Closes #N or Refs #N."
    if issue_labels is None:
        return None
    for kind, number in links:
        names = issue_labels.get(number) or []
        if kind == "closes" and "ready" not in names and "in-progress" not in names:
            return f"Issue #{number} is missing the ready or in-progress label."
    return None


def _labels_from_env(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def main(argv: list[str] | None = None) -> int:
    del argv
    body = os.environ.get("PR_BODY") or ""
    labels = _labels_from_env(os.environ.get("PR_LABELS") or "")
    if is_issue_link_exempt(body, labels):
        print("Exempt maintenance pull request; issue link not required.")
        return 0
    error = evaluate(body, labels)
    if error:
        print(error, file=sys.stderr)
        return 1
    repo = os.environ.get("GITHUB_REPOSITORY") or os.environ.get("REPO") or ""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if not repo or not token:
        print("GITHUB_REPOSITORY and GITHUB_TOKEN are required.", file=sys.stderr)
        return 2
    issue_label_map: dict[int, list[str]] = {}
    try:
        for _kind, number in linked_issues(body):
            issue_label_map[number] = _issue_labels(repo, number, token)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    error = evaluate(body, labels, issue_labels=issue_label_map)
    if error:
        print(error, file=sys.stderr)
        return 1
    print("Pull request hygiene passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
