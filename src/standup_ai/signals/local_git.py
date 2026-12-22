from __future__ import annotations

import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from standup_ai.models import IngestionWarning, TimeWindow, WarningCode
from standup_ai.privacy.redactor import redact_text
from standup_ai.signals.models import GitCommitInfo, LocalGitWorkspaceSnapshot
from standup_ai.signals.tickets import extract_ticket_keys
from standup_ai.sources.contract import OptionalSourceResult, SourceStatus

SOURCE_ID = "local_git"


class _GitCommandError(RuntimeError):
    pass


def _run_git(
    executable: str,
    workspace: str,
    args: list[str],
    timeout: float,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        result = subprocess.run(
            [executable, "-C", workspace, *args],
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise _GitCommandError(str(exc)) from exc
    return result


def _git_output(
    executable: str,
    workspace: str,
    args: list[str],
    timeout: float,
    *,
    allow_failure: bool = False,
) -> str:
    result = _run_git(executable, workspace, args, timeout)
    if result.returncode and not allow_failure:
        raise _GitCommandError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def _normalized_path(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(os.path.expanduser(path))))


def _redact(value: str) -> str:
    return redact_text(value)[0]


def _resolve_default_branch(
    executable: str, workspace: str, timeout: float
) -> str | None:
    refs = _git_output(
        executable,
        workspace,
        [
            "for-each-ref",
            "--format=%(refname)%09%(symref)",
            "refs/remotes/origin",
        ],
        timeout,
        allow_failure=True,
    )
    branches: set[str] = set()
    symbolic_target = ""
    for line in refs.splitlines():
        ref, _, target = line.partition("\t")
        if ref == "refs/remotes/origin/HEAD":
            symbolic_target = target
        elif ref.startswith("refs/remotes/"):
            branches.add(ref.removeprefix("refs/remotes/"))
    if symbolic_target.startswith("refs/remotes/"):
        return symbolic_target.removeprefix("refs/remotes/")
    for branch in ("origin/main", "origin/master"):
        if branch in branches:
            return branch
    return None


def _parse_commit_records(output: str) -> list[tuple[list[str], tuple[str, ...]]]:
    records: list[tuple[list[str], tuple[str, ...]]] = []
    for record in output.split("\x1e"):
        lines = [line for line in record.strip().splitlines() if line]
        if not lines:
            continue
        fields = lines[0].split("\x1f")
        if len(fields) != 7:
            continue
        records.append((fields, tuple(lines[1:])))
    return records


def _inspect_workspace(
    executable: str,
    workspace: str,
    time_window: TimeWindow,
    timeout: float,
    ticket_pattern: str,
) -> tuple[LocalGitWorkspaceSnapshot, str]:
    root = _git_output(
        executable, workspace, ["rev-parse", "--show-toplevel"], timeout
    )
    root = os.path.normpath(root)
    safe_workspace = _redact(workspace)
    safe_root = _redact(root)
    status_result = _run_git(
        executable,
        root,
        ["status", "--porcelain=v2", "--branch", "-z", "--untracked-files=all"],
        timeout,
    )
    if status_result.returncode:
        raise _GitCommandError(status_result.stderr.strip() or "git status failed")
    branch_ref = None
    head_oid = ""
    paths: list[str] = []
    for entry in status_result.stdout.split("\0"):
        if entry.startswith("# branch.head "):
            branch_ref = entry.removeprefix("# branch.head ")
        elif entry.startswith("# branch.oid "):
            head_oid = entry.removeprefix("# branch.oid ")
        elif entry.startswith("? "):
            paths.append(entry[2:])
        elif entry.startswith("1 "):
            fields = entry.split(" ", 8)
            if len(fields) == 9:
                paths.append(fields[8])
        elif entry.startswith("2 "):
            fields = entry.split(" ", 9)
            if len(fields) == 10:
                paths.append(fields[9])
    is_detached = branch_ref == "(detached)"
    is_unborn = bool(branch_ref and head_oid == "(initial)")
    detached = is_detached and not is_unborn
    active_branch = (
        _redact(branch_ref)
        if branch_ref and branch_ref != "(detached)"
        else None
    )
    uncommitted = tuple(dict.fromkeys(_redact(path) for path in paths))
    default_branch = _resolve_default_branch(executable, root, timeout)

    identity = _git_output(
        executable,
        root,
        ["config", "--get-regexp", r"^user\.(email|name)$"],
        timeout,
        allow_failure=True,
    )
    identity_values = {}
    for line in identity.splitlines():
        key, _, value = line.partition(" ")
        identity_values[key.casefold()] = value.strip().casefold()
    config_email = identity_values.get("user.email", "")
    config_name = identity_values.get("user.name", "")
    warnings: list[IngestionWarning] = []
    if not config_email and not config_name:
        warnings.append(
            IngestionWarning(
                code=WarningCode.LOCAL_GIT_WARNING,
                message="Git user identity is not configured; including all in-window commits.",
                source_path=safe_workspace,
            )
        )

    log_result = _run_git(
        executable,
        root,
        [
            "log",
            "--all",
            "--format=%x1e%H%x1f%h%x1f%aI%x1f%ae%x1f%an%x1f%s%x1f%D",
            "--name-only",
        ],
        timeout,
    )
    if log_result.returncode:
        raise _GitCommandError(log_result.stderr.strip() or "git log failed")

    unpushed = set(
        _git_output(
            executable,
            root,
            ["log", "--branches", "--not", "--remotes", "--format=%H"],
            timeout,
            allow_failure=True,
        ).splitlines()
    )
    merged: set[str] = set()
    if default_branch:
        merged.update(
            _git_output(
                executable, root, ["rev-list", default_branch], timeout, allow_failure=True
            ).splitlines()
        )

    commits: list[GitCommitInfo] = []
    for fields, changed_files in _parse_commit_records(log_result.stdout):
        sha, short_sha, raw_timestamp, author_email, author_name, subject, decorations = fields
        try:
            timestamp = datetime.fromisoformat(raw_timestamp).astimezone(timezone.utc)
        except ValueError:
            continue
        if not (time_window.start.astimezone(timezone.utc) <= timestamp < time_window.end.astimezone(timezone.utc)):
            continue
        if config_email and author_email.casefold() != config_email:
            continue
        if not config_email and config_name and author_name.casefold() != config_name:
            continue
        refs_list = []
        for ref in decorations.split(","):
            ref = ref.strip()
            if ref.startswith("HEAD -> "):
                ref = ref.removeprefix("HEAD -> ")
            if ref and ref != "HEAD":
                refs_list.append(_redact(ref))
        refs = tuple(refs_list)
        safe_subject = _redact(subject)
        commits.append(
            GitCommitInfo(
                sha=sha,
                short_sha=short_sha,
                timestamp=timestamp,
                author_email=_redact(author_email),
                author_name=_redact(author_name),
                subject=safe_subject,
                branch_refs=refs,
                changed_files=tuple(_redact(path) for path in changed_files if path),
                is_unpushed=sha in unpushed,
                is_merged_to_default=sha in merged,
                ticket_keys=extract_ticket_keys(
                    f"{safe_subject} {' '.join(refs)}", ticket_pattern
                ),
            )
        )
    commits.sort(key=lambda commit: (commit.timestamp, commit.sha))

    reasons = []
    if detached:
        warnings.append(
            IngestionWarning(
                code=WarningCode.LOCAL_GIT_WARNING,
                message="Git workspace is in detached HEAD state.",
                source_path=safe_workspace,
            )
        )
    if is_unborn:
        warnings.append(
            IngestionWarning(
                code=WarningCode.LOCAL_GIT_WARNING,
                message="Git branch has no commits yet.",
                source_path=safe_workspace,
            )
        )
    if default_branch is None:
        warnings.append(
            IngestionWarning(
                code=WarningCode.LOCAL_GIT_WARNING,
                message="No local origin default branch is available to verify merges.",
                source_path=safe_workspace,
            )
        )
    if detached:
        reasons.append("HEAD is detached")
    if is_unborn:
        reasons.append("branch has no commits")
    if default_branch is None:
        reasons.append("origin default branch is unavailable")
    return (
        LocalGitWorkspaceSnapshot(
            workspace_path=safe_workspace,
            repo_root=safe_root,
            is_git_repo=True,
            active_branch=active_branch,
            is_detached_head=detached,
            is_unborn_branch=is_unborn,
            is_dirty=bool(uncommitted),
            uncommitted_files=uncommitted,
            remote_default_branch=_redact(default_branch) if default_branch else None,
            commits=tuple(commits),
            skip_reason="; ".join(reasons) or None,
            warnings=tuple(warnings),
        ),
        root,
    )


def inspect_local_git_workspaces(
    workspace_paths: tuple[str, ...] | list[str],
    time_window: TimeWindow,
    *,
    enabled: bool = True,
    command_timeout_seconds: float = 2.0,
    ticket_pattern: str = r"\b([A-Z][A-Z0-9]{1,9}-\d+)\b",
) -> OptionalSourceResult[LocalGitWorkspaceSnapshot]:
    if not enabled:
        return OptionalSourceResult(
            source_id=SOURCE_ID,
            status=SourceStatus.SKIPPED,
            skip_reason="Local Git inspection is disabled.",
        )
    if command_timeout_seconds <= 0:
        raise ValueError("command_timeout_seconds must be greater than zero")
    executable = shutil.which("git")
    if executable is None:
        return OptionalSourceResult(
            source_id=SOURCE_ID,
            status=SourceStatus.ERROR,
            skip_reason="Git executable was not found on PATH.",
        )

    unique_paths: dict[str, str] = {}
    for path in workspace_paths:
        if path and path.strip():
            unique_paths.setdefault(_normalized_path(path), path)
    if not unique_paths:
        return OptionalSourceResult(
            source_id=SOURCE_ID,
            status=SourceStatus.SKIPPED,
            skip_reason="No allowed workspaces were provided for local Git inspection.",
        )

    def inspect_one(workspace: str) -> tuple[LocalGitWorkspaceSnapshot, bool, str]:
        try:
            snapshot, raw_root = _inspect_workspace(
                executable,
                workspace,
                time_window,
                command_timeout_seconds,
                ticket_pattern,
            )
        except _GitCommandError as exc:
            safe_workspace = _redact(workspace)
            safe_error = _redact(str(exc))
            return (
                LocalGitWorkspaceSnapshot(
                    workspace_path=safe_workspace,
                    repo_root=None,
                    is_git_repo=False,
                    active_branch=None,
                    skip_reason=f"Unable to inspect local Git workspace: {safe_error}",
                    warnings=(
                        IngestionWarning(
                            code=WarningCode.LOCAL_GIT_WARNING,
                            message=f"Unable to inspect local Git workspace: {safe_error}",
                            source_path=safe_workspace,
                        ),
                    ),
                ),
                True,
                workspace,
            )
        return snapshot, snapshot.skip_reason is not None, raw_root

    workspaces = tuple(unique_paths.values())
    with ThreadPoolExecutor(max_workers=min(10, len(workspaces) or 1)) as executor:
        inspected = tuple(executor.map(inspect_one, workspaces))

    snapshots: list[LocalGitWorkspaceSnapshot] = []
    failures: list[str] = []
    roots: set[str] = set()
    for workspace, (snapshot, failed, raw_root) in zip(workspaces, inspected):
        root_key = _normalized_path(raw_root or workspace)
        if root_key in roots:
            continue
        roots.add(root_key)
        snapshots.append(snapshot)
        if failed:
            failures.append(workspace)

    if not any(snapshot.is_git_repo for snapshot in snapshots):
        status = SourceStatus.ERROR
        reason = "No workspace could be inspected successfully."
    elif failures:
        status = SourceStatus.PARTIAL
        reason = "One or more workspaces could not be fully inspected."
    else:
        status = SourceStatus.OK
        reason = None
    warning_items = tuple(warning for item in snapshots for warning in item.warnings)
    return OptionalSourceResult(
        source_id=SOURCE_ID,
        status=status,
        items=tuple(snapshots),
        skip_reason=reason,
        warnings=warning_items,
    )

