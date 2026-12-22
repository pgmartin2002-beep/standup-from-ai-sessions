from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from standup_ai.models import AgentType, IngestionWarning, TimeWindow
from standup_ai.signals._validation import require_text, utc_datetime
from standup_ai.sources.contract import OptionalSourceResult


class EvidenceCategory(str, Enum):
    APPLIED_VALIDATED = "applied_validated"
    APPLIED_PENDING_REVIEW = "applied_pending_review"
    PROPOSED_RESEARCH = "proposed_research"
    PROSE_INFERRED = "prose_inferred"


@dataclass(frozen=True)
class GitCommitInfo:
    sha: str
    short_sha: str
    timestamp: datetime
    author_email: str
    author_name: str
    subject: str
    branch_refs: tuple[str, ...] = ()
    changed_files: tuple[str, ...] = ()
    is_unpushed: bool = False
    is_merged_to_default: bool = False
    ticket_keys: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_text(self.sha, "sha")
        require_text(self.short_sha, "short_sha")
        require_text(self.subject, "subject")
        object.__setattr__(self, "timestamp", utc_datetime(self.timestamp, "timestamp"))


@dataclass(frozen=True)
class LocalGitWorkspaceSnapshot:
    workspace_path: str
    repo_root: str | None
    is_git_repo: bool
    active_branch: str | None
    is_detached_head: bool = False
    is_unborn_branch: bool = False
    is_dirty: bool = False
    uncommitted_files: tuple[str, ...] = ()
    remote_default_branch: str | None = None
    commits: tuple[GitCommitInfo, ...] = ()
    skip_reason: str | None = None
    warnings: tuple[IngestionWarning, ...] = ()

    def __post_init__(self) -> None:
        require_text(self.workspace_path, "workspace_path")
        if self.active_branch is not None:
            require_text(self.active_branch, "active_branch")
        if self.remote_default_branch is not None:
            require_text(self.remote_default_branch, "remote_default_branch")


@dataclass(frozen=True)
class ExternalMergeSignal:
    source_id: str
    workspace_path: str | None = None
    branch_name: str | None = None
    commit_shas: tuple[str, ...] = ()
    ticket_key: str | None = None
    pr_reference: str | None = None
    merged: bool = False

    def __post_init__(self) -> None:
        require_text(self.source_id, "source_id")


@dataclass(frozen=True)
class EvidenceItem:
    category: EvidenceCategory
    inferred: bool
    summary: str
    session_ids: tuple[str, ...] = ()
    edited_files: tuple[str, ...] = ()
    commit_shas: tuple[str, ...] = ()
    unchecked_plan_items: tuple[str, ...] = ()
    pr_references: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_text(self.summary, "summary")
        if not isinstance(self.category, EvidenceCategory):
            raise ValueError("category must be an EvidenceCategory")
        if self.category == EvidenceCategory.PROSE_INFERRED and not self.inferred:
            raise ValueError("prose_inferred evidence must have inferred=True")


@dataclass(frozen=True)
class WorkItem:
    work_item_id: str
    ticket_key: str | None
    related_tickets: tuple[str, ...] = ()
    workspace_paths: tuple[str, ...] = ()
    branch_names: tuple[str, ...] = ()
    agents: tuple[AgentType, ...] = ()
    session_ids: tuple[str, ...] = ()
    commits: tuple[GitCommitInfo, ...] = ()
    edited_files: tuple[str, ...] = ()
    primary_category: EvidenceCategory = EvidenceCategory.PROPOSED_RESEARCH
    evidence: tuple[EvidenceItem, ...] = ()
    first_activity_at: datetime | None = None
    last_activity_at: datetime | None = None

    def __post_init__(self) -> None:
        require_text(self.work_item_id, "work_item_id")
        if not isinstance(self.primary_category, EvidenceCategory):
            raise ValueError("primary_category must be an EvidenceCategory")
        if self.ticket_key is not None:
            require_text(self.ticket_key, "ticket_key")
        first = self.first_activity_at
        last = self.last_activity_at
        if first is not None:
            first = utc_datetime(first, "first_activity_at")
            object.__setattr__(self, "first_activity_at", first)
        if last is not None:
            last = utc_datetime(last, "last_activity_at")
            object.__setattr__(self, "last_activity_at", last)
        if first is not None and last is not None and first > last:
            raise ValueError("first_activity_at must be <= last_activity_at")


@dataclass(frozen=True)
class EnrichmentReport:
    time_window: TimeWindow
    work_items: tuple[WorkItem, ...] = ()
    sources: tuple[OptionalSourceResult[Any], ...] = ()
    warnings: tuple[IngestionWarning, ...] = ()


