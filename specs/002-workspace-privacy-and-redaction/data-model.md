# Data Model: Workspace Privacy, Local Compaction, and Secret Redaction

**Feature**: `002-workspace-privacy-and-redaction`  
**Date**: 2026-12-22

All models are immutable (`@dataclass(frozen=True)`) Python 3.11+ dataclasses using `str, Enum` codes, consistent with `src/standup_ai/models.py`.

## Enumerations

### `OmissionReason(str, Enum)`
- `OUTSIDE_ALLOWLIST = "outside_allowlist"` — Session workspace path is not inside any configured allowlist root (including when allowlist is empty).
- `MATCHED_DENYLIST = "matched_denylist"` — Session workspace path matches or descends from a configured denylist path.
- `MISSING_WORKSPACE_PATH = "missing_workspace_path"` — Session has no resolvable workspace path (`None` or empty).

### `WorkspaceStatus(str, Enum)`
- `ALLOWED = "allowed"` — Workspace matches allowlist and is not denied.
- `DENIED = "denied"` — Workspace matches denylist (takes precedence over allowlist).
- `UNAPPROVED = "unapproved"` — Workspace does not match any allowlist root.

### `SecretCategory(str, Enum)`
- `PRIVATE_KEY = "PRIVATE_KEY"`
- `CONNECTION_STRING = "CONNECTION_STRING"`
- `BEARER_TOKEN = "BEARER_TOKEN"`
- `JWT = "JWT"`
- `API_KEY = "API_KEY"`
- `PASSWORD = "PASSWORD"`

Placeholder format for every category: `[REDACTED:<CATEGORY.value>]` (e.g., `[REDACTED:API_KEY]`).

### `WarningCode` additions (`src/standup_ai/models.py`)
- `INVALID_CONFIG_FILE = "invalid_config_file"` — `config.json` is malformed, has invalid schema types, or is unreadable; fail-closed defaults applied.
- `SECRET_REJECTED_IN_CONFIG = "secret_rejected_in_config"` — Secret-bearing field or value detected and rejected during config validation.

---

## Entities

### `PrivacySettings` (`src/standup_ai/config.py`)
Persisted in `<config_dir>/config.json`.
- `workspace_allowlist: tuple[str, ...] = ()` — Normalized, deduplicated allowed workspace root paths. Empty by default (fail-closed).
- `workspace_denylist: tuple[str, ...] = ()` — Normalized, deduplicated denied workspace paths. Takes precedence over allowlist.
- `max_tool_output_chars: int = 300` — Max characters retained per `TOOL_RESULT` event (`>= 50`).
- `max_message_chars: int = 2000` — Max characters retained per `USER_MESSAGE` or `ASSISTANT_MESSAGE` (`>= 100`).
- `max_session_chars: int = 12000` — Max total compacted text characters per session (`>= 500`).

Validation invariants:
- Paths are normalized via `normalize_workspace_path` and deduplicated while preserving order.
- Empty/whitespace-only paths are dropped.
- Numeric bounds must be positive integers meeting minimums.
- Plain-text persistence rejects any secret key names or values matching `SecretCategory` patterns (`ValueError` on save; stripped/rejected with warning on load).

### `DiscoveredWorkspace` (`src/standup_ai/privacy/models.py`)
- `workspace_path: str` — Normalized workspace path.
- `session_count: int` — Number of local sessions associated with this workspace.
- `agents: tuple[AgentType, ...]` — Distinct agents that produced sessions in this workspace.
- `status: WorkspaceStatus` — Evaluation against current `PrivacySettings`.

### `WorkspaceDiscoveryResult` (`src/standup_ai/privacy/models.py`)
- `searched_paths: tuple[str, ...]`
- `workspaces: tuple[DiscoveredWorkspace, ...]` — Sorted deterministically by normalized path.
- `missing_workspace_sessions: int` — Count of sessions whose workspace path could not be resolved.
- `warnings: tuple[IngestionWarning, ...] = ()`

### `OmissionSummary` (`src/standup_ai/privacy/models.py`)
- `total_omitted: int` — Sum of all excluded sessions.
- `counts_by_reason: Mapping[OmissionReason, int]` — Counts for `OUTSIDE_ALLOWLIST`, `MATCHED_DENYLIST`, `MISSING_WORKSPACE_PATH`.
- `excluded_workspaces: tuple[str, ...]` — Sorted distinct normalized workspace paths that were excluded (for easy user review / one-click allowlisting in UI).

### `CompactedEvent` (`src/standup_ai/privacy/models.py`)
- `event_id: str`
- `timestamp: datetime` — Timezone-aware UTC.
- `kind: EventKind` — One of `USER_MESSAGE`, `ASSISTANT_MESSAGE`, `TOOL_CALL`, `TOOL_RESULT`.
- `text: str` — Compacted and secret-redacted text.
- `tool_name: str | None = None`
- `target_paths: tuple[str, ...] = ()` — Redacted target paths.
- `was_truncated: bool = False`

### `CompactionStats` (`src/standup_ai/privacy/models.py`)
- `original_events: int`
- `retained_events: int`
- `dropped_events: int`
- `original_chars: int`
- `compacted_chars: int`
- `truncated: bool`

### `RedactionSummary` (`src/standup_ai/privacy/models.py`)
- `total_redactions: int`
- `counts_by_category: Mapping[SecretCategory, int]`
- `counts_by_session: Mapping[str, int]` — Keyed by `session_id`; only sessions with `>= 1` redaction (or all included sessions with counts). Never contains raw secret values.

### `CompactedSession` (`src/standup_ai/privacy/models.py`)
- `session_id: str`
- `agent: AgentType`
- `workspace_path: str` — Guaranteed non-empty (unknown workspaces are excluded by default).
- `source_path: str`
- `summary: str | None` — Redacted session summary/title.
- `plan_items: tuple[PlanItem, ...]` — Redacted plan items.
- `events: tuple[CompactedEvent, ...]` — Chronological compacted & redacted events.
- `edited_files: tuple[str, ...]` — Deduplicated, sorted target file paths from events.
- `compaction: CompactionStats`
- `redaction_count: int`
- `redaction_counts_by_category: Mapping[SecretCategory, int]` — Per-category counts of secrets redacted within this session (never containing raw secret values).

### `PrivacyPipelineResult` (`src/standup_ai/privacy/models.py`)
- `time_window: TimeWindow`
- `searched_paths: tuple[str, ...]`
- `sessions: tuple[CompactedSession, ...]`
- `omissions: OmissionSummary`
- `redactions: RedactionSummary`
- `compaction: CompactionStats` — Aggregated totals across all included sessions.
- `warnings: tuple[IngestionWarning, ...] = ()`
