
import base64
import hashlib
import json
import re
import time
import zlib
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.services.github import get_effective_github_token


GITHUB_API_URL = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"

ALLOWED_PHASES = {
    "patch_tests",
    "post_pr_verification",
}

MAX_WORKFLOW_INPUTS = 25


class RunnerError(RuntimeError):
    """Raised when GitHub Actions dispatch cannot be completed safely."""


def _encode_patch(patch_diff: str | None) -> tuple[str, str, str]:
    """Return compressed patch, SHA-256 and encoding metadata."""

    if patch_diff is None:
        return "", "", "zlib+base64"

    raw = patch_diff.encode("utf-8")

    if not raw:
        raise RunnerError("Patch is empty")

    digest = hashlib.sha256(raw).hexdigest()
    compressed = zlib.compress(raw, level=9)
    encoded = base64.b64encode(compressed).decode("ascii")

    return encoded, digest, "zlib+base64"


def _build_inputs(
    ticket,
    *,
    phase: str,
    run_id: str,
    patch_diff: str | None,
) -> dict[str, str]:
    if phase not in ALLOWED_PHASES:
        raise RunnerError("Unsupported CI execution phase")

    if not run_id or len(run_id) > 100:
        raise RunnerError("Invalid execution correlation ID")

    if phase == "patch_tests" and patch_diff is None:
        raise RunnerError("Patch testing requires a patch")

    if phase == "post_pr_verification" and patch_diff is not None:
        raise RunnerError("Post-PR verification must use the committed repository state")

    if phase == "patch_tests":
        patch_b64, patch_sha256, patch_encoding = _encode_patch(patch_diff)
        resulting_commit_sha = ""
    else:
        patch_b64, patch_sha256, patch_encoding = "", "", ""
        resulting_commit_sha = str(ticket.resulting_commit_sha or "")
        if not resulting_commit_sha:
            raise RunnerError("Post-PR verification requires the approved commit")

    inputs = {
        "ticket_id": str(ticket.id),
        "phase": phase,
        "run_id": run_id,
        "repository": str(ticket.repository),
        "repository_url": str(ticket.repository_url),
        "base_branch": str(ticket.base_branch or ""),
        "base_commit_sha": str(ticket.base_commit_sha or ""),
        "resulting_commit_sha": resulting_commit_sha,
        "patch_encoding": patch_encoding,
        "patch_b64": patch_b64,
        "patch_sha256": patch_sha256,
    }

    if len(inputs) > MAX_WORKFLOW_INPUTS:
        raise RunnerError("Workflow input count exceeds GitHub's limit")

    return inputs


def _parse_github_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _matching_run(runs: object, *, ref: str, started_at: datetime) -> dict | None:
    """Pick the workflow run created for this dispatch window."""

    if not isinstance(runs, list):
        return None

    threshold = started_at - timedelta(seconds=20)
    matches: list[tuple[datetime, dict]] = []

    for run in runs:
        if not isinstance(run, dict):
            continue
        if run.get("event") not in {None, "workflow_dispatch"}:
            continue
        if run.get("head_branch") not in {None, ref}:
            continue
        run_id = run.get("id")
        created = _parse_github_time(run.get("created_at"))
        if not isinstance(run_id, int) or run_id <= 0 or created is None or created < threshold:
            continue
        matches.append((created, run))

    if not matches:
        return None

    matches.sort(key=lambda item: item[0])
    return matches[-1][1]


def _run_from_payload(run: dict) -> dict:
    workflow_run_id = run.get("id") or run.get("workflow_run_id")
    run_url = run.get("url") or run.get("run_url")
    html_url = run.get("html_url")
    if not isinstance(workflow_run_id, int) or workflow_run_id <= 0:
        raise RunnerError("GitHub did not return a valid workflow run ID")
    if not isinstance(run_url, str) or not run_url.startswith("https://api.github.com/"):
        run_url = f"https://api.github.com/repos/{settings.bughound_actions_repository.strip()}/actions/runs/{workflow_run_id}"
    if not isinstance(html_url, str) or not html_url.startswith("https://github.com/"):
        repository = settings.bughound_actions_repository.strip()
        html_url = f"https://github.com/{repository}/actions/runs/{workflow_run_id}"
    return {
        "workflow_run_id": workflow_run_id,
        "run_url": run_url,
        "html_url": html_url,
    }


def _locate_dispatched_run(
    client: httpx.Client,
    *,
    headers: dict[str, str],
    repository: str,
    workflow: str,
    ref: str,
    started_at: datetime,
) -> dict:
    """Find the run after GitHub accepts a dispatch without returning its ID."""

    endpoint = (
        f"{GITHUB_API_URL}/repos/{repository}/actions/workflows/"
        f"{quote(workflow, safe='')}/runs"
    )
    last_error = "GitHub accepted the dispatch but no workflow run could be correlated"

    for attempt in range(5):
        try:
            response = client.get(
                endpoint,
                params={"event": "workflow_dispatch", "branch": ref, "per_page": 10},
                headers=headers,
            )
        except httpx.HTTPError:
            last_error = "GitHub Actions run lookup failed"
        else:
            if response.status_code == 200:
                try:
                    payload = response.json()
                except ValueError:
                    payload = {}
                runs = payload.get("workflow_runs") if isinstance(payload, dict) else None
                match = _matching_run(runs, ref=ref, started_at=started_at)
                if match is not None:
                    return _run_from_payload(match)
            else:
                last_error = f"GitHub Actions run lookup failed with HTTP {response.status_code}"

        if attempt < 4:
            time.sleep(2)

    raise RunnerError(last_error)


def dispatch(
    ticket,
    *,
    phase: str,
    run_id: str,
    patch_diff: str | None = None,
    token: str | None = None,
) -> dict:
    """Dispatch an isolated GitHub Actions workflow execution."""

    effective_token = (token or get_effective_github_token(ticket=ticket) or "").strip()
    if not effective_token:
        raise RunnerError(
            "GitHub Actions credentials are not configured"
        )

    repository = settings.bughound_actions_repository.strip()

    if not re.fullmatch(
        r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",
        repository,
    ):
        raise RunnerError("Invalid BugHound Actions repository")

    inputs = _build_inputs(
        ticket,
        phase=phase,
        run_id=run_id,
        patch_diff=patch_diff,
    )

    body = {
        "ref": settings.bughound_actions_ref,
        "inputs": inputs,
        "return_run_details": True,
    }

    serialized_body = json.dumps(
        body,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")

    if len(serialized_body) > settings.github_actions_max_dispatch_bytes:
        raise RunnerError(
            "Compressed workflow payload exceeds the configured size limit"
        )

    workflow = quote(
        settings.bughound_actions_workflow,
        safe="",
    )

    endpoint = (
        f"{GITHUB_API_URL}/repos/{repository}"
        f"/actions/workflows/{workflow}/dispatches"
    )

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {effective_token}",
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
        "Content-Type": "application/json",
    }

    started_at = datetime.now(timezone.utc)

    def _post(client: httpx.Client, payload: dict) -> httpx.Response:
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        if len(raw) > settings.github_actions_max_dispatch_bytes:
            raise RunnerError("Compressed workflow payload exceeds the configured size limit")
        return client.post(endpoint, content=raw, headers=headers), raw

    try:
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            response, serialized_body = _post(client, body)
            if response.status_code == 422 and "return_run_details" in body:
                response, serialized_body = _post(
                    client,
                    {key: value for key, value in body.items() if key != "return_run_details"},
                )

            if response.status_code == 200:
                try:
                    result = _run_from_payload(response.json())
                except (RunnerError, ValueError):
                    result = _locate_dispatched_run(
                        client,
                        headers=headers,
                        repository=repository,
                        workflow=settings.bughound_actions_workflow,
                        ref=settings.bughound_actions_ref,
                        started_at=started_at,
                    )
            elif response.status_code == 204:
                result = _locate_dispatched_run(
                    client,
                    headers=headers,
                    repository=repository,
                    workflow=settings.bughound_actions_workflow,
                    ref=settings.bughound_actions_ref,
                    started_at=started_at,
                )
            else:
                detail = (response.text or "").strip().replace("\n", " ")[:300]
                raise RunnerError(
                    f"GitHub Actions dispatch failed with HTTP {response.status_code}: {detail}"
                )

    except RunnerError:
        raise
    except (httpx.HTTPError, ValueError):
        raise RunnerError("GitHub Actions dispatch request failed") from None

    return {
        "run_id": run_id,
        "workflow_run_id": result["workflow_run_id"],
        "run_url": result["run_url"],
        "html_url": result["html_url"],
        "accepted": True,
        "payload_bytes": len(serialized_body),
        "patch_sha256": inputs["patch_sha256"],
    }
