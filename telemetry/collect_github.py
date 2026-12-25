#!/usr/bin/env python3
"""Collect passive GitHub engineering-process telemetry as schema-valid JSONL.

Zero LLM cost. Live mode uses `gh api` when available, otherwise the GitHub
REST API via the Python standard library. Fixture mode reads recorded payloads
and never talks to GitHub.

    python3 telemetry/collect_github.py --repo owner/name --since 2026-12-01 \\
        --out telemetry/events.jsonl
    python3 telemetry/collect_github.py --repo owner/name \\
        --fixture-dir tests/fixtures/github --out /tmp/events.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

_TELEMETRY_DIR = Path(__file__).resolve().parent
if str(_TELEMETRY_DIR) not in sys.path:
    sys.path.insert(0, str(_TELEMETRY_DIR))

from common import (  # noqa: E402
    SecretRejected,
    duration_ms,
    envelope,
    failure_fingerprint,
    instruction_version_from,
    is_on_or_after,
    normalize_timestamp,
    parse_since,
    sanitize_text,
    stable_event_id,
    utc_now,
    write_jsonl,
)

API_ROOT = "https://api.github.com"
BUGBOT_MARKERS = ("bugbot", "cursor bot", "cursor[bot]", "cursor-com")
ISSUE_LINK = re.compile(r"\b(?:Closes|Refs)\s+#(\d+)\b", re.IGNORECASE)
REVERT_TITLE = re.compile(r"^Revert\b", re.IGNORECASE)
REVERT_BODY = re.compile(
    r"(?im)^(?:This reverts commit [0-9a-f]{7,40}\b|"
    r"Reverts (?:[\w.-]+/[\w.-]+)?#(\d+)\b)"
)
REVERT_NUMBER = re.compile(
    r"(?:Reverts (?:[\w.-]+/[\w.-]+)?#|Revert \"[^\"]*#?)(\d+)",
    re.IGNORECASE,
)
CORRECTIVE_LINK = re.compile(
    r"\b(?:Corrective(?:\s+PR)?\s+for|Fixes regression from|"
    r"Hotfix for|Post-merge fix for)\s+#(\d+)\b",
    re.IGNORECASE,
)
STAGE_VALUES = frozenset({"tier1", "tier2", "tier3", "on_demand"})
BOT_LOGINS = frozenset(
    {
        "dependabot[bot]",
        "dependabot",
        "github-actions[bot]",
        "renovate[bot]",
        "renovate",
    }
)


class CollectorError(RuntimeError):
    pass


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _as_list(payload: Any) -> list[Any]:
    if payload is None:
        return []
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in (
            "items",
            "workflow_runs",
            "check_runs",
            "jobs",
            "reviews",
            "comments",
        ):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def _keyed_lists(path: Path) -> dict[str, list[Any]]:
    if not path.is_file():
        return {}
    payload = _load_json(path)
    if isinstance(payload, dict) and not any(
        key in payload for key in ("items", "workflow_runs", "check_runs", "jobs")
    ):
        grouped: dict[str, list[Any]] = {}
        for key, value in payload.items():
            grouped[str(key)] = _as_list(value)
        return grouped
    grouped = {}
    for item in _as_list(payload):
        if not isinstance(item, dict):
            continue
        number = (
            item.get("pull_request_number")
            or item.get("number")
            or item.get("run_id")
            or _pr_number_from_url(
                item.get("pull_request_url") or item.get("html_url") or ""
            )
        )
        if number is None:
            continue
        grouped.setdefault(str(number), []).append(item)
    return grouped


def _pr_number_from_url(url: str) -> int | None:
    parts = url.rstrip("/").split("/")
    if len(parts) >= 2 and parts[-2] in {"pull", "pulls", "issues"}:
        try:
            return int(parts[-1])
        except ValueError:
            return None
    return None


def workflow_runs_path(repo: str, since_value: str | None) -> str:
    params = {"per_page": "100"}
    if since_value:
        date = since_value.strip()[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            params["created"] = f">={date}"
    query = urllib.parse.urlencode(params)
    return f"/repos/{repo}/actions/runs?{query}"


class FixtureClient:
    def __init__(self, fixture_dir: Path) -> None:
        self.fixture_dir = fixture_dir
        if not fixture_dir.is_dir():
            raise CollectorError(f"fixture dir not found: {fixture_dir}")

    def pulls(self) -> list[dict[str, Any]]:
        path = self.fixture_dir / "pulls.json"
        if not path.is_file():
            raise CollectorError(f"missing {path}")
        return [item for item in _as_list(_load_json(path)) if isinstance(item, dict)]

    def pull(self, number: int) -> dict[str, Any]:
        for item in self.pulls():
            if item.get("number") == number:
                return item
        return {}

    def reviews(self, number: int) -> list[dict[str, Any]]:
        return [
            item
            for item in _keyed_lists(self.fixture_dir / "reviews.json").get(
                str(number), []
            )
            if isinstance(item, dict)
        ]

    def review_comments(self, number: int) -> list[dict[str, Any]]:
        return [
            item
            for item in _keyed_lists(self.fixture_dir / "review_comments.json").get(
                str(number), []
            )
            if isinstance(item, dict)
        ]

    def issue_comments(self, number: int) -> list[dict[str, Any]]:
        return [
            item
            for item in _keyed_lists(self.fixture_dir / "issue_comments.json").get(
                str(number), []
            )
            if isinstance(item, dict)
        ]

    def workflow_runs(self, since_value: str | None = None) -> list[dict[str, Any]]:
        path = self.fixture_dir / "workflow_runs.json"
        if not path.is_file():
            return []
        runs = [item for item in _as_list(_load_json(path)) if isinstance(item, dict)]
        if not since_value:
            return runs
        since = parse_since(since_value)
        kept: list[dict[str, Any]] = []
        for run in runs:
            stamp = run.get("created_at") or run.get("updated_at")
            if is_on_or_after(stamp if isinstance(stamp, str) else None, since):
                kept.append(run)
        return kept

    def workflow_jobs(self, run_id: int) -> list[dict[str, Any]]:
        return [
            item
            for item in _keyed_lists(self.fixture_dir / "workflow_jobs.json").get(
                str(run_id), []
            )
            if isinstance(item, dict)
        ]

    def pull_commits(self, number: int) -> list[dict[str, Any]]:
        return [
            item
            for item in _keyed_lists(self.fixture_dir / "pull_commits.json").get(
                str(number), []
            )
            if isinstance(item, dict)
        ]

    def issue_timeline(self, number: int) -> list[dict[str, Any]]:
        return [
            item
            for item in _keyed_lists(self.fixture_dir / "issue_timeline.json").get(
                str(number), []
            )
            if isinstance(item, dict)
        ]

    def stage_overrides(self) -> dict[str, str]:
        path = self.fixture_dir / "workflow_stages.json"
        if not path.is_file():
            return {}
        payload = _load_json(path)
        return _normalize_stage_overrides(payload)

    def instruction_root(self) -> Path:
        return self.fixture_dir


class LiveClient:
    def __init__(self, repo: str) -> None:
        self.repo = repo
        self.token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        self.use_gh = _gh_available()

    def pulls(self) -> list[dict[str, Any]]:
        return self._get_list(
            f"/repos/{self.repo}/pulls?state=all&sort=updated&direction=desc&per_page=100"
        )

    def pull(self, number: int) -> dict[str, Any]:
        payload = self._get(f"/repos/{self.repo}/pulls/{number}")
        return payload if isinstance(payload, dict) else {}

    def reviews(self, number: int) -> list[dict[str, Any]]:
        return self._get_list(f"/repos/{self.repo}/pulls/{number}/reviews?per_page=100")

    def review_comments(self, number: int) -> list[dict[str, Any]]:
        return self._get_list(
            f"/repos/{self.repo}/pulls/{number}/comments?per_page=100"
        )

    def issue_comments(self, number: int) -> list[dict[str, Any]]:
        return self._get_list(
            f"/repos/{self.repo}/issues/{number}/comments?per_page=100"
        )

    def workflow_runs(self, since_value: str | None = None) -> list[dict[str, Any]]:
        return self._get_list(workflow_runs_path(self.repo, since_value))

    def workflow_jobs(self, run_id: int) -> list[dict[str, Any]]:
        return self._get_list(
            f"/repos/{self.repo}/actions/runs/{run_id}/jobs?per_page=100"
        )

    def pull_commits(self, number: int) -> list[dict[str, Any]]:
        return self._get_list(f"/repos/{self.repo}/pulls/{number}/commits?per_page=100")

    def issue_timeline(self, number: int) -> list[dict[str, Any]]:
        return self._get_list(
            f"/repos/{self.repo}/issues/{number}/timeline?per_page=100"
        )

    def stage_overrides(self) -> dict[str, str]:
        for candidate in (
            Path.cwd() / ".bootstrap-telemetry.json",
            Path.cwd() / "telemetry" / "workflow_stages.json",
        ):
            if candidate.is_file():
                return _normalize_stage_overrides(_load_json(candidate))
        return {}

    def instruction_root(self) -> Path:
        return Path.cwd()

    def _get_list(self, path: str) -> list[dict[str, Any]]:
        payload = self._get(path, paginate=True)
        return [item for item in _as_list(payload) if isinstance(item, dict)]

    def _get(self, path: str, paginate: bool = False) -> Any:
        if self.use_gh:
            return self._gh_api(path, paginate=paginate)
        return self._stdlib_api(path, paginate=paginate)

    def _gh_api(self, path: str, paginate: bool) -> Any:
        command = ["gh", "api", "-H", "Accept: application/vnd.github+json"]
        if paginate:
            command.append("--paginate")
        command.append(path)
        env = os.environ.copy()
        if self.token and "GH_TOKEN" not in env and "GITHUB_TOKEN" not in env:
            env["GH_TOKEN"] = self.token
        result = subprocess.run(
            command, capture_output=True, text=True, env=env, check=False
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip() or "no stderr"
            raise CollectorError(f"gh api request failed: {detail}")
        text = result.stdout.strip()
        if not text:
            return []
        if paginate:
            return _parse_paginated_json(text)
        return json.loads(text)

    def _stdlib_api(self, path: str, paginate: bool) -> Any:
        url = path if path.startswith("http") else f"{API_ROOT}{path}"
        collected: list[Any] = []
        first: Any = None
        while url:
            request = urllib.request.Request(
                url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "bootstrap-telemetry-collector",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            if self.token:
                request.add_header("Authorization", f"Bearer {self.token}")
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    body = response.read().decode("utf-8")
                    link = response.headers.get("Link", "")
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", errors="replace").strip()
                except OSError:
                    detail = ""
                suffix = f": {detail}" if detail else ""
                raise CollectorError(f"GitHub API HTTP {exc.code}{suffix}") from None
            except urllib.error.URLError as exc:
                raise CollectorError(
                    f"GitHub API request failed: {exc.reason}"
                ) from None
            payload = json.loads(body) if body else []
            if not paginate:
                return payload
            if first is None:
                first = payload
            if isinstance(payload, list):
                collected.extend(payload)
            else:
                collected.extend(_as_list(payload))
            next_url = _next_link(link)
            if next_url is None:
                break
            url = next_url
        if isinstance(first, dict):
            merged = dict(first)
            for key in ("workflow_runs", "items", "check_runs", "jobs"):
                if key in merged:
                    merged[key] = collected
                    return merged
        return collected


def _gh_available() -> bool:
    try:
        result = subprocess.run(
            ["gh", "--version"], capture_output=True, text=True, check=False
        )
    except OSError:
        return False
    return result.returncode == 0


def _parse_paginated_json(text: str) -> Any:
    text = text.strip()
    if not text:
        return []
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    items: list[Any] = []
    decoder = json.JSONDecoder()
    index = 0
    while index < len(text):
        while index < len(text) and text[index].isspace():
            index += 1
        if index >= len(text):
            break
        payload, offset = decoder.raw_decode(text, index)
        if isinstance(payload, list):
            items.extend(payload)
        else:
            items.extend(_as_list(payload) or [payload])
        index = offset
    return items


def _next_link(link_header: str) -> str | None:
    for part in link_header.split(","):
        section = part.strip()
        if 'rel="next"' not in section:
            continue
        start = section.find("<")
        end = section.find(">")
        if start != -1 and end != -1:
            return section[start + 1 : end]
    return None


def _login(user: Any) -> str:
    if isinstance(user, dict):
        return str(user.get("login") or "")
    return ""


def github_event_id_parts(
    repo: str,
    github_event: str,
    github_action: str | None,
    *,
    pull_request_number: int | None = None,
    issue_number: int | None = None,
    run_id: object = None,
    label: str | None = None,
    review: object = None,
    assignee: str | None = None,
    sender: str | None = None,
    extra: object = None,
) -> tuple[object, ...]:
    """Stable identity for a github.event row.

    Distinct run ids, labels, reviews, assignees, and senders must not collide.
    """
    return (
        repo,
        "github.event",
        github_event,
        github_action,
        pull_request_number,
        issue_number,
        run_id,
        label,
        review,
        assignee,
        sender,
        extra,
    )


def _is_bugbot(user: Any, body: str | None = None) -> bool:
    login = _login(user).lower()
    blob = f"{login} {(body or '').lower()}"
    return any(marker in blob for marker in BUGBOT_MARKERS)


def _is_bot_login(login: str) -> bool:
    lowered = login.lower()
    if lowered in BOT_LOGINS:
        return True
    return lowered.endswith("[bot]") and "dependabot" in lowered


def _linked_issue_numbers(pull: dict[str, Any]) -> list[int]:
    blob = f"{pull.get('title') or ''}\n{pull.get('body') or ''}"
    numbers: list[int] = []
    for match in ISSUE_LINK.finditer(blob):
        value = int(match.group(1))
        if value not in numbers:
            numbers.append(value)
    return numbers


def _task_id(repo: str, pull: dict[str, Any]) -> str:
    issues = _linked_issue_numbers(pull)
    if issues:
        return f"{repo}#issue-{issues[0]}"
    return f"{repo}#pr-{pull.get('number')}"


def _final_outcome(pull: dict[str, Any]) -> str | None:
    if pull.get("merged_at") or pull.get("merged") is True:
        return "merged"
    if pull.get("state") == "closed":
        return "abandoned"
    return None


def _correction_category(body: str | None, state: str | None) -> str:
    text = (body or "").lower()
    if "nit" in text:
        return "nit"
    if "test" in text:
        return "test"
    if "contract" in text or "layers.md" in text:
        return "contract"
    if "scope" in text:
        return "scope"
    if (
        (state or "").upper() == "CHANGES_REQUESTED"
        or "defect" in text
        or "bug" in text
    ):
        return "defect"
    return "other"


def _workflow_status(conclusion: str | None, status: str | None) -> str:
    value = (conclusion or status or "").lower()
    if value in {"success", "neutral"}:
        return "pass"
    if value in {"skipped", "cancelled", "canceled"}:
        return "skip"
    if value in {"failure", "timed_out", "action_required", "startup_failure"}:
        return "fail"
    if value in {"", "queued", "in_progress", "pending", "waiting"}:
        return "skip"
    return "error"


def _normalize_stage_overrides(payload: Any) -> dict[str, str]:
    raw = payload
    if isinstance(payload, dict) and isinstance(payload.get("workflow_stages"), dict):
        raw = payload["workflow_stages"]
    if not isinstance(raw, dict):
        return {}
    overrides: dict[str, str] = {}
    for key, value in raw.items():
        stage = str(value)
        if stage in STAGE_VALUES:
            overrides[str(key).strip().lower()] = stage
    return overrides


def _stage_for_workflow(
    name: str | None,
    overrides: dict[str, str] | None = None,
    path: str | None = None,
) -> str:
    lowered = (name or "").strip().lower()
    path_name = Path(path or "").name.lower()
    mapping = overrides or {}
    for key in (lowered, path_name, Path(path_name).stem.lower()):
        if key and key in mapping:
            return mapping[key]
    if (
        "release" in lowered
        or lowered in {"tests", "test"}
        or path_name in {"test.yml", "test.yaml", "tests.yml", "tests.yaml"}
        or "tier3" in lowered
    ):
        return "tier3"
    if "telemetry" in lowered or "hygiene" in lowered:
        return "on_demand"
    if any(token in lowered for token in ("tier1", "local", "pre-commit", "precommit")):
        return "tier1"
    return "tier2"


def _commit_attempts(
    client: FixtureClient | LiveClient,
    pull: dict[str, Any],
    commits: list[dict[str, Any]],
) -> int:
    count = pull.get("commits")
    if isinstance(count, int) and count >= 1:
        return count
    number = pull.get("number")
    if isinstance(number, int):
        detail = client.pull(number)
        detail_count = detail.get("commits") if isinstance(detail, dict) else None
        if isinstance(detail_count, int) and detail_count >= 1:
            return detail_count
    return max(1, len(commits) or 1)


def collect_events(
    client: FixtureClient | LiveClient,
    repo: str,
    since_value: str | None,
    instruction_version: str | None,
) -> list[dict[str, Any]]:
    since = parse_since(since_value)
    events: list[dict[str, Any]] = []
    pulls = client.pulls()
    pulls_by_number = {
        int(pull["number"]): pull
        for pull in pulls
        if isinstance(pull.get("number"), int)
    }
    merged_by_number = {
        number: pull
        for number, pull in pulls_by_number.items()
        if pull.get("merged_at") or pull.get("merged")
    }
    task_ids = {
        number: _task_id(repo, pull) for number, pull in pulls_by_number.items()
    }
    overrides = client.stage_overrides()
    pulls_by_sha, pulls_by_ref = _index_pull_heads(pulls)

    for pull in pulls:
        updated = pull.get("updated_at") or pull.get("created_at")
        if not is_on_or_after(updated, since):
            continue
        events.extend(
            _events_for_pull(
                client,
                repo,
                pull,
                instruction_version,
                merged_by_number,
                task_ids,
            )
        )

    for run in client.workflow_runs(since_value):
        stamp = run.get("created_at") or run.get("updated_at")
        if not is_on_or_after(stamp, since):
            continue
        events.extend(
            _events_for_workflow(
                client,
                repo,
                run,
                instruction_version,
                task_ids,
                overrides,
                pulls_by_sha,
                pulls_by_ref,
            )
        )

    events.sort(
        key=lambda item: (item.get("occurred_at") or "", item.get("event_id") or "")
    )
    return events


def _events_for_pull(
    client: FixtureClient | LiveClient,
    repo: str,
    pull: dict[str, Any],
    instruction_version: str | None,
    merged_by_number: dict[int, dict[str, Any]],
    task_ids: dict[int, str],
) -> list[dict[str, Any]]:
    number = int(pull["number"])
    task_id = task_ids.get(number) or _task_id(repo, pull)
    issue_numbers = _linked_issue_numbers(pull)
    issue_number = issue_numbers[0] if issue_numbers else None
    created = normalize_timestamp(pull.get("created_at")) or utc_now()
    finished = normalize_timestamp(pull.get("merged_at") or pull.get("closed_at"))
    commits = client.pull_commits(number)
    attempts = _commit_attempts(client, pull, commits)
    reviews = client.reviews(number)
    review_comments = client.review_comments(number)
    issue_comments = client.issue_comments(number)
    timeline = client.issue_timeline(number)
    sender = _login(pull.get("user"))
    base = pull.get("base") or {}
    head = pull.get("head") or {}
    events: list[dict[str, Any]] = []

    trajectory = envelope(
        event_id=stable_event_id(
            repo, "task.trajectory", number, pull.get("created_at")
        ),
        event_type="task.trajectory",
        occurred_at=created,
        repo=repo,
        instruction_version=instruction_version,
    )
    trajectory.update(
        {
            "task_id": task_id,
            "instruction_version": instruction_version or "unpinned+no-agents",
            "agent_provider": None,
            "model_version": None,
            "session_id": None,
            "base_commit": (base.get("sha") if isinstance(base, dict) else None)
            or "unknown",
            "branch": (head.get("ref") if isinstance(head, dict) else None)
            or "unknown",
            "started_at": created,
            "finished_at": finished,
            "final_outcome": _final_outcome(pull),
            "attempts": attempts,
            "tokens": None,
            "cost": None,
            "pull_request_number": number,
            "issue_number": issue_number,
        }
    )
    events.append(trajectory)

    opened = _github_event(
        repo,
        instruction_version,
        occurred_at=created,
        github_event="pull_request",
        github_action="opened",
        pull_request_number=number,
        issue_number=issue_number,
        stable_parts=github_event_id_parts(
            repo,
            "pull_request",
            "opened",
            pull_request_number=number,
            issue_number=issue_number,
            sender=sender,
        ),
    )
    events.append(opened)
    if finished:
        events.append(
            _github_event(
                repo,
                instruction_version,
                occurred_at=finished,
                github_event="pull_request",
                github_action="closed",
                pull_request_number=number,
                issue_number=issue_number,
                stable_parts=github_event_id_parts(
                    repo,
                    "pull_request",
                    "closed",
                    pull_request_number=number,
                    issue_number=issue_number,
                    sender=sender,
                ),
            )
        )

    for review in reviews:
        events.extend(
            _correction_from_review(repo, task_id, number, review, instruction_version)
        )
        events.extend(
            _github_events_from_review(
                repo, instruction_version, number, issue_number, review
            )
        )
    events.extend(
        _github_events_from_timeline(
            repo, instruction_version, number, issue_number, timeline
        )
    )
    for comment in review_comments:
        events.extend(
            _correction_from_comment(
                repo,
                task_id,
                number,
                comment,
                instruction_version,
                source_hint="review",
            )
        )
    for comment in issue_comments:
        events.extend(
            _correction_from_comment(
                repo, task_id, number, comment, instruction_version, source_hint="pr"
            )
        )

    events.extend(
        _post_merge_outcomes(
            client,
            repo,
            task_id,
            pull,
            instruction_version,
            merged_by_number,
            task_ids,
        )
    )
    return events


def _label_name(payload: Any) -> str:
    if isinstance(payload, dict):
        return str(payload.get("name") or "")
    if isinstance(payload, str):
        return payload
    return ""


def _assignee_login(payload: Any) -> str:
    if isinstance(payload, dict):
        return _login(payload)
    if isinstance(payload, str):
        return payload
    return ""


def _github_events_from_review(
    repo: str,
    instruction_version: str | None,
    number: int,
    issue_number: int | None,
    review: dict[str, Any],
) -> list[dict[str, Any]]:
    review_id = review.get("id")
    sender = _login(review.get("user"))
    occurred = (
        normalize_timestamp(review.get("submitted_at") or review.get("submittedAt"))
        or utc_now()
    )
    state = str(review.get("state") or "submitted").lower() or "submitted"
    return [
        _github_event(
            repo,
            instruction_version,
            occurred_at=occurred,
            github_event="pull_request_review",
            github_action=state,
            pull_request_number=number,
            issue_number=issue_number,
            stable_parts=github_event_id_parts(
                repo,
                "pull_request_review",
                state,
                pull_request_number=number,
                issue_number=issue_number,
                review=review_id,
                sender=sender,
            ),
        )
    ]


_TIMELINE_GITHUB_EVENTS = frozenset(
    {"labeled", "unlabeled", "assigned", "unassigned"}
)


def _github_events_from_timeline(
    repo: str,
    instruction_version: str | None,
    number: int,
    issue_number: int | None,
    timeline: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for item in timeline:
        action = str(item.get("event") or "")
        if action not in _TIMELINE_GITHUB_EVENTS:
            continue
        occurred = (
            normalize_timestamp(
                item.get("created_at")
                or item.get("submitted_at")
                or item.get("createdAt")
            )
            or utc_now()
        )
        label = _label_name(item.get("label"))
        assignee = _assignee_login(item.get("assignee"))
        sender = _login(item.get("actor") or item.get("user"))
        events.append(
            _github_event(
                repo,
                instruction_version,
                occurred_at=occurred,
                github_event="pull_request",
                github_action=action,
                pull_request_number=number,
                issue_number=issue_number,
                stable_parts=github_event_id_parts(
                    repo,
                    "pull_request",
                    action,
                    pull_request_number=number,
                    issue_number=issue_number,
                    label=label or None,
                    assignee=assignee or None,
                    sender=sender or None,
                    extra=item.get("id"),
                ),
            )
        )
    return events


def _github_event(
    repo: str,
    instruction_version: str | None,
    *,
    occurred_at: str,
    github_event: str,
    github_action: str | None,
    pull_request_number: int | None = None,
    issue_number: int | None = None,
    workflow_name: str | None = None,
    workflow_conclusion: str | None = None,
    stable_parts: tuple[object, ...],
) -> dict[str, Any]:
    event = envelope(
        event_id=stable_event_id(*stable_parts),
        event_type="github.event",
        occurred_at=occurred_at,
        repo=repo,
        instruction_version=instruction_version,
    )
    event.update(
        {
            "github_event": github_event,
            "github_action": github_action,
            "issue_number": issue_number,
            "pull_request_number": pull_request_number,
            "workflow_name": workflow_name,
            "workflow_conclusion": workflow_conclusion,
        }
    )
    return event


def _correction_from_review(
    repo: str,
    task_id: str,
    number: int,
    review: dict[str, Any],
    instruction_version: str | None,
) -> list[dict[str, Any]]:
    state = str(review.get("state") or "")
    body = review.get("body") or ""
    if state.upper() in {"APPROVED", "PENDING"} and not body.strip():
        return []
    if state.upper() == "COMMENTED" and not body.strip():
        return []
    occurred = (
        normalize_timestamp(review.get("submitted_at") or review.get("submittedAt"))
        or utc_now()
    )
    source = "bugbot" if _is_bugbot(review.get("user"), body) else "review"
    rationale = sanitize_text(body, limit=400)
    review_id = review.get("id")
    sender = _login(review.get("user"))
    event = envelope(
        event_id=stable_event_id(
            repo, "correction.recorded", "review", number, review_id, sender
        ),
        event_type="correction.recorded",
        occurred_at=occurred,
        repo=repo,
        instruction_version=instruction_version,
    )
    event.update(
        {
            "task_id": task_id,
            "source": source,
            "ref": str(review_id or f"pr-{number}"),
            "sanitized_patch": None,
            "correction_category": _correction_category(body, state),
            "rationale": rationale,
            "rationale_kind": "explicit" if rationale else "inferred",
            "pull_request_number": number,
            "review_id": str(review_id) if review_id is not None else None,
            "correction_kind": "review_round",
        }
    )
    return [event]


def _correction_from_comment(
    repo: str,
    task_id: str,
    number: int,
    comment: dict[str, Any],
    instruction_version: str | None,
    source_hint: str,
) -> list[dict[str, Any]]:
    body = comment.get("body") or ""
    user = comment.get("user")
    bugbot = _is_bugbot(user, body)
    if not bugbot and source_hint == "pr" and not _looks_like_correction(body):
        return []
    occurred = normalize_timestamp(comment.get("created_at")) or utc_now()
    source = "bugbot" if bugbot else source_hint
    rationale = sanitize_text(body, limit=400)
    review_id = comment.get("pull_request_review_id")
    sender = _login(user)
    event = envelope(
        event_id=stable_event_id(
            repo,
            "correction.recorded",
            source,
            number,
            comment.get("id"),
            review_id,
            sender,
        ),
        event_type="correction.recorded",
        occurred_at=occurred,
        repo=repo,
        instruction_version=instruction_version,
    )
    event.update(
        {
            "task_id": task_id,
            "source": source,
            "ref": str(comment.get("id") or f"pr-{number}"),
            "sanitized_patch": None,
            "correction_category": _correction_category(body, None),
            "rationale": rationale,
            "rationale_kind": "explicit" if rationale else "inferred",
            "pull_request_number": number,
            "review_id": str(review_id) if review_id is not None else None,
            "correction_kind": "inline_comment",
        }
    )
    return [event]


def _looks_like_correction(body: str) -> bool:
    text = body.lower()
    return any(
        marker in text
        for marker in ("please fix", "defect", "nit:", "must fix", "changes requested")
    )


def _is_revert_pr(pull: dict[str, Any]) -> bool:
    title = str(pull.get("title") or "")
    body = str(pull.get("body") or "")
    if REVERT_TITLE.search(title):
        return True
    return bool(REVERT_BODY.search(body))


def _revert_targets(pull: dict[str, Any]) -> list[int]:
    blob = f"{pull.get('title') or ''}\n{pull.get('body') or ''}"
    numbers: list[int] = []
    for match in REVERT_NUMBER.finditer(blob):
        value = int(match.group(1))
        if value not in numbers:
            numbers.append(value)
    for match in REVERT_BODY.finditer(blob):
        if match.group(1):
            value = int(match.group(1))
            if value not in numbers:
                numbers.append(value)
    return numbers


def _corrective_targets(pull: dict[str, Any]) -> list[int]:
    blob = f"{pull.get('title') or ''}\n{pull.get('body') or ''}"
    numbers: list[int] = []
    for match in CORRECTIVE_LINK.finditer(blob):
        value = int(match.group(1))
        if value not in numbers:
            numbers.append(value)
    return numbers


def _target_task_id(
    repo: str,
    target: int,
    task_ids: dict[int, str],
    merged_by_number: dict[int, dict[str, Any]],
) -> str:
    if target in task_ids:
        return task_ids[target]
    pull = merged_by_number.get(target)
    if pull:
        return _task_id(repo, pull)
    return f"{repo}#pr-{target}"


def _post_merge_outcomes(
    client: FixtureClient | LiveClient,
    repo: str,
    task_id: str,
    pull: dict[str, Any],
    instruction_version: str | None,
    merged_by_number: dict[int, dict[str, Any]],
    task_ids: dict[int, str],
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    occurred = (
        normalize_timestamp(
            pull.get("merged_at") or pull.get("closed_at") or pull.get("updated_at")
        )
        or utc_now()
    )
    number = int(pull["number"])

    if _is_revert_pr(pull):
        targets = [item for item in _revert_targets(pull) if item != number]
        for target in targets:
            event = envelope(
                event_id=stable_event_id(
                    repo, "outcome.post_merge", "rollback", number, target
                ),
                event_type="outcome.post_merge",
                occurred_at=occurred,
                repo=repo,
                instruction_version=instruction_version,
            )
            event.update(
                {
                    "task_id": _target_task_id(
                        repo, target, task_ids, merged_by_number
                    ),
                    "kind": "rollback",
                    "ref": str(number),
                    "notes": sanitize_text(f"revert pull request #{number}", limit=200),
                    "pull_request_number": number,
                }
            )
            events.append(event)

    if pull.get("merged_at"):
        merged_at = normalize_timestamp(pull.get("merged_at"))
        for issue_number in _linked_issue_numbers(pull):
            for item in client.issue_timeline(issue_number):
                if str(item.get("event") or "") != "reopened":
                    continue
                reopened_at = normalize_timestamp(
                    item.get("created_at") or item.get("createdAt")
                )
                if merged_at and reopened_at and reopened_at < merged_at:
                    continue
                event = envelope(
                    event_id=stable_event_id(
                        repo,
                        "outcome.post_merge",
                        "reopened_issue",
                        issue_number,
                        item.get("id") or reopened_at,
                    ),
                    event_type="outcome.post_merge",
                    occurred_at=reopened_at or occurred,
                    repo=repo,
                    instruction_version=instruction_version,
                )
                event.update(
                    {
                        "task_id": f"{repo}#issue-{issue_number}",
                        "kind": "reopened_issue",
                        "ref": str(issue_number),
                        "notes": None,
                        "pull_request_number": number,
                        "issue_number": issue_number,
                    }
                )
                events.append(event)

        parents = [
            target
            for target in _corrective_targets(pull)
            if target != number and target in merged_by_number
        ]
        if parents:
            parent = parents[0]
            parent_merged = normalize_timestamp(
                merged_by_number[parent].get("merged_at")
            )
            this_merged = normalize_timestamp(pull.get("merged_at"))
            if parent_merged and this_merged and this_merged >= parent_merged:
                event = envelope(
                    event_id=stable_event_id(
                        repo, "outcome.post_merge", "corrective_pr", number, parent
                    ),
                    event_type="outcome.post_merge",
                    occurred_at=occurred,
                    repo=repo,
                    instruction_version=instruction_version,
                )
                event.update(
                    {
                        "task_id": _target_task_id(
                            repo, parent, task_ids, merged_by_number
                        ),
                        "kind": "corrective_pr",
                        "ref": str(number),
                        "notes": None,
                        "pull_request_number": number,
                    }
                )
                events.append(event)
    return events


def _failed_job_diagnostics(
    jobs: list[dict[str, Any]],
) -> list[dict[str, str]]:
    failed: list[dict[str, str]] = []
    for job in jobs:
        conclusion = str(job.get("conclusion") or "").lower()
        if conclusion not in {"failure", "timed_out", "startup_failure"}:
            continue
        job_name = str(job.get("name") or "job")
        failed_steps: list[str] = []
        for step in job.get("steps") or []:
            if not isinstance(step, dict):
                continue
            step_conclusion = str(step.get("conclusion") or "").lower()
            if step_conclusion in {"failure", "timed_out"}:
                failed_steps.append(str(step.get("name") or "step"))
        rule = failed_steps[0] if failed_steps else job_name
        message = f"{job_name} {', '.join(failed_steps) or conclusion}"
        failed.append(
            {
                "job": job_name,
                "rule": rule,
                "steps": ", ".join(failed_steps),
                "message": message,
            }
        )
    return failed


def _run_actor_login(run: dict[str, Any]) -> str:
    for key in ("triggering_actor", "actor"):
        login = _login(run.get(key))
        if login:
            return login
    return ""


def _index_pull_heads(
    pulls: list[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    by_sha: dict[str, list[dict[str, Any]]] = {}
    by_ref: dict[str, list[dict[str, Any]]] = {}
    for pull in pulls:
        if not isinstance(pull.get("number"), int):
            continue
        raw_head = pull.get("head")
        head = raw_head if isinstance(raw_head, dict) else {}
        sha = head.get("sha")
        ref = head.get("ref")
        if isinstance(sha, str) and sha:
            by_sha.setdefault(sha, []).append(pull)
        if isinstance(ref, str) and ref:
            by_ref.setdefault(ref, []).append(pull)
    return by_sha, by_ref


def _pick_pull(candidates: list[dict[str, Any]], branch: str | None) -> int | None:
    pool = candidates
    if branch:
        matched = [
            pull
            for pull in candidates
            if isinstance(pull.get("head"), dict) and pull["head"].get("ref") == branch
        ]
        if matched:
            pool = matched
    if not pool:
        return None
    open_ones = [pull for pull in pool if pull.get("state") == "open"]
    ranked = open_ones or pool
    ranked = sorted(ranked, key=lambda pull: int(pull.get("number") or 0), reverse=True)
    number = ranked[0].get("number")
    return number if isinstance(number, int) else None


def _resolve_pr_number(
    run: dict[str, Any],
    pulls_by_sha: dict[str, list[dict[str, Any]]],
    pulls_by_ref: dict[str, list[dict[str, Any]]],
) -> int | None:
    pulls = run.get("pull_requests") or []
    if isinstance(pulls, list) and pulls and isinstance(pulls[0], dict):
        raw_number = pulls[0].get("number")
        if isinstance(raw_number, int):
            return raw_number
    event = str(run.get("event") or "")
    if event == "push":
        return None
    branch = run.get("head_branch")
    branch_name = branch if isinstance(branch, str) and branch else None
    sha = run.get("head_sha")
    if isinstance(sha, str) and sha and sha in pulls_by_sha:
        picked = _pick_pull(pulls_by_sha[sha], branch_name)
        if picked is not None:
            return picked
    if branch_name and branch_name in pulls_by_ref:
        return _pick_pull(pulls_by_ref[branch_name], branch_name)
    return None


def _workflow_task_id(
    repo: str,
    run: dict[str, Any],
    pr_number: int | None,
    task_ids: dict[int, str],
) -> str:
    if isinstance(pr_number, int):
        return task_ids.get(pr_number) or f"{repo}#pr-{pr_number}"
    event = str(run.get("event") or "")
    sha = str(run.get("head_sha") or "")[:12]
    run_id = run.get("id")
    if event == "push":
        suffix = sha or str(run_id)
        return f"{repo}#push-{suffix}"
    return f"{repo}#workflow-{run_id}"


def _events_for_workflow(
    client: FixtureClient | LiveClient,
    repo: str,
    run: dict[str, Any],
    instruction_version: str | None,
    task_ids: dict[int, str],
    overrides: dict[str, str],
    pulls_by_sha: dict[str, list[dict[str, Any]]] | None = None,
    pulls_by_ref: dict[str, list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    occurred = (
        normalize_timestamp(run.get("updated_at") or run.get("created_at")) or utc_now()
    )
    name = str(run.get("name") or "workflow")
    conclusion = run.get("conclusion")
    status = _workflow_status(
        conclusion if isinstance(conclusion, str) else None, run.get("status")
    )
    run_id = run.get("id")
    pr_number = _resolve_pr_number(run, pulls_by_sha or {}, pulls_by_ref or {})
    workflow_event = str(run.get("event") or "") or None
    if pr_number is None and workflow_event == "push":
        github_event = "push"
    else:
        github_event = "workflow_run"
    task_id = _workflow_task_id(repo, run, pr_number, task_ids)
    actor = _run_actor_login(run)
    bot_run = _is_bot_login(actor)
    events = [
        _github_event(
            repo,
            instruction_version,
            occurred_at=occurred,
            github_event=github_event,
            github_action="completed",
            pull_request_number=pr_number,
            workflow_name=name,
            workflow_conclusion=conclusion if isinstance(conclusion, str) else None,
            stable_parts=github_event_id_parts(
                repo,
                github_event,
                "completed",
                pull_request_number=pr_number,
                run_id=run_id,
                sender=actor,
            ),
        )
    ]
    started = run.get("run_started_at") or run.get("created_at")
    finished = run.get("updated_at")
    fingerprint = None
    failure_category = None
    rule = None
    tool = name
    file = None
    failed_jobs: list[str] = []
    failed_steps: list[str] = []
    if status in {"fail", "error"}:
        jobs: list[dict[str, Any]] = []
        if isinstance(run_id, int):
            jobs = client.workflow_jobs(run_id)
        diagnostics = _failed_job_diagnostics(jobs)
        if diagnostics:
            failed_jobs = [item["job"] for item in diagnostics]
            failed_steps = [
                step
                for item in diagnostics
                for step in (item["steps"].split(", ") if item["steps"] else [])
            ]
            rule = ", ".join(item["rule"] for item in diagnostics)
            file = ", ".join(failed_jobs)
            failure_category = "ci"
            message = "; ".join(item["message"] for item in diagnostics)
            fingerprint = failure_fingerprint(
                tool, rule, file, message or f"{name} {conclusion or status}"
            )
        else:
            rule = str(conclusion or "workflow")
            failure_category = "ci"
            fingerprint = failure_fingerprint(
                name, rule, None, f"{name} {conclusion or status}"
            )
    path = run.get("path") if isinstance(run.get("path"), str) else None
    validation = envelope(
        event_id=stable_event_id(repo, "validation.completed", "workflow", run_id),
        event_type="validation.completed",
        occurred_at=occurred,
        repo=repo,
        instruction_version=instruction_version,
    )
    validation.update(
        {
            "task_id": task_id,
            "stage": _stage_for_workflow(name, overrides, path),
            "tool": tool,
            "status": status,
            "duration_ms": duration_ms(
                started if isinstance(started, str) else None,
                finished if isinstance(finished, str) else None,
            ),
            "rule": rule,
            "file": file,
            "failure_category": failure_category,
            "failure_fingerprint": fingerprint,
            "exit_code": 0 if status == "pass" else 1,
            "workflow_run_id": run_id,
            "workflow_event": workflow_event,
            "pull_request_number": pr_number,
            "bot_run": bot_run,
            "actor": actor or None,
            "failed_jobs": failed_jobs or None,
            "failed_steps": failed_steps or None,
        }
    )
    events.append(validation)
    return events


def resolve_instruction_version(
    explicit: str | None,
    client: FixtureClient | LiveClient,
    root: Path | None,
) -> str | None:
    if explicit:
        return explicit
    search_roots = []
    if root is not None:
        search_roots.append(root)
    search_roots.append(client.instruction_root())
    search_roots.append(Path.cwd())
    for candidate in search_roots:
        value = instruction_version_from(candidate)
        if value:
            return value
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="Target repository as owner/name")
    parser.add_argument(
        "--since", default=None, help="ISO date or timestamp lower bound"
    )
    parser.add_argument("--out", required=True, type=Path, help="JSONL output path")
    parser.add_argument(
        "--fixture-dir",
        type=Path,
        default=None,
        help="Offline fixture directory. When set, GitHub is not contacted.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Repository root used to read .bootstrap-version and AGENTS.md",
    )
    parser.add_argument(
        "--instruction-version",
        default=None,
        help="Override instruction_version instead of reading .bootstrap-version",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if "/" not in args.repo:
        print("--repo must be owner/name", file=sys.stderr)
        return 2
    try:
        client: FixtureClient | LiveClient
        if args.fixture_dir is not None:
            client = FixtureClient(args.fixture_dir)
        else:
            client = LiveClient(args.repo)
        instruction_version = resolve_instruction_version(
            args.instruction_version, client, args.root
        )
        events = collect_events(client, args.repo, args.since, instruction_version)
        written = write_jsonl(args.out, events, append=False)
    except (CollectorError, SecretRejected, ValueError) as exc:
        print(f"collect_github failed: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {written} event(s) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
