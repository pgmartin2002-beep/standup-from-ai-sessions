# Data Model: Local Git Inspection and Deterministic Signals

**Feature**: `003-local-git-and-deterministic-signals`  
**Date**: 2026-12-22

All domain models are immutable (`@dataclass(frozen=True)`) using Python standard library types, consistent with `standup_ai.models` (Spec 001) and `standup_ai.privacy.models` (Spec 002).

## Shared Optional Source Contract (`standup_ai.sources.contract`)

### `SourceStatus(str, Enum)`
- `OK = "ok"` — Source ran and returned full results.
- `SKIPPED = "skipped"` — Source was intentionally disabled or not configured.
- `PARTIAL = "partial"` — Source ran, but one or more items/workspaces degraded with warnings.
- `ERROR = "error"` — Source could not run (e.g., missing binary, auth failure, fatal error); pipeline continues gracefully.

### `OptionalSourceResult(Generic[T])`
- `source_id: str` — Stable identifier (e.g., `"local_git"`, `"github"`, `"jira"`, `"outlook_calendar"`, `"google_calendar"`).
- `status: SourceStatus` — Execution outcome.
- `items: tuple[T, ...] = ()` — Extracted domain items when `status` is `OK` or `PARTIAL`.
- `skip_reason: str | None = None` — Human-readable explanation when `status != SourceStatus.OK`.
- `warnings: tuple[IngestionWarning, ...] = ()` — Non-fatal warnings collected during execution.

Validation rules:
- `source_id` MUST be non-empty.
- When `status != SourceStatus.OK`, `skip_reason` MUST be a non-empty string.

---

## Deterministic Signals & Local Git (`standup_ai.signals.models`)

### `EvidenceCategory(str, Enum)`
Ordered by deterministic progress precedence (highest to lowest):
1. `APPLIED_VALIDATED = "applied_validated"` — File edits verified merged (on remote default branch or confirmed merged PR).
2. `APPLIED_PENDING_REVIEW = "applied_pending_review"` — File edits uncommitted, in unpushed commits, on an unmerged branch, or unverified because Git/PR merge evidence is unavailable.
3. `PROPOSED_RESEARCH = "proposed_research"` — Read/search/analysis-only session or unchecked plan/task items without applied edits.
4. `PROSE_INFERRED = "prose_inferred"` — Conversational prose-only session with zero tool calls, zero plan items, and zero Git signals.

### `GitCommitInfo`
- `sha: str` — Full commit hash.
- `short_sha: str` — Abbreviated 7-char hash.
- `timestamp: datetime` — Timezone-aware UTC author timestamp.
- `author_email: str` — Author email (used for filtering, not necessarily surfaced in standup).
- `author_name: str` — Author name.
- `subject: str` — First-line commit message (scrubbed via `redact_text`).
- `branch_refs: tuple[str, ...] = ()` — Local/remote branch names decorating this commit if any.
- `changed_files: tuple[str, ...] = ()` — Repo-relative paths modified by the commit.
- `is_unpushed: bool = False` — True if not reachable from any remote-tracking ref.
- `is_merged_to_default: bool = False` — True if reachable from the local remote-tracking default branch.
- `ticket_keys: tuple[str, ...] = ()` — Ticket keys extracted from subject/branch refs.

### `LocalGitWorkspaceSnapshot`
- `workspace_path: str` — Allowed session workspace path inspected.
- `repo_root: str | None` — Resolved Git repository root (`None` if not a Git repo or unavailable).
- `is_git_repo: bool` — Whether the workspace belongs to a valid Git repository.
- `active_branch: str | None` — Current branch name on `HEAD` (`None` if detached/unborn/non-Git).
- `is_detached_head: bool = False`
- `is_unborn_branch: bool = False`
- `is_dirty: bool = False`
- `uncommitted_files: tuple[str, ...] = ()` — Repo-relative paths of modified/staged/untracked files on `HEAD`.
- `remote_default_branch: str | None = None` — E.g., `"origin/main"` or `"origin/master"`, or `None` if absent.
- `commits: tuple[GitCommitInfo, ...] = ()` — In-window, author-filtered commits across all local branches + remote default branch.
- `skip_reason: str | None = None` — Populated if this workspace could not be inspected.
- `warnings: tuple[IngestionWarning, ...] = ()`

### `ExternalMergeSignal`
Extension point for future optional sources (e.g., Spec 009 GitHub merged PRs):
- `source_id: str` — E.g., `"github"`.
- `workspace_path: str | None = None`
- `branch_name: str | None = None`
- `commit_shas: tuple[str, ...] = ()`
- `ticket_key: str | None = None`
- `pr_reference: str | None = None` — E.g., `"PR #45"`.
- `merged: bool = False`

### `EvidenceItem`
- `category: EvidenceCategory`
- `inferred: bool` — MUST be `True` whenever `category == EvidenceCategory.PROSE_INFERRED`.
- `summary: str` — Concise deterministic evidence note (e.g., `"3 edited files on dirty working tree"`, `"2 unpushed commits on feat/PROJ-123"`, `"4 unchecked plan items"`).
- `session_ids: tuple[str, ...] = ()`
- `edited_files: tuple[str, ...] = ()`
- `commit_shas: tuple[str, ...] = ()`
- `unchecked_plan_items: tuple[str, ...] = ()`
- `pr_references: tuple[str, ...] = ()`

Validation rules:
- If `category == EvidenceCategory.PROSE_INFERRED`, `inferred` MUST be `True`.

### `WorkItem`
Unified, de-duplicated unit of work grouped by ticket key (or ticketless workspace/branch):
- `work_item_id: str` — Deterministic identifier (e.g., `"ticket:PROJ-123"` or `"ticketless:<workspace_slug>:<branch>"`).
- `ticket_key: str | None` — Primary matched ticket key (`None` if ticketless).
- `related_tickets: tuple[str, ...] = ()` — Secondary ticket keys mentioned alongside the primary ticket.
- `workspace_paths: tuple[str, ...] = ()` — Contributing allowed workspace paths.
- `branch_names: tuple[str, ...] = ()` — Associated branch names.
- `agents: tuple[AgentType, ...] = ()` — Distinct contributing agents (e.g., `(AgentType.CLAUDE_CODE, AgentType.COPILOT_CLI)`).
- `session_ids: tuple[str, ...] = ()` — Contributing session IDs.
- `commits: tuple[GitCommitInfo, ...] = ()` — De-duplicated in-window local Git commits.
- `edited_files: tuple[str, ...] = ()` — De-duplicated edited file paths.
- `primary_category: EvidenceCategory` — Highest-progress category across contributing evidence items.
- `evidence: tuple[EvidenceItem, ...] = ()` — All supporting evidence items (preserving mixed-session unchecked plans and `[inferred]` flags).
- `first_activity_at: datetime | None = None` — Earliest in-window UTC timestamp.
- `last_activity_at: datetime | None = None` — Latest in-window UTC timestamp.

### `EnrichmentReport`
- `time_window: TimeWindow`
- `work_items: tuple[WorkItem, ...] = ()`
- `sources: tuple[OptionalSourceResult[Any], ...] = ()` — Includes the `"local_git"` `OptionalSourceResult` and any future optional source results.
- `warnings: tuple[IngestionWarning, ...] = ()`
