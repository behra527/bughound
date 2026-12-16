
import difflib
import hashlib
import logging
import re
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import get_session_factory
from app.models import AgentRun, AuditLog, Ticket
from app.services.agent_schemas import InvestigationReport, ValidationReport
from app.services.github import GitHubClient, GitHubError, ensure_authorized, get_effective_github_token
from app.services.openrouter import ask_json
from app.services.runner import dispatch


SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".java",
    ".go",
    ".rs",
    ".rb",
    ".php",
    ".cs",
    ".c",
    ".h",
    ".cpp",
    ".html",
    ".css",
}

BLOCKED_PATH_PARTS = {
    ".git",
    ".github",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "coverage",
}

MAX_PATCH_FILES = 3
MAX_SOURCE_FILES = 5
MAX_SOURCE_FILE_BYTES = 40_000

logger = logging.getLogger("bughound.workflow")


class WorkflowError(RuntimeError):
    """Raised when an agent workflow operation cannot safely continue."""


def _record_run(
    db: Session,
    ticket_id: int,
    agent: str,
    inputs: dict,
    operation,
) -> tuple[dict, AgentRun]:
    """Persist an agent execution and its input/output."""

    run = AgentRun(
        ticket_id=ticket_id,
        agent_name=agent,
        status="running",
        input_data=inputs,
        started_at=datetime.now(timezone.utc),
    )

    db.add(run)
    db.commit()
    run_id = run.id

    try:
        output = operation()

        run.output_data = output
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)

        db.commit()

        return output, run

    except Exception as error:
        try:
            db.rollback()
            failed = db.get(AgentRun, run_id)
            if failed is not None:
                failed.status = "failed"
                failed.error_message = _error_text(error)
                failed.completed_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            logger.exception("Could not record failed agent run %s", run_id)
        raise


def _audit(
    db: Session,
    ticket_id: int,
    action: str,
    details: dict | None = None,
) -> None:
    """Persist a ticket audit event."""

    db.add(
        AuditLog(
            ticket_id=ticket_id,
            action=action,
            details=details or {},
        )
    )

    db.commit()


def _error_text(error: Exception) -> str:
    detail = getattr(error, "detail", None)
    text = detail if isinstance(detail, str) and detail else str(error)
    return (text or error.__class__.__name__)[:4000]


def _persist_workflow_failure(
    db: Session,
    ticket_id: int,
    error: Exception,
    *,
    stage: str,
    action: str,
) -> None:
    """Record a pipeline failure without leaving the database session unusable."""

    try:
        db.rollback()
    except Exception:
        logger.exception("Could not roll back ticket %s after a workflow error", ticket_id)

    try:
        ticket = db.get(Ticket, ticket_id)
        if ticket is None:
            return
        ticket.status = "workflow_failed"
        ticket.stage = stage
        ticket.error_message = _error_text(error)
        db.commit()
        _audit(db, ticket_id, action, {"error": ticket.error_message})
    except Exception:
        logger.exception("Could not persist workflow failure for ticket %s", ticket_id)


def _coerce_confidence(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.5
    return max(0.0, min(1.0, number))


def _coerce_lines(value):
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return [value]
    if isinstance(value, float) and value.is_integer():
        return [int(value)]
    if isinstance(value, list):
        numbers = []
        for item in value:
            if isinstance(item, bool):
                continue
            if isinstance(item, int):
                numbers.append(item)
            elif isinstance(item, float) and item.is_integer():
                numbers.append(int(item))
            elif isinstance(item, str) and item.strip().isdigit():
                numbers.append(int(item.strip()))
        return numbers or None
    if isinstance(value, dict):
        start = value.get("start", value.get("line"))
        end = value.get("end", start)
        try:
            start_number = int(start)
            end_number = int(end)
        except (TypeError, ValueError):
            return None
        if end_number < start_number:
            start_number, end_number = end_number, start_number
        return list(range(start_number, end_number + 1))[:50] or None
    return None


def _coerce_evidence(items) -> list[dict]:
    if not isinstance(items, list):
        return []
    evidence = []
    for item in items:
        if not isinstance(item, dict):
            continue
        path = item.get("path")
        observation = item.get("observation") or item.get("note") or item.get("reason")
        if not isinstance(path, str) or not path.strip():
            continue
        if not isinstance(observation, str) or not observation.strip():
            continue
        evidence.append(
            {
                "path": path.strip(),
                "lines": _coerce_lines(item.get("lines")),
                "observation": observation.strip(),
            }
        )
    return evidence


def _candidate_paths(paths: list[str]) -> list[str]:
    """Filter repository paths to supported source files."""

    candidates = []

    for path in paths:
        if not isinstance(path, str) or not path:
            continue

        normalized_parts = path.replace("\\", "/").split("/")

        if any(
            part.lower() in BLOCKED_PATH_PARTS
            for part in normalized_parts
        ):
            continue

        if not any(
            path.lower().endswith(extension)
            for extension in SOURCE_EXTENSIONS
        ):
            continue

        candidates.append(path)

        if len(candidates) >= 1500:
            break

    return candidates


def _validate_evidence_references(
    evidence: list,
    source_files: list[dict],
    *,
    agent_name: str,
) -> None:
    """
    Validate that evidence references retrieved source files
    and valid 1-based source line numbers.
    """

    files_by_path = {
        item["path"]: item["content"]
        for item in source_files
        if isinstance(item, dict)
        and isinstance(item.get("path"), str)
        and isinstance(item.get("content"), str)
    }

    for item in evidence:
        if item.path not in files_by_path:
            raise WorkflowError(
                f"{agent_name} referenced a file outside the retrieved "
                f"source evidence: {item.path}"
            )

        if item.lines is None:
            continue

        content = files_by_path[item.path]
        total_lines = len(content.splitlines())

        if isinstance(item.lines, list):
            line_numbers = item.lines
        else:
            line_numbers = [
                int(value)
                for value in re.findall(r"\d+", item.lines)
            ]

        if not line_numbers:
            raise WorkflowError(
                f"{agent_name} returned an invalid line reference "
                f"for {item.path}"
            )

        if any(
            not isinstance(number, int)
            or isinstance(number, bool)
            or number < 1
            or number > total_lines
            for number in line_numbers
        ):
            raise WorkflowError(
                f"{agent_name} referenced line numbers outside "
                f"{item.path} (valid range: 1-{total_lines})"
            )


def _validation_payload(
    bug: dict,
    investigation: dict,
) -> dict:
    """Build the exact payload sent to Agent 2."""

    return {
        "bug": bug,
        "investigation_report": {
            key: value
            for key, value in investigation.items()
            if key != "evidence_files"
        },
        "source_evidence": investigation.get("evidence_files", []),
    }


def _fallback_paths(candidate_paths: list[str], bug: dict) -> list[str]:
    """Choose source files when the model does not return a usable selection."""

    text = " ".join(
        str(bug.get(key, ""))
        for key in ("title", "description", "steps_to_reproduce")
    ).lower()
    words = re.findall(r"[a-z0-9_]{3,}", text)
    scored = []
    for path in candidate_paths:
        lowered = path.lower()
        scored.append((sum(1 for word in words if word in lowered), path))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = [path for score, path in scored if score > 0][:MAX_SOURCE_FILES]
    if chosen:
        return chosen
    preferred = [
        path
        for path in candidate_paths
        if path.lower().endswith((".py", ".js", ".jsx", ".ts", ".tsx"))
    ]
    return (preferred or candidate_paths)[:MAX_SOURCE_FILES]


def _prepare_investigation(raw: dict, files: list[dict]) -> dict:
    if not isinstance(raw, dict):
        raise WorkflowError("Agent 1 returned an invalid investigation report")
    data = dict(raw)
    allowed = {item["path"] for item in files}
    summary = data.get("summary")
    data["summary"] = summary.strip() if isinstance(summary, str) and summary.strip() else "Investigation completed from the retrieved source files."
    cause = data.get("suspected_root_cause")
    data["suspected_root_cause"] = cause.strip() if isinstance(cause, str) and cause.strip() else data["summary"]
    data["confidence"] = _coerce_confidence(data.get("confidence"))
    if data.get("scope_classification") not in {
        "in_scope",
        "feature_not_found",
        "out_of_scope",
        "needs_clarification",
        "insufficient_evidence",
    }:
        data["scope_classification"] = "in_scope"
    reason = data.get("scope_reason")
    data["scope_reason"] = reason.strip() if isinstance(reason, str) else ""
    data["evidence"] = [
        item for item in _coerce_evidence(data.get("evidence"))
        if item["path"] in allowed
    ]
    assumptions = data.get("assumptions")
    data["assumptions"] = [str(item) for item in assumptions if isinstance(item, str)] if isinstance(assumptions, list) else []
    needed = data.get("additional_information_needed")
    data["additional_information_needed"] = [str(item) for item in needed if isinstance(item, str)] if isinstance(needed, list) else []
    return data


def _prepare_validation(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise WorkflowError("Agent 2 returned an invalid validation report")
    data = dict(raw)
    validated = data.get("validated")
    if isinstance(validated, str):
        data["validated"] = validated.strip().lower() in {"1", "true", "yes", "validated"}
    elif not isinstance(validated, bool):
        data["validated"] = False
    data["confidence"] = _coerce_confidence(data.get("confidence"))
    allowed_reasons = {
        "none",
        "feature_not_found",
        "out_of_scope",
        "needs_clarification",
        "insufficient_evidence",
    }
    reason = data.get("rejection_reason") or "none"
    if reason not in allowed_reasons:
        reason = "none" if data["validated"] else "insufficient_evidence"
    data["rejection_reason"] = reason
    data["supporting_evidence"] = _coerce_evidence(data.get("supporting_evidence"))
    data["counterevidence"] = _coerce_evidence(data.get("counterevidence"))
    root_cause = data.get("root_cause")
    data["root_cause"] = root_cause.strip() if isinstance(root_cause, str) and root_cause.strip() else None
    assumptions = data.get("assumptions_to_correct")
    data["assumptions_to_correct"] = [str(item) for item in assumptions if isinstance(item, str)] if isinstance(assumptions, list) else []
    rationale = data.get("rationale")
    data["rationale"] = rationale.strip() if isinstance(rationale, str) and rationale.strip() else "Validation completed against the supplied source files."
    return data


def _evidence_report(
    repository_data: dict,
    bug: dict,
    *,
    token: str | None = None,
    db: Session | None = None,
) -> dict:
    """Agent 1: discover relevant files and investigate the bug."""

    candidate_paths = _candidate_paths(repository_data["paths"])

    if not candidate_paths:
        raise WorkflowError(
            "No supported source files were found in the repository"
        )

    selection = ask_json(
        (
            "You are a software bug investigator. Select up to five existing "
            "source file paths relevant to the user's report. Use only paths "
            "from the supplied tree. Return JSON with keys: "
            "relevant_paths (array of strings), reasoning (string). "
            "Do not propose code changes."
        ),
        {
            "bug": bug,
            "repository": repository_data["repository"],
            "branch": repository_data["default_branch"],
            "recent_commits": repository_data["commits"],
            "candidate_paths": candidate_paths,
        },
        max_tokens=1200,
        db=db,
    )

    relevant_paths = selection.get("relevant_paths") if isinstance(selection, dict) else None
    if not isinstance(relevant_paths, list):
        relevant_paths = []

    allowed_paths = set(candidate_paths)

    selected = list(
        dict.fromkeys(
            path
            for path in relevant_paths
            if isinstance(path, str) and path in allowed_paths
        )
    )[:MAX_SOURCE_FILES]

    if not selected:
        selected = _fallback_paths(candidate_paths, bug)

    client = GitHubClient(token=token)
    files = []
    skipped = []

    try:
        for path in selected:
            try:
                content = client.get_text_file(
                    repository_data["repository"],
                    path,
                    repository_data["commit_sha"],
                )
            except GitHubError as error:
                skipped.append(f"{path}: {error}")
                continue

            if not isinstance(content, str):
                skipped.append(f"{path}: invalid content")
                continue

            if len(content.encode("utf-8")) > MAX_SOURCE_FILE_BYTES:
                skipped.append(f"{path}: exceeds the size limit")
                continue

            files.append({"path": path, "content": content})
    finally:
        client.close()

    if not files:
        detail = "; ".join(skipped)[:1000]
        raise WorkflowError(
            "Agent 1 could not read any supported source files"
            + (f": {detail}" if detail else "")
        )

    raw_report = ask_json(
        (
            "You are Agent 1, a software bug investigator. Analyze the "
            "supplied bug report and source files at the specified commit. "
            "Use only supplied source contents and commit metadata as evidence. "
            "Separate observed facts from hypotheses. Every evidence item "
            "must reference one supplied file path. Line references must be "
            "actual 1-based source line numbers. Do not invent evidence. "
            "If the root cause is uncertain, state that explicitly. "
            "First determine whether the reported feature actually exists "
            "in this repository. Do not infer feature existence from unrelated "
            "configuration, dependencies, or filenames. Classify scope as "
            "in_scope, feature_not_found, out_of_scope, needs_clarification, "
            "or insufficient_evidence. A feature_not_found classification "
            "requires repository evidence; absence from selected files alone "
            "is not sufficient. Explain the classification in scope_reason. "
            "Return JSON with keys: summary, suspected_root_cause, confidence "
            "(0-1), scope_classification, scope_reason, evidence "
            "(array of {path, lines, observation}), assumptions (array of "
            "strings), additional_information_needed (array of strings). "
            "Do not generate a patch."
        ),
        {
            "bug": bug,
            "repository": repository_data["repository"],
            "commit_sha": repository_data["commit_sha"],
            "recent_commits": repository_data["commits"],
            "files": files,
        },
        max_tokens=4000,
        db=db,
    )

    try:
        report = InvestigationReport.model_validate(
            _prepare_investigation(raw_report, files)
        )

    except ValidationError as error:
        raise WorkflowError(
            f"Agent 1 returned an invalid investigation report: {error}"
        ) from error

    kept_evidence = []
    for item in report.evidence:
        try:
            _validate_evidence_references([item], files, agent_name="Agent 1")
        except WorkflowError:
            continue
        kept_evidence.append(item)
    report.evidence = kept_evidence

    result = report.model_dump()

    # Internal source evidence is retained for Agent 2 and Agent 3.
    result["evidence_files"] = files

    result["repository_commits"] = repository_data["commits"]

    return result


def _validate_report(
    bug: dict,
    investigation: dict,
    *,
    db: Session | None = None,
) -> dict:
    """Agent 2: validate Agent 1's root-cause hypothesis."""

    source_files = investigation.get("evidence_files", [])

    if not source_files:
        raise WorkflowError(
            "Agent 2 cannot validate the investigation "
            "without source evidence"
        )

    payload = _validation_payload(
        bug,
        investigation,
    )

    raw_report = ask_json(
        (
            "You are Agent 2, an independent root-cause validator. "
            "Critically evaluate Agent 1's hypothesis against the original "
            "bug report and supplied source files. Do not blindly accept "
            "Agent 1's conclusion. Inspect the supplied source evidence "
            "independently. Identify supporting evidence, counterevidence, "
            "and incorrect assumptions. Every evidence item must reference "
            "a supplied file and valid 1-based source line numbers when "
            "lines are provided. "
            "CRITICAL VALIDATION PRINCIPLES: "
            "1. Bug reports describe external user/API behavior (e.g. empty or whitespace titles accepted instead of 400 error). "
            "Do NOT reject with needs_clarification or demand that the bug report specify internal code functions or exact code layer. "
            "Determining where in code to place the fix (e.g. in a validator function or route handler) is an implementation decision for Agent 3 (Patch Generator). "
            "2. If the reported issue is supported by repository code (e.g. validate_title in app/validators.py strips strings but fails to reject empty/whitespace strings), "
            "you MUST validate the root cause: set validated=true, rejection_reason='none', provide specific root_cause, and at least one supporting_evidence item. "
            "3. Only use rejection_reason when: "
            "- 'feature_not_found': the feature/endpoints do not exist in this repository. "
            "- 'out_of_scope': the ticket asks for completely unrelated functionality. "
            "- 'insufficient_evidence': no source code or files related to the issue exist. "
            "- 'needs_clarification': only when the report is completely empty or meaningless. "
            "Any non-none rejection_reason requires validated=false. "
            "If validated=true, rejection_reason must be 'none'. "
            "Return JSON with keys: validated (boolean), root_cause "
            "(string or null), confidence (0-1), rejection_reason, "
            "supporting_evidence (array of {path, lines, observation}), "
            "counterevidence (array of {path, lines, observation}), "
            "assumptions_to_correct (array of strings), rationale (string). "
            "Do not create a patch."
        ),
        payload,
        max_tokens=3000,
        db=db,
    )

    try:
        report = ValidationReport.model_validate(_prepare_validation(raw_report))

    except ValidationError as error:
        raise WorkflowError(
            f"Agent 2 returned an invalid validation report: {error}"
        ) from error

    _validate_evidence_references(
        report.supporting_evidence,
        source_files,
        agent_name="Agent 2",
    )

    _validate_evidence_references(
        report.counterevidence,
        source_files,
        agent_name="Agent 2",
    )

    if report.validated and report.rejection_reason != "none":
        raise WorkflowError(
            "Agent 2 marked a rejected ticket as validated"
        )

    if not report.validated and report.rejection_reason != "none":
        report.root_cause = None

    if report.validated:
        if not report.root_cause or not report.root_cause.strip():
            raise WorkflowError(
                "Agent 2 marked the root cause as validated "
                "but supplied no root cause"
            )

        if not report.supporting_evidence:
            raise WorkflowError(
                "Agent 2 marked the root cause as validated "
                "without supporting evidence"
            )

    return report.model_dump()


def _valid_patch_path(
    path: str,
    allowed_paths: set[str],
) -> bool:
    """Ensure Agent 3 can only modify selected existing source files."""

    if not isinstance(path, str) or not path:
        return False

    normalized_path = path.replace("\\", "/")
    parts = normalized_path.split("/")

    return (
        path in allowed_paths
        and not path.startswith(("/", "\\"))
        and all(part not in {"", ".", ".."} for part in parts)
        and not any(
            part.lower() in BLOCKED_PATH_PARTS
            for part in parts
        )
        and any(
            path.lower().endswith(extension)
            for extension in SOURCE_EXTENSIONS
        )
    )


def _patch_files_from_response(
    response: dict,
    original_by_path: dict[str, str],
    allowed_paths: set[str],
) -> list[dict]:
    replacements = response.get("files") if isinstance(response, dict) else None

    if (
        not isinstance(replacements, list)
        or not 1 <= len(replacements) <= MAX_PATCH_FILES
    ):
        raise WorkflowError(
            "Agent 3 must return between one and three replacement files"
        )

    patch_files = []
    seen = set()

    for replacement in replacements:
        if not isinstance(replacement, dict):
            raise WorkflowError("Agent 3 returned an invalid file replacement")

        path = replacement.get("path")
        content = replacement.get("content")

        if (
            not isinstance(path, str)
            or not isinstance(content, str)
            or not _valid_patch_path(path, allowed_paths)
        ):
            raise WorkflowError(
                "Agent 3 attempted to change a file outside the selected source evidence"
            )

        if path in seen:
            raise WorkflowError(f"Agent 3 returned a duplicate file path: {path}")

        if len(content.encode("utf-8")) > MAX_SOURCE_FILE_BYTES:
            raise WorkflowError(
                f"Agent 3 returned a file exceeding the {MAX_SOURCE_FILE_BYTES // 1000} KB limit: {path}"
            )

        seen.add(path)
        original = original_by_path[path]
        if original == content:
            continue

        diff = difflib.unified_diff(
            original.splitlines(),
            content.splitlines(),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            lineterm="",
        )
        patch_files.append(
            {
                "path": path,
                "original": original,
                "content": content,
                "diff": "\n".join(diff) + "\n",
            }
        )

    return patch_files


def _generate_patch(
    ticket: Ticket,
    validation: dict,
    investigation: dict,
    failure: dict | None = None,
    *,
    db: Session | None = None,
) -> list[dict]:
    """Agent 3: generate a constrained patch against retrieved source files."""

    evidence = investigation.get("evidence_files", [])

    if not evidence:
        raise WorkflowError(
            "Agent 3 cannot generate a patch without original source evidence"
        )

    if validation.get("validated") is not True:
        raise WorkflowError(
            "Agent 3 cannot generate a patch without validated root cause"
        )

    original_by_path = {
        item["path"]: item["content"]
        for item in evidence
        if isinstance(item, dict)
        and isinstance(item.get("path"), str)
        and isinstance(item.get("content"), str)
    }

    allowed_paths = set(original_by_path)

    if not allowed_paths:
        raise WorkflowError(
            "No valid original source files are available for patch generation"
        )

    prompt = (
        "You are Agent 3, a conservative, surgical software patch generator. "
        "Return JSON only: "
        '{"files":[{"path":"existing path",'
        '"content":"complete corrected UTF-8 file contents"}],'
        '"summary":"..."}'
        ". CRITICAL RULES: "
        "1. Make the MINIMAL required changes to address ONLY the validated root cause. "
        "2. Do NOT modify routes or callers if a validator function or schema already handles that field. "
        "Keep input validation inside the designated validator module (e.g. app/validators.py). "
        "3. Do NOT introduce new type errors or unhandled exceptions (e.g. do not call .strip() on integers or non-strings without checking type). "
        "4. Preserve all existing tests and function contracts. "
        "5. Do not add files, change dependencies, workflows, or deployment configuration."
    )

    payload = {
        "ticket": {
            "title": ticket.title,
            "description": ticket.description,
            "steps_to_reproduce": ticket.steps_to_reproduce,
        },
        "validation_report": validation,
        "original_files": evidence,
        "previous_test_failure": failure,
    }

    last_error: WorkflowError | None = None
    for _attempt in range(2):
        response = ask_json(prompt, payload, max_tokens=7000, db=db)
        try:
            files = _patch_files_from_response(response, original_by_path, allowed_paths)
        except WorkflowError as error:
            last_error = error
            payload = {**payload, "previous_generation_error": str(error)}
            continue
        if files:
            return files
        last_error = WorkflowError("Agent 3 returned no source changes")
        payload = {**payload, "previous_generation_error": str(last_error)}
    if last_error is not None and "no source changes" not in str(last_error):
        raise last_error
    return []


def _dispatch_tests(
    db: Session,
    ticket: Ticket,
    *,
    phase: str,
    patch_diff: str | None = None,
) -> None:
    """Dispatch test execution to the configured external CI runner."""

    runner_run_id = str(uuid4())

    run = AgentRun(
        ticket_id=ticket.id,
        agent_name="Agent 4 - Testing",
        status="running",
        input_data={
            "phase": phase,
            "base_commit_sha": ticket.base_commit_sha,
            "patch_sha256": (
                hashlib.sha256(
                    patch_diff.encode("utf-8")
                ).hexdigest()
                if patch_diff is not None
                else None
            ),
            "note": (
                "Tests run only in the configured external isolated runner."
            ),
        },
        output_data={
            "phase": phase,
            "runner_run_id": runner_run_id,
            "accepted": False,
        },
        started_at=datetime.now(timezone.utc),
    )

    db.add(run)
    db.commit()

    try:
        dispatch_result = dispatch(
            ticket,
            phase=phase,
            run_id=runner_run_id,
            patch_diff=patch_diff,
            token=get_effective_github_token(ticket=ticket, db=db),
        )

        if (
            not isinstance(dispatch_result, dict)
            or dispatch_result.get("run_id") != runner_run_id
            or dispatch_result.get("accepted") is not True
            or type(dispatch_result.get("workflow_run_id")) is not int
            or dispatch_result["workflow_run_id"] <= 0
        ):
            raise WorkflowError(
                "GitHub Actions dispatch returned invalid correlation data"
            )

        if run.status == "running":
            run.output_data = {
                **(run.output_data or {}),
                "accepted": True,
                "workflow_run_id": dispatch_result["workflow_run_id"],
                "workflow_run_api_url": dispatch_result["run_url"],
                "workflow_run_html_url": dispatch_result["html_url"],
                "payload_bytes": dispatch_result["payload_bytes"],
                "patch_sha256": dispatch_result["patch_sha256"],
            }

            if phase == "patch_tests":
                ticket.test_status = "running"
            else:
                ticket.verification_status = "running"

            db.commit()

    except Exception as error:
        if run.status == "running":
            run.status = "blocked"
            run.error_message = str(error)[:4000]
            run.output_data = {
                **(run.output_data or {}),
                "result": "not_run",
            }
            run.completed_at = datetime.now(timezone.utc)

            if phase == "patch_tests":
                ticket.test_status = "not_run"
                ticket.test_report = {
                    "status": "not_run",
                    "reason": str(error),
                }
            else:
                ticket.verification_status = "blocked"

            ticket.status = (
                "testing_blocked"
                if phase == "patch_tests"
                else "verification_blocked"
            )

            ticket.stage = phase
            ticket.error_message = str(error)[:4000]

            db.commit()


def run_pipeline(ticket_id: int) -> None:
    """Execute Agent 1, Agent 2, Agent 3 and Agent 4 pipeline."""

    factory = get_session_factory()
    db = factory()

    ticket = db.get(Ticket, ticket_id)

    if ticket is None:
        db.close()
        return

    try:
        custom_token = getattr(ticket, "github_token", None)
        effective_token = custom_token or get_effective_github_token(ticket=ticket, db=db)
        ensure_authorized(ticket.repository, token=custom_token)

        ticket.status = "investigating"
        ticket.stage = "agent1"
        ticket.error_message = None
        ticket.test_retry_count = 0
        ticket.test_status = "not_run"
        ticket.verification_status = "not_started"

        db.commit()

        bug = {
            "title": ticket.title,
            "description": ticket.description,
            "steps_to_reproduce": ticket.steps_to_reproduce,
        }

        def inspect():
            client = GitHubClient(token=effective_token)
            try:
                return client.inspect_repository(
                    ticket.repository,
                    custom_token=custom_token,
                )
            finally:
                client.close()

        repo_data, _ = _record_run(
            db,
            ticket.id,
            "Agent 1 - Investigator",
            {"bug": bug},
            inspect,
        )

        ticket.base_branch = repo_data["default_branch"]
        ticket.base_commit_sha = repo_data["commit_sha"]

        db.commit()

        investigation, _ = _record_run(
            db,
            ticket.id,
            "Agent 1 - Investigator",
            {
                "repository_data": {
                    key: value
                    for key, value in repo_data.items()
                    if key != "paths"
                },
                "bug": bug,
            },
            lambda: _evidence_report(
                repo_data,
                bug,
                token=effective_token,
                db=db,
            ),
        )

        ticket.investigation_report = {
            key: value
            for key, value in investigation.items()
            if key != "evidence_files"
        }

        ticket.status = "validating"
        ticket.stage = "agent2"

        db.commit()

        validation_payload = _validation_payload(
            bug,
            investigation,
        )

        validation, _ = _record_run(
            db,
            ticket.id,
            "Agent 2 - Validator",
            validation_payload,
            lambda: _validate_report(
                bug,
                investigation,
                db=db,
            ),
        )

        ticket.validation_report = validation

        if not validation["validated"]:
            ticket.status = "root_cause_unverified"
            ticket.stage = "agent2"

            _audit(
                db,
                ticket.id,
                "root_cause_not_validated",
                {
                    "confidence": validation.get("confidence"),
                    "rationale": validation.get("rationale"),
                    "scope_classification": investigation.get(
                        "scope_classification", "in_scope"
                    ),
                    "rejection_reason": validation.get(
                        "rejection_reason", "none"
                    ),
                },
            )

            return

        ticket.status = "patching"
        ticket.stage = "agent3"

        db.commit()

        patch_files, _ = _record_run(
            db,
            ticket.id,
            "Agent 3 - Patch Generator",
            {"validation": validation},
            lambda: _generate_patch(
                ticket,
                validation,
                investigation,
                db=db,
            ),
        )

        if not patch_files:
            ticket.status = "no_code_change"
            ticket.stage = "agent3"
            ticket.error_message = (
                "The pipeline finished. Agent 3 compared the repository with the report "
                "and found no source code to change."
            )
            db.commit()
            _audit(
                db,
                ticket.id,
                "no_code_change",
                {"base_commit_sha": ticket.base_commit_sha},
            )
            return

        ticket.patch_files = patch_files

        ticket.patch_diff = (
            "\n".join(
                item["diff"].rstrip("\n")
                for item in patch_files
            )
            + "\n"
        )

        ticket.status = "testing"
        ticket.stage = "agent4"
        ticket.test_status = "queued"
        ticket.test_report = None

        db.commit()

        _dispatch_tests(
            db,
            ticket,
            phase="patch_tests",
            patch_diff=ticket.patch_diff,
        )

        _audit(
            db,
            ticket.id,
            "agent_pipeline_dispatched",
            {
                "base_commit_sha": ticket.base_commit_sha,
            },
        )

    except Exception as error:
        logger.exception("Agent pipeline failed for ticket %s", ticket_id)
        _persist_workflow_failure(
            db,
            ticket_id,
            error,
            stage="failed",
            action="workflow_failed",
        )

    finally:
        db.close()


def retry_patch_after_test_failure(
    ticket_id: int,
    test_report: dict,
) -> None:
    """Allow one patch regeneration attempt after failed CI tests."""

    db = get_session_factory()()

    ticket = db.get(Ticket, ticket_id)

    if ticket is None:
        db.close()
        return

    try:
        if (
            ticket.test_retry_count >= 1
            or not ticket.investigation_report
            or not ticket.validation_report
        ):
            ticket.status = "tests_failed"
            ticket.stage = "agent4"

            db.commit()
            return

        if ticket.validation_report.get("validated") is not True:
            raise WorkflowError(
                "Patch retry requires a validated root cause"
            )

        ticket.test_retry_count += 1
        ticket.status = "patching"
        ticket.stage = "agent3_retry"

        db.commit()

        outputs = db.scalars(
            select(AgentRun)
            .where(
                AgentRun.ticket_id == ticket.id,
                AgentRun.agent_name == "Agent 1 - Investigator",
            )
            .order_by(AgentRun.id.desc())
        ).all()

        full_investigation = next(
            (
                row.output_data
                for row in outputs
                if row.output_data
                and row.output_data.get("evidence_files")
            ),
            None,
        )

        if not full_investigation:
            raise WorkflowError(
                "Stored source evidence for retry is unavailable"
            )

        patch_files, _ = _record_run(
            db,
            ticket.id,
            "Agent 3 - Patch Generator",
            {
                "validation": ticket.validation_report,
                "test_failure": test_report,
            },
            lambda: _generate_patch(
                ticket,
                ticket.validation_report,
                full_investigation,
                test_report,
                db=db,
            ),
        )

        ticket.patch_files = patch_files

        ticket.patch_diff = (
            "\n".join(
                item["diff"].rstrip("\n")
                for item in patch_files
            )
            + "\n"
        )

        ticket.status = "testing"
        ticket.stage = "agent4_retry"
        ticket.test_status = "queued"

        db.commit()

        _dispatch_tests(
            db,
            ticket,
            phase="patch_tests",
            patch_diff=ticket.patch_diff,
        )

        _audit(
            db,
            ticket.id,
            "patch_regenerated_after_test_failure",
            {
                "retry": ticket.test_retry_count,
            },
        )

    except Exception as error:
        logger.exception("Patch retry failed for ticket %s", ticket_id)
        _persist_workflow_failure(
            db,
            ticket_id,
            error,
            stage="agent3_retry_failed",
            action="patch_retry_failed",
        )

    finally:
        db.close()


def _record_runner_result(
    ticket_id: int,
    result: dict,
    *,
    expected_workflow_run_id: int | None = None,
) -> tuple[str, bool]:
    """Persist a result correlated to the exact active runner execution."""

    if not isinstance(result, dict):
        raise WorkflowError("Runner result must be an object")

    phase = result.get("phase")
    state = result.get("status")
    run_id = result.get("run_id")

    if (
        phase not in {"patch_tests", "post_pr_verification"}
        or state not in {"passed", "failed", "cancelled"}
        or not isinstance(run_id, str)
        or not run_id
    ):
        raise WorkflowError("Runner result has invalid phase, status, or run ID")

    run_url = result.get("run_url")
    exit_code = result.get("exit_code")

    if state == "passed":
        if (
            result.get("executed") is not True
            or type(exit_code) is not int
            or exit_code != 0
            or not isinstance(run_url, str)
            or not run_url.startswith("https://")
        ):
            raise WorkflowError(
                "Passing result requires executed=true, exit_code=0, and HTTPS run URL"
            )

    if state == "failed":
        if result.get("executed") is True:
            if type(exit_code) is not int or exit_code == 0:
                raise WorkflowError("Executed failure requires a non-zero exit code")
        elif exit_code is not None:
            raise WorkflowError("Non-executed failure cannot have an exit code")

    if state == "cancelled":
        if exit_code is not None and type(exit_code) is not int:
            raise WorkflowError("Invalid cancellation exit code")

    verification = result.get("verification")

    if phase == "post_pr_verification" and state == "passed":
        if (
            not isinstance(verification, dict)
            or verification.get("build") != "passed"
            or verification.get("tests") != "passed"
            or verification.get("deployment") not in {"passed", "not_configured"}
            or verification.get("health_check") not in {"passed", "not_configured"}
        ):
            raise WorkflowError("Post-PR success requirements are not satisfied")

    db = get_session_factory()()

    try:
        ticket = db.get(Ticket, ticket_id)

        if ticket is None:
            raise WorkflowError("Ticket not found")

        active_runs = db.scalars(
            select(AgentRun)
            .where(
                AgentRun.ticket_id == ticket_id,
                AgentRun.agent_name == "Agent 4 - Testing",
                AgentRun.status == "running",
            )
            .order_by(AgentRun.id.desc())
            .with_for_update()
        ).all()

        run = next(
            (
                item
                for item in active_runs
                if item.output_data
                and item.output_data.get("runner_run_id") == run_id
                and item.output_data.get("phase") == phase
            ),
            None,
        )

        if run is None:
            raise WorkflowError("No matching active runner execution was found")

        run_output = run.output_data or {}

        if expected_workflow_run_id is not None:
            if (
                type(expected_workflow_run_id) is not int
                or expected_workflow_run_id <= 0
                or run_output.get("workflow_run_id") != expected_workflow_run_id
            ):
                raise WorkflowError("GitHub Actions workflow run ID mismatch")

        run_input = run.input_data or {}

        if phase == "patch_tests":
            if (
                result.get("base_commit_sha") != ticket.base_commit_sha
                or result.get("patch_sha256") != run_input.get("patch_sha256")
            ):
                raise WorkflowError(
                    "Patch result does not match ticket base commit and generated diff"
                )

            if result.get("tested_commit_sha") is not None:
                raise WorkflowError("Unexpected tested commit in patch result")

        else:
            if result.get("tested_commit_sha") != ticket.resulting_commit_sha:
                raise WorkflowError(
                    "Post-PR result does not match the approved GitHub commit"
                )

        report = {
            "status": state,
            "phase": phase,
            "run_id": run_id,
            "workflow_run_id": run_output.get("workflow_run_id"),
            "workflow_run_api_url": run_output.get("workflow_run_api_url"),
            "workflow_run_html_url": run_output.get("workflow_run_html_url"),
            "exit_code": exit_code,
            "summary": str(result.get("summary", ""))[:4000],
            "logs": str(result.get("logs", ""))[-20000:],
            "run_url": run_url,
            "tested_commit_sha": result.get("tested_commit_sha"),
            "base_commit_sha": result.get("base_commit_sha"),
            "patch_sha256": result.get("patch_sha256"),
            "verification": verification,
            "completed_at": result.get("completed_at"),
        }

        run.status = state
        run.output_data = report
        run.completed_at = datetime.now(timezone.utc)

        if phase == "patch_tests":
            ticket.test_status = state
            ticket.test_report = report
            ticket.status = "awaiting_approval" if state == "passed" else "tests_failed"
            ticket.stage = "awaiting_approval" if state == "passed" else "agent4"

            _audit(
                db,
                ticket_id,
                "patch_tests_completed",
                {"status": state, "run_id": run_id},
            )

            retry = state == "failed" and ticket.test_retry_count < 1

        else:
            ticket.verification_status = state
            ticket.status = "resolved" if state == "passed" else "verification_failed"
            ticket.stage = "resolved" if state == "passed" else "post_pr_verification"

            _audit(
                db,
                ticket_id,
                "post_pr_verification_completed",
                {"status": state, "run_id": run_id},
            )

            retry = False

        db.commit()
        return phase, retry

    finally:
        db.close()


def record_actions_result(
    ticket_id: int,
    result: dict,
    workflow_run_id: int,
) -> tuple[str, bool]:
    """Accept only results obtained from a verified GitHub Actions artifact."""

    return _record_runner_result(
        ticket_id,
        result,
        expected_workflow_run_id=workflow_run_id,
    )


def mark_runner_result(
    ticket_id: int,
    result: dict,
    callback_secret: str,
) -> tuple[str, bool]:
    """Legacy callback entry point; retained for compatibility."""

    if (
        not settings.runner_callback_secret
        or callback_secret != settings.runner_callback_secret
    ):
        raise WorkflowError("Invalid runner callback authorization")

    return _record_runner_result(ticket_id, result)
