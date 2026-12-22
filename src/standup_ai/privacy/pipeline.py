"""Workspace-gated end-to-end privacy processing for local sessions."""

from collections import Counter
from typing import Collection

from standup_ai.config import PrivacySettings
from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.ingestion.scanner import scan_sessions
from standup_ai.models import AgentType, TimeWindow
from standup_ai.privacy.compactor import compact_session
from standup_ai.privacy.models import (
    CompactionStats,
    OmissionReason,
    OmissionSummary,
    PrivacyPipelineResult,
    RedactionSummary,
    SecretCategory,
)
from standup_ai.privacy.workspace import evaluate_workspace


def run_privacy_pipeline(
    time_window: TimeWindow,
    settings: PrivacySettings | None = None,
    paths: SessionSourcePaths | None = None,
    *,
    agents: Collection[AgentType] | None = None,
) -> PrivacyPipelineResult:
    settings = settings or PrivacySettings()
    omission_counts: Counter = Counter()
    excluded_workspaces: set[str] = set()

    def workspace_filter(workspace: str | None) -> bool:
        allowed, reason = evaluate_workspace(workspace, settings)
        if not allowed and reason is not None:
            omission_counts[reason] += 1
            if workspace and workspace.strip():
                from standup_ai.ingestion.paths import normalize_workspace_path

                excluded_workspaces.add(normalize_workspace_path(workspace))
        return allowed

    scan = scan_sessions(
        time_window,
        paths,
        agents=agents,
        workspace_filter=workspace_filter,
    )
    compacted = tuple(compact_session(session, settings) for session in scan.sessions)
    redaction_counts: Counter = Counter()
    redactions_by_session: dict[str, int] = {}
    for session in compacted:
        redaction_counts.update(session.redaction_counts_by_category)
        if session.redaction_count:
            redactions_by_session[session.session_id] = session.redaction_count
    category_counts = {
        category: int(redaction_counts[category]) for category in SecretCategory
    }
    aggregate = CompactionStats(
        original_events=sum(session.compaction.original_events for session in compacted),
        retained_events=sum(session.compaction.retained_events for session in compacted),
        dropped_events=sum(session.compaction.dropped_events for session in compacted),
        original_chars=sum(session.compaction.original_chars for session in compacted),
        compacted_chars=sum(session.compaction.compacted_chars for session in compacted),
        truncated=any(session.compaction.truncated for session in compacted),
    )
    omissions = OmissionSummary(
        total_omitted=sum(omission_counts.values()),
        counts_by_reason={
            reason: int(omission_counts[reason]) for reason in OmissionReason
        },
        excluded_workspaces=tuple(sorted(excluded_workspaces, key=str.casefold)),
    )
    return PrivacyPipelineResult(
        time_window=time_window,
        searched_paths=scan.searched_paths,
        sessions=compacted,
        omissions=omissions,
        redactions=RedactionSummary(
            total_redactions=sum(category_counts.values()),
            counts_by_category=category_counts,
            counts_by_session=redactions_by_session,
        ),
        compaction=aggregate,
        warnings=scan.warnings,
    )
