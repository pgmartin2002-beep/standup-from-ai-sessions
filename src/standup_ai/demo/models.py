"""Typed data models for the bundled synthetic demo dataset."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from standup_ai.signals.models import ExternalMergeSignal, LocalGitWorkspaceSnapshot


@dataclass(frozen=True)
class DemoGitHubItem:
    workspace: str
    ticket_key: str | None
    pr_number: int
    title: str
    state: Literal["merged", "open", "review_requested"]
    review_note: str | None = None


@dataclass(frozen=True)
class DemoJiraItem:
    workspace: str
    ticket_key: str
    summary: str
    status: str
    planned_next: str | None = None


@dataclass(frozen=True)
class DemoCalendarItem:
    workspace: str | None
    title: str
    start_iso: str
    end_iso: str
    day_bucket: Literal["yesterday", "today"]


@dataclass(frozen=True)
class DemoOptionalContext:
    github_items: tuple[DemoGitHubItem, ...] = ()
    jira_items: tuple[DemoJiraItem, ...] = ()
    calendar_items: tuple[DemoCalendarItem, ...] = ()


@dataclass(frozen=True)
class DemoDataset:
    claude_projects_dir: Path
    copilot_home_dir: Path
    reference_now: datetime
    default_allowlist: tuple[str, ...]
    default_denylist: tuple[str, ...]
    git_snapshots: dict[str, LocalGitWorkspaceSnapshot]
    external_merge_signals: tuple[ExternalMergeSignal, ...]
    optional_context: DemoOptionalContext
