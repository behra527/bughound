import base64
import re
from urllib.parse import quote, urlsplit

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.system_settings import read_system_setting


class GitHubError(RuntimeError):
    pass


def parse_repository_url(repository_url: str) -> str:
    parsed = urlsplit(repository_url.strip())
    segments = [part for part in parsed.path.strip("/").split("/") if part]
    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or parsed.port is not None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or len(segments) != 2
    ):
        raise HTTPException(status_code=422, detail="Use a canonical public GitHub URL: https://github.com/owner/repository")
    owner, name = segments
    name = name.removesuffix(".git")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", name):
        raise HTTPException(status_code=422, detail="Invalid GitHub owner or repository name")
    if owner in {".", ".."} or name in {".", ".."}:
        raise HTTPException(status_code=422, detail="Invalid GitHub repository path")
    return f"{owner}/{name}".lower()


def get_effective_github_token(ticket=None, db: Session | None = None) -> str:
    custom = getattr(ticket, "github_token", None) if ticket is not None else None
    if custom and str(custom).strip():
        return str(custom).strip()
    stored = read_system_setting("github_token", db)
    if stored:
        return stored
    return (settings.github_token or settings.github_actions_token or "").strip()


def ensure_authorized(repository: str, *, write: bool = False, token: str | None = None) -> None:
    allowed = settings.authorized_repository_set
    supplied = (token or "").strip()
    # Only a token supplied for this repository may skip the allowlist.
    # The server-wide GitHub token must not.
    if not supplied and allowed and "*" not in allowed and repository.lower() not in allowed:
        raise HTTPException(status_code=403, detail="Repository is not in the server's AUTHORIZED_REPOSITORIES allowlist")
    if write and not (supplied or get_effective_github_token()):
        raise HTTPException(status_code=503, detail="GitHub write authorization is not configured")


class GitHubClient:
    def __init__(self, token: str | None = None) -> None:
        self.token = token.strip() if token else get_effective_github_token()
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        self.client = httpx.Client(base_url="https://api.github.com", headers=headers, timeout=30, follow_redirects=False)

    def close(self) -> None:
        self.client.close()

    def _request(self, method: str, path: str, *, body: dict | None = None, params: dict | None = None):
        try:
            response = self.client.request(method, path, json=body, params=params)
        except httpx.HTTPError as error:
            raise GitHubError(f"GitHub {method} {path} failed: {error}") from error
        if response.status_code >= 400:
            detail = (response.text or "").strip().replace("\n", " ")[:500]
            raise GitHubError(
                f"GitHub {method} {path} failed (HTTP {response.status_code}): {detail}"
            )
        if response.status_code == 204 or not response.content:
            return {}
        try:
            return response.json()
        except ValueError as error:
            raise GitHubError(f"GitHub {method} {path} returned invalid JSON") from error

    def _get(self, path: str, params: dict | None = None):
        return self._request("GET", path, params=params)

    def _post(self, path: str, body: dict):
        return self._request("POST", path, body=body)

    def _patch(self, path: str, body: dict):
        return self._request("PATCH", path, body=body)

    def inspect_repository(self, repository: str, *, custom_token: str | None = None) -> dict:
        ensure_authorized(repository, token=custom_token)
        metadata = self._get(f"/repos/{repository}")
        if metadata.get("private") and not self.token:
            raise GitHubError("Only public repositories are supported without an authorized token")
        branch = metadata.get("default_branch")
        if not branch:
            raise GitHubError("GitHub repository has no default branch")
        commits = self._get(f"/repos/{repository}/commits", {"sha": branch, "per_page": 10})
        if not isinstance(commits, list):
            raise GitHubError("GitHub did not return commit history")
        ref = self._get(f"/repos/{repository}/git/ref/heads/{quote(branch, safe='')}")
        commit_sha = ref["object"]["sha"]
        tree_sha = self._get(f"/repos/{repository}/git/commits/{commit_sha}")["tree"]["sha"]
        tree = self._get(f"/repos/{repository}/git/trees/{tree_sha}", {"recursive": "1"})
        if not isinstance(tree, dict):
            raise GitHubError("GitHub returned an invalid file tree")
        paths = [
            item["path"]
            for item in tree.get("tree", [])
            if isinstance(item, dict) and item.get("type") == "blob" and isinstance(item.get("path"), str)
        ]
        return {
            "repository": repository,
            "default_branch": branch,
            "commit_sha": commit_sha,
            "commits": [
                {"sha": item.get("sha"), "message": item.get("commit", {}).get("message", "")[:500]}
                for item in commits
                if isinstance(item, dict)
            ],
            "paths": paths[:5000],
            "tree_truncated": bool(tree.get("truncated")),
        }

    def get_text_file(self, repository: str, path: str, ref: str) -> str:
        response = self._get(f"/repos/{repository}/contents/{quote(path, safe='/')}", {"ref": ref})
        if response.get("type") != "file" or response.get("encoding") != "base64":
            raise GitHubError(f"{path} is not a regular text file")
        if int(response.get("size", 0)) > 40_000:
            raise GitHubError(f"{path} exceeds the 40 KB analysis limit")
        try:
            content = base64.b64decode(response["content"], validate=False).decode("utf-8")
        except (KeyError, UnicodeDecodeError, ValueError) as error:
            raise GitHubError(f"{path} is not UTF-8 text") from error
        return content[:40_000]

    def _use_write_token(self, ticket) -> None:
        custom_token = getattr(ticket, "github_token", None)
        token = (str(custom_token).strip() if custom_token else "") or (self.token or "") or get_effective_github_token(ticket=ticket)
        ensure_authorized(ticket.repository, write=True, token=str(custom_token).strip() if custom_token else None)
        if not token:
            raise GitHubError("GitHub write authorization is not configured")
        if token != (self.token or ""):
            self.token = token
            self.client.headers["Authorization"] = f"Bearer {token}"

    def _ensure_branch(self, repository: str, branch: str, sha: str) -> None:
        try:
            self._post(
                f"/repos/{repository}/git/refs",
                {"ref": f"refs/heads/{branch}", "sha": sha},
            )
        except GitHubError as error:
            message = str(error).lower()
            if "422" not in message and "already exists" not in message:
                raise
            self._patch(
                f"/repos/{repository}/git/refs/heads/{quote(branch, safe='/')}",
                {"sha": sha, "force": True},
            )

    def _open_pull_request(self, ticket, branch: str, base: str) -> dict:
        owner = ticket.repository.split("/", 1)[0]
        existing = self._get(
            f"/repos/{ticket.repository}/pulls",
            {"head": f"{owner}:{branch}", "state": "open"},
        )
        if isinstance(existing, list) and existing:
            pull = existing[0]
        else:
            pull = self._post(
                f"/repos/{ticket.repository}/pulls",
                {
                    "title": f"Fix T-{ticket.id}: {ticket.title[:160]}",
                    "head": branch,
                    "base": base,
                    "body": (
                        f"Approved BugHound patch for ticket T-{ticket.id}.\n\n"
                        "Automated merge is disabled; repository checks and maintainers must review this PR.\n\n"
                        f"{ticket.description}"
                    ),
                },
            )
        if not isinstance(pull, dict) or not pull.get("html_url") or not pull.get("number"):
            raise GitHubError("GitHub did not return a pull request URL")
        return pull

    def create_pull_request(self, ticket, files: list[dict]) -> dict:
        self._use_write_token(ticket)
        if not files:
            raise GitHubError("Approval has no patch files to commit")
        for item in files:
            content = item.get("content")
            if not isinstance(content, str) or "\x00" in content:
                raise GitHubError(f"Patch file is not valid UTF-8 text: {item.get('path')}")
        base = ticket.base_branch
        current_ref = self._get(f"/repos/{ticket.repository}/git/ref/heads/{quote(base, safe='/')}")
        if current_ref.get("object", {}).get("sha") != ticket.base_commit_sha:
            raise GitHubError("The repository default branch changed after analysis; rerun the workflow before approval")
        base_commit = self._get(f"/repos/{ticket.repository}/git/commits/{ticket.base_commit_sha}")
        tree = self._post(
            f"/repos/{ticket.repository}/git/trees",
            {
                "base_tree": base_commit["tree"]["sha"],
                "tree": [
                    {"path": item["path"], "mode": "100644", "type": "blob", "content": item["content"]}
                    for item in files
                ],
            },
        )
        branch = f"bughound/ticket-{ticket.id}-{ticket.base_commit_sha[:7]}"
        commit = self._post(
            f"/repos/{ticket.repository}/git/commits",
            {
                "message": f"fix: resolve ticket T-{ticket.id} - {ticket.title[:100]}",
                "tree": tree["sha"],
                "parents": [ticket.base_commit_sha],
            },
        )
        self._ensure_branch(ticket.repository, branch, commit["sha"])
        pull = self._open_pull_request(ticket, branch, base)
        return {"branch": branch, "commit_sha": commit["sha"], "pr_url": pull["html_url"], "pr_number": pull["number"]}
