"""Local workspace privacy, transcript compaction, and secret redaction."""

from standup_ai.privacy.compactor import compact_session
from standup_ai.privacy.models import (
    CompactedEvent,
    CompactedSession,
    CompactionStats,
    DiscoveredWorkspace,
    OmissionReason,
    OmissionSummary,
    PrivacyPipelineResult,
    RedactionSummary,
    SecretCategory,
    WorkspaceDiscoveryResult,
    WorkspaceStatus,
)
from standup_ai.privacy.pipeline import run_privacy_pipeline
from standup_ai.privacy.redactor import contains_secret, redact_text
from standup_ai.privacy.workspace import discover_workspaces, evaluate_workspace, path_is_within

__all__ = [
    "CompactedEvent",
    "CompactedSession",
    "CompactionStats",
    "DiscoveredWorkspace",
    "OmissionReason",
    "OmissionSummary",
    "PrivacyPipelineResult",
    "RedactionSummary",
    "SecretCategory",
    "WorkspaceDiscoveryResult",
    "WorkspaceStatus",
    "compact_session",
    "contains_secret",
    "discover_workspaces",
    "evaluate_workspace",
    "path_is_within",
    "redact_text",
    "run_privacy_pipeline",
]
