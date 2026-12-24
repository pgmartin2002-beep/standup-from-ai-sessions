from __future__ import annotations

import re
from datetime import datetime

from standup_ai.ingestion.paths import normalize_workspace_path
from standup_ai.models import AgentType, IngestionWarning, WarningCode
from standup_ai.privacy.models import PrivacyPipelineResult
from standup_ai.privacy.redactor import redact_text
from standup_ai.signals.classifier import classify_session_evidence
from standup_ai.signals.deduplicator import deduplicate_work_items
from standup_ai.signals.local_git import inspect_local_git_workspaces
from standup_ai.signals.models import (
    EnrichmentReport,
    EvidenceCategory,
    ExternalMergeSignal,
    LocalGitWorkspaceSnapshot,
    WorkItem,
)
from standup_ai.signals.tickets import (
    DEFAULT_TICKET_PATTERN,
    match_session_ticket,
)
from standup_ai.sources.contract import OptionalSourceResult, SourceStatus

_CATEGORY_PRECEDENCE = {
    EvidenceCategory.APPLIED_VALIDATED: 0,
    EvidenceCategory.APPLIED_PENDING_REVIEW: 1,
    EvidenceCategory.PROPOSED_RESEARCH: 2,
    EvidenceCategory.PROSE_INFERRED: 3,
}


def _slug(value: str, fallback: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower() or fallback


def _snapshot_for(
    workspace: str, snapshots: tuple[LocalGitWorkspaceSnapshot, ...]
) -> LocalGitWorkspaceSnapshot | None:
    targets = {
        workspace.casefold().replace("/", "\\").rstrip("\\"),
        redact_text(workspace)[0].casefold().replace("/", "\\").rstrip("\\"),
    }
    for snapshot in snapshots:
        candidate = snapshot.workspace_path.casefold().replace("/", "\\").rstrip("\\")
        root = (snapshot.repo_root or "").casefold().replace("/", "\\").rstrip("\\")
        if candidate in targets or (
            root and any(target == root or target.startswith(root + "\\") for target in targets)
        ):
            return snapshot
    return None


def _activity_times(session, commits, time_window) -> tuple[datetime | None, datetime | None]:
    times = [
        event.timestamp
        for event in session.events
        if time_window.start <= event.timestamp < time_window.end
    ]
    times.extend(commit.timestamp for commit in commits)
    if not times:
        return None, None
    return min(times), max(times)


def _source_items(
    source: OptionalSourceResult[LocalGitWorkspaceSnapshot] | None,
) -> tuple[LocalGitWorkspaceSnapshot, ...]:
    return source.items if source is not None else ()


def enrich_sessions(
    privacy_result: PrivacyPipelineResult,
    *,
    enable_local_git: bool = True,
    external_merge_signals: tuple[ExternalMergeSignal, ...] = (),
    ticket_pattern: str = DEFAULT_TICKET_PATTERN,
    git_timeout_seconds: float = 2.0,
    git_snapshots_override: dict[str, LocalGitWorkspaceSnapshot] | None = None,
) -> EnrichmentReport:
    if git_snapshots_override is not None:
        if not enable_local_git:
            git_source: OptionalSourceResult[LocalGitWorkspaceSnapshot] = OptionalSourceResult(
                source_id="local_git",
                status=SourceStatus.SKIPPED,
                skip_reason="Local Git enrichment is disabled.",
            )
        else:
            matched: list[LocalGitWorkspaceSnapshot] = []
            seen_keys: set[str] = set()
            for session in privacy_result.sessions:
                if not session.workspace_path:
                    continue
                norm = normalize_workspace_path(session.workspace_path)
                if norm in seen_keys:
                    continue
                seen_keys.add(norm)
                snap = git_snapshots_override.get(norm)
                if snap is not None:
                    matched.append(snap)
            git_source = OptionalSourceResult(
                source_id="local_git",
                status=SourceStatus.OK,
                items=tuple(matched),
            )
    else:
        git_source = inspect_local_git_workspaces(
            tuple(session.workspace_path for session in privacy_result.sessions),
            privacy_result.time_window,
            enabled=enable_local_git,
            command_timeout_seconds=git_timeout_seconds,
            ticket_pattern=ticket_pattern,
        )
    snapshots = _source_items(git_source)
    evidence = classify_session_evidence(
        privacy_result,
        snapshots,
        external_merge_signals=external_merge_signals,
        ticket_pattern=ticket_pattern,
    )
    evidence_by_session: dict[str, list] = {}
    for item in evidence:
        for session_id in item.session_ids:
            evidence_by_session.setdefault(session_id, []).append(item)

    work_items: list[WorkItem] = []
    for session in privacy_result.sessions:
        items = tuple(evidence_by_session.get(session.session_id, ()))
        if not items:
            continue
        snapshot = _snapshot_for(session.workspace_path, snapshots)
        branch = snapshot.active_branch if snapshot else None
        commits = snapshot.commits if snapshot else ()
        window = privacy_result.time_window
        prompt = " ".join(
            part
            for part in (
                session.summary or "",
                *(
                    event.text
                    for event in session.events
                    if event.kind.value == "user_message"
                    and window.start.astimezone(event.timestamp.tzinfo)
                    <= event.timestamp
                    < window.end.astimezone(event.timestamp.tzinfo)
                ),
            )
            if part
        )
        ticket, related = match_session_ticket(
            branch, prompt, commits, pattern=ticket_pattern
        )
        ticket_set = {ticket, *related} - {None}
        matched_commits = tuple(
            commit
            for commit in commits
            if not ticket_set
            or ticket_set.intersection(commit.ticket_keys)
            or (branch and any(branch.casefold() == ref.casefold() for ref in commit.branch_refs))
        )
        first, last = _activity_times(
            session, matched_commits, privacy_result.time_window
        )
        if ticket:
            item_id = f"ticket:{ticket}"
        else:
            workspace_slug = _slug(session.workspace_path, "workspace")
            branch_slug = _slug(branch or "", "default")
            item_id = f"ticketless:{workspace_slug}:{branch_slug}"
        work_items.append(
            WorkItem(
                work_item_id=item_id,
                ticket_key=ticket,
                related_tickets=related,
                workspace_paths=(session.workspace_path,),
                branch_names=(branch,) if branch else (),
                agents=(session.agent,),
                session_ids=(session.session_id,),
                commits=matched_commits,
                edited_files=tuple(
                    dict.fromkeys(
                        path
                        for item in items
                        for path in item.edited_files
                    )
                ),
                primary_category=min(
                    (item.category for item in items),
                    key=_CATEGORY_PRECEDENCE.__getitem__,
                ),
                evidence=items,
                first_activity_at=first,
                last_activity_at=last,
            )
        )

    reverted_warnings = tuple(
        IngestionWarning(
            code=WarningCode.LOCAL_GIT_WARNING,
            message=item.summary,
            source_path=next(
                (
                    session.workspace_path
                    for session in privacy_result.sessions
                    if session.session_id in item.session_ids
                ),
                None,
            ),
        )
        for item in evidence
        if "no matching Git changes found" in item.summary
    )
    warnings: tuple[IngestionWarning, ...] = (
        *privacy_result.warnings,
        *git_source.warnings,
        *reverted_warnings,
    )
    return EnrichmentReport(
        time_window=privacy_result.time_window,
        work_items=deduplicate_work_items(work_items),
        sources=(git_source,),
        warnings=warnings,
    )

