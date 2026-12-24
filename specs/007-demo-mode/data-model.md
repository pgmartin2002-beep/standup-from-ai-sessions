# Data Model: Demo Mode (`007-demo-mode`)

## Core Domain Entities (`src/standup_ai/demo/models.py`)

### `DemoGitHubItem`
- `workspace: str` — Synthetic workspace path (e.g., `C:\demo-workspace\acme-payments`)
- `ticket_key: str | None` — Related ticket key (e.g., `AUTH-412`)
- `pr_number: int` — Synthetic PR number (e.g., `418`)
- `title: str` — PR title
- `state: Literal["merged", "open", "review_requested"]`
- `review_note: str | None` — Optional blocker/review note

### `DemoJiraItem`
- `workspace: str`
- `ticket_key: str` — e.g., `AUTH-412`, `DATA-108`, `PLAT-205`
- `summary: str`
- `status: str` — e.g., `Done`, `In Review`, `In Progress`
- `planned_next: str | None` — Planned follow-up step for `Planned today`

### `DemoCalendarItem`
- `workspace: str | None` — Associated workspace or `None` for team-wide meeting
- `title: str` — e.g., `Payments Architecture Sync`, `Sprint 14 Demo`
- `start_iso: str` — ISO-8601 timestamp
- `end_iso: str` — ISO-8601 timestamp
- `day_bucket: Literal["yesterday", "today"]`

### `DemoOptionalContext`
- `github_items: tuple[DemoGitHubItem, ...]`
- `jira_items: tuple[DemoJiraItem, ...]`
- `calendar_items: tuple[DemoCalendarItem, ...]`

### `DemoDataset`
- `claude_projects_dir: Path` — Resolved path to bundled `data/claude_projects`
- `copilot_home_dir: Path` — Resolved path to bundled `data/copilot_home`
- `reference_now: datetime` — Fixed UTC reference timestamp aligned with fixture events (`2026-03-19T09:00:00Z`)
- `default_allowlist: tuple[str, ...]` — Default allowed synthetic work workspaces
- `default_denylist: tuple[str, ...]` — Default denylisted synthetic subfolder
- `git_snapshots: dict[str, LocalGitWorkspaceSnapshot]` — Pre-built synthetic Git snapshots keyed by normalized workspace path
- `external_merge_signals: tuple[ExternalMergeSignal, ...]` — Synthetic PR merge signals for deterministic `APPLIED_VALIDATED` classification
- `optional_context: DemoOptionalContext` — Synthetic GitHub, Jira, and Calendar context

## Provider Enum Extension (`src/standup_ai/providers/models.py`)
- `ProviderCategory.DEMO = "demo"`
- `ProviderId.DEMO_MOCK = "demo_mock"`
- `PROVIDER_CATEGORIES[ProviderId.DEMO_MOCK] = ProviderCategory.DEMO`

## In-Memory Demo State (`StandupWebService` when `demo_mode=True`)
- `_demo_mode: bool`
- `_demo_dataset: DemoDataset | None`
- `_demo_privacy: PrivacySettings | None`
- `_demo_schedule: WorkingSchedule | None`
- `_demo_provider_cfg: ProviderConfig | None`
- `_demo_preferences: StandupPreferences | None`
- `_demo_last_generated_at: datetime | None`

## Web API Schema Additions (`src/standup_ai/web/schemas.py`)
- `BootstrapResponseDTO.demo_mode: bool = False`
- `StandupPreviewDTO.demo_mode: bool = False`
- `DemoResetResponseDTO`: returns updated `BootstrapResponseDTO` after resetting in-memory demo state to initial defaults.
