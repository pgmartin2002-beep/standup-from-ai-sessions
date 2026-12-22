from __future__ import annotations

import os
from collections.abc import Sequence

from standup_ai.models import EventKind
from standup_ai.privacy.models import CompactedSession, PrivacyPipelineResult
from standup_ai.privacy.redactor import redact_text
from standup_ai.signals.models import (
    EvidenceCategory,
    EvidenceItem,
    ExternalMergeSignal,
    LocalGitWorkspaceSnapshot,
)
from standup_ai.signals.tickets import DEFAULT_TICKET_PATTERN, extract_ticket_keys

_EDIT_TOOLS = {
    "apply_patch",
    "create",
    "edit",
    "multiedit",
    "notebookedit",
    "patch",
    "replace_string_in_file",
    "str_replace_editor",
    "write",
    "write_file",
}


def _normalized(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _is_within(child: str, parent: str) -> bool:
    try:
        return os.path.commonpath((child, parent)) == parent
    except ValueError:
        return False


def _snapshot_for(
    session: CompactedSession, snapshots: Sequence[LocalGitWorkspaceSnapshot]
) -> LocalGitWorkspaceSnapshot | None:
    targets = {
        _normalized(session.workspace_path),
        _normalized(redact_text(session.workspace_path)[0]),
    }
    for snapshot in snapshots:
        if _normalized(snapshot.workspace_path) in targets:
            return snapshot
        if snapshot.repo_root:
            root = _normalized(snapshot.repo_root)
            if any(_is_within(target, root) for target in targets):
                return snapshot
    return None


def _effective_branches(
    snapshot: LocalGitWorkspaceSnapshot | None, branches: set[str]
) -> set[str]:
    default_branch = (
        snapshot.remote_default_branch.rsplit("/", 1)[-1].casefold()
        if snapshot is not None and snapshot.remote_default_branch
        else None
    )
    return set() if branches and branches == {default_branch} else branches


def _commit_matches_session(
    commit,
    snapshot: LocalGitWorkspaceSnapshot,
    edited_files: set[str],
    effective_branches: set[str],
    tickets: set[str],
) -> bool:
    commit_files = {
        _normalized_git_path(path, snapshot) for path in commit.changed_files
    }
    files_match = bool(edited_files.intersection(commit_files))
    refs = {ref.casefold() for ref in commit.branch_refs}
    branch_match = bool(effective_branches.intersection(refs))
    commit_tickets = {key.upper() for key in commit.ticket_keys}
    ticket_match = bool(tickets.intersection(commit_tickets))
    return files_match or branch_match or ticket_match


def _merged_commit_matches(
    snapshot: LocalGitWorkspaceSnapshot | None,
    edited_files: set[str],
    branches: set[str],
    tickets: set[str],
):
    if snapshot is None:
        return ()
    effective_branches = _effective_branches(snapshot, branches)
    matches = []
    for commit in snapshot.commits:
        if not commit.is_merged_to_default:
            continue
        if _commit_matches_session(
            commit, snapshot, edited_files, effective_branches, tickets
        ):
            matches.append(commit)
    return tuple(matches)


def _normalized_git_path(path: str, snapshot: LocalGitWorkspaceSnapshot | None) -> str:
    value = path
    if snapshot is not None and snapshot.repo_root and os.path.isabs(path):
        try:
            value = os.path.relpath(path, snapshot.repo_root)
        except ValueError:
            pass
    return os.path.normpath(value).replace("\\", "/").casefold()


def _external_merges_match(
    signals: Sequence[ExternalMergeSignal],
    session: CompactedSession,
    snapshot: LocalGitWorkspaceSnapshot | None,
    edited_files: set[str],
    branches: set[str],
    tickets: set[str],
):
    repo_paths = {
        _normalized(session.workspace_path),
        _normalized(redact_text(session.workspace_path)[0]),
    }
    if snapshot is not None:
        repo_paths.add(_normalized(snapshot.workspace_path))
        if snapshot.repo_root:
            repo_paths.add(_normalized(snapshot.repo_root))
    effective_branches = _effective_branches(snapshot, branches)
    commit_shas: set[str] = set()
    if snapshot is not None:
        for commit in snapshot.commits:
            if _commit_matches_session(
                commit, snapshot, edited_files, effective_branches, tickets
            ):
                commit_shas.add(commit.sha.casefold())
                commit_shas.add(commit.short_sha.casefold())
    default_branch = (
        snapshot.remote_default_branch.rsplit("/", 1)[-1].casefold()
        if snapshot is not None and snapshot.remote_default_branch
        else None
    )
    matching = []
    for signal in signals:
        if not signal.merged:
            continue
        if signal.workspace_path:
            signal_paths = {
                _normalized(signal.workspace_path),
                _normalized(redact_text(signal.workspace_path)[0]),
            }
            in_scope = any(
                signal_path == path
                or _is_within(path, signal_path)
                or _is_within(signal_path, path)
                for signal_path in signal_paths
                for path in repo_paths
            )
            if not in_scope:
                continue
        branch_match = bool(
            signal.branch_name
            and signal.branch_name.casefold() in branches
            and signal.branch_name.casefold() != default_branch
        )
        ticket_match = bool(
            signal.ticket_key and signal.ticket_key.upper() in tickets
        )
        sha_match = bool(
            commit_shas.intersection(sha.casefold() for sha in signal.commit_shas)
        )
        if branch_match or ticket_match or sha_match:
            matching.append(signal)
    return tuple(matching)


def classify_session_evidence(
    privacy_result: PrivacyPipelineResult,
    snapshots: Sequence[LocalGitWorkspaceSnapshot] = (),
    *,
    external_merge_signals: Sequence[ExternalMergeSignal] = (),
    ticket_pattern: str = DEFAULT_TICKET_PATTERN,
) -> tuple[EvidenceItem, ...]:
    window = privacy_result.time_window
    evidence: list[EvidenceItem] = []
    for session in privacy_result.sessions:
        events = tuple(
            event
            for event in session.events
            if window.start.astimezone(event.timestamp.tzinfo) <= event.timestamp
            < window.end.astimezone(event.timestamp.tzinfo)
        )
        editing_events = tuple(
            event
            for event in events
            if (event.tool_name or "").casefold() in _EDIT_TOOLS
        )
        edited_files = {
            path for event in editing_events for path in event.target_paths
        }
        unchecked = tuple(
            item.text for item in session.plan_items if not item.completed
        )
        has_edits = bool(editing_events)
        has_tools = any(
            event.kind in (EventKind.TOOL_CALL, EventKind.TOOL_RESULT)
            for event in events
        )
        snapshot = _snapshot_for(session, snapshots)
        branch = snapshot.active_branch if snapshot else None
        prompt = " ".join(
            part
            for part in (
                session.summary or "",
                *(event.text for event in events if event.kind == EventKind.USER_MESSAGE),
            )
            if part
        )
        tickets = set(extract_ticket_keys(branch or "", ticket_pattern))
        tickets.update(extract_ticket_keys(prompt, ticket_pattern))
        branch_keys = {branch.casefold()} if branch else set()
        edited_git_paths = {
            _normalized_git_path(path, snapshot) for path in edited_files
        }
        dirty_git_paths = (
            {
                _normalized_git_path(path, snapshot)
                for path in snapshot.uncommitted_files
            }
            if snapshot
            else set()
        )
        commit_git_paths = (
            {
                _normalized_git_path(path, snapshot)
                for commit in snapshot.commits
                for path in commit.changed_files
            }
            if snapshot
            else set()
        )
        local_merges = _merged_commit_matches(
            snapshot,
            edited_git_paths,
            branch_keys,
            {key.upper() for key in tickets},
        )
        external_merges = _external_merges_match(
            external_merge_signals,
            session,
            snapshot,
            edited_git_paths,
            branch_keys,
            {key.upper() for key in tickets},
        )
        validated = bool(local_merges or external_merges)

        if has_edits:
            no_git_match = bool(
                snapshot
                and snapshot.is_git_repo
                and not (edited_git_paths & (dirty_git_paths | commit_git_paths))
            )
            summary = (
                f"{len(edited_files)} edited file(s)"
                if edited_files
                else "File-editing tool activity"
            )
            if no_git_match:
                summary += "; no matching Git changes found (edits may have been reverted or discarded)"
            evidence.append(
                EvidenceItem(
                    category=(
                        EvidenceCategory.APPLIED_VALIDATED
                        if validated
                        else EvidenceCategory.APPLIED_PENDING_REVIEW
                    ),
                    inferred=False,
                    summary=summary,
                    session_ids=(session.session_id,),
                    edited_files=tuple(sorted(edited_files)),
                    commit_shas=tuple(commit.sha for commit in local_merges),
                    pr_references=tuple(
                        signal.pr_reference
                        for signal in external_merges
                        if signal.pr_reference
                    ),
                )
            )
        if unchecked:
            evidence.append(
                EvidenceItem(
                    category=EvidenceCategory.PROPOSED_RESEARCH,
                    inferred=False,
                    summary=f"{len(unchecked)} unchecked plan item(s)",
                    session_ids=(session.session_id,),
                    unchecked_plan_items=unchecked,
                )
            )
        if not has_edits and not unchecked:
            default_branch = (
                snapshot.remote_default_branch.rsplit("/", 1)[-1].casefold()
                if snapshot and snapshot.remote_default_branch
                else None
            )
            has_git_signals = bool(
                (edited_git_paths & dirty_git_paths)
                or (
                    snapshot
                    and any(
                        {key.upper() for key in commit.ticket_keys}
                        & {key.upper() for key in tickets}
                        or (
                            branch
                            and branch.casefold() != default_branch
                            and branch.casefold()
                            in {ref.casefold() for ref in commit.branch_refs}
                        )
                        for commit in snapshot.commits
                    )
                )
            )
            if has_tools or session.plan_items or has_git_signals:
                evidence.append(
                    EvidenceItem(
                        category=EvidenceCategory.PROPOSED_RESEARCH,
                        inferred=False,
                        summary=(
                            "Read-only or analytical tool activity"
                            if has_tools
                            else "Plan items or local Git activity without in-window edits"
                        ),
                        session_ids=(session.session_id,),
                    )
                )
            else:
                evidence.append(
                    EvidenceItem(
                        category=EvidenceCategory.PROSE_INFERRED,
                        inferred=True,
                        summary="Conversational prose without deterministic activity",
                        session_ids=(session.session_id,),
                    )
                )
    return tuple(evidence)

