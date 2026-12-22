"""Immutable result models for the local privacy pipeline."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from types import MappingProxyType
from typing import Mapping

from standup_ai.models import (
    AgentType,
    IngestionWarning,
    PlanItem,
    TimeWindow,
    EventKind,
)


class OmissionReason(str, Enum):
    OUTSIDE_ALLOWLIST = "outside_allowlist"
    MATCHED_DENYLIST = "matched_denylist"
    MISSING_WORKSPACE_PATH = "missing_workspace_path"


class WorkspaceStatus(str, Enum):
    ALLOWED = "allowed"
    DENIED = "denied"
    UNAPPROVED = "unapproved"


class SecretCategory(str, Enum):
    PRIVATE_KEY = "PRIVATE_KEY"
    CONNECTION_STRING = "CONNECTION_STRING"
    BEARER_TOKEN = "BEARER_TOKEN"
    JWT = "JWT"
    API_KEY = "API_KEY"
    PASSWORD = "PASSWORD"


@dataclass(frozen=True)
class DiscoveredWorkspace:
    workspace_path: str
    session_count: int
    agents: tuple[AgentType, ...]
    status: WorkspaceStatus


@dataclass(frozen=True)
class WorkspaceDiscoveryResult:
    searched_paths: tuple[str, ...]
    workspaces: tuple[DiscoveredWorkspace, ...]
    missing_workspace_sessions: int
    warnings: tuple[IngestionWarning, ...] = ()


@dataclass(frozen=True)
class OmissionSummary:
    total_omitted: int = 0
    counts_by_reason: Mapping[OmissionReason, int] = field(default_factory=dict)
    excluded_workspaces: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        counts = {reason: int(self.counts_by_reason.get(reason, 0)) for reason in OmissionReason}
        object.__setattr__(self, "counts_by_reason", MappingProxyType(counts))


@dataclass(frozen=True)
class CompactedEvent:
    event_id: str
    timestamp: datetime
    kind: EventKind
    text: str
    tool_name: str | None = None
    target_paths: tuple[str, ...] = ()
    was_truncated: bool = False

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        object.__setattr__(self, "timestamp", self.timestamp.astimezone(timezone.utc))


@dataclass(frozen=True)
class CompactionStats:
    original_events: int = 0
    retained_events: int = 0
    dropped_events: int = 0
    original_chars: int = 0
    compacted_chars: int = 0
    truncated: bool = False


@dataclass(frozen=True)
class RedactionSummary:
    total_redactions: int = 0
    counts_by_category: Mapping[SecretCategory, int] = field(default_factory=dict)
    counts_by_session: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        categories = {
            category: int(self.counts_by_category.get(category, 0)) for category in SecretCategory
        }
        object.__setattr__(self, "counts_by_category", MappingProxyType(categories))
        object.__setattr__(self, "counts_by_session", MappingProxyType(dict(self.counts_by_session)))


@dataclass(frozen=True)
class CompactedSession:
    session_id: str
    agent: AgentType
    workspace_path: str
    source_path: str
    summary: str | None
    plan_items: tuple[PlanItem, ...]
    events: tuple[CompactedEvent, ...]
    edited_files: tuple[str, ...]
    compaction: CompactionStats
    redaction_count: int
    redaction_counts_by_category: Mapping[SecretCategory, int]

    def __post_init__(self) -> None:
        if not self.workspace_path.strip():
            raise ValueError("workspace_path must not be empty")
        counts = {
            category: int(self.redaction_counts_by_category.get(category, 0))
            for category in SecretCategory
        }
        object.__setattr__(self, "redaction_counts_by_category", MappingProxyType(counts))


@dataclass(frozen=True)
class PrivacyPipelineResult:
    time_window: TimeWindow
    searched_paths: tuple[str, ...]
    sessions: tuple[CompactedSession, ...]
    omissions: OmissionSummary
    redactions: RedactionSummary
    compaction: CompactionStats
    warnings: tuple[IngestionWarning, ...] = ()
