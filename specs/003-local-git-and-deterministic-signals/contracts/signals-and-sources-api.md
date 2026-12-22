# Contract: Shared Optional Source & Deterministic Signal Enrichment API

**Feature**: `003-local-git-and-deterministic-signals`  
**Date**: 2026-12-22

## 1. Shared Optional Source Contract (`standup_ai.sources.contract`)

Every optional enrichment source (Local Git in Spec 003, GitHub in Spec 009, Jira in Spec 010, Outlook 365 Calendar in Spec 011, Google Calendar in Spec 012) MUST conform to this contract:

```python
class SourceStatus(str, Enum):
    OK = "ok"
    SKIPPED = "skipped"
    PARTIAL = "partial"
    ERROR = "error"

@dataclass(frozen=True)
class OptionalSourceResult(Generic[T]):
    source_id: str
    status: SourceStatus
    items: tuple[T, ...] = ()
    skip_reason: str | None = None
    warnings: tuple[IngestionWarning, ...] = ()
```

### Contract Guarantees
1. An optional source MUST NEVER raise an unhandled exception to the orchestrator for expected operational failures (disabled config, missing CLI/binary, non-Git folder, missing credentials, network failure, timeout). Instead it returns `OptionalSourceResult` with `status` set to `SKIPPED`, `PARTIAL`, or `ERROR` and a clear human-readable `skip_reason`.
2. Downstream orchestration (Spec 005) and UI (Spec 006) inspect `EnrichmentReport.sources` uniformly to display which optional sources succeeded, degraded, or were skipped and why.

---

## 2. Local Git Inspection (`standup_ai.signals.local_git`)

```python
def inspect_local_git_workspaces(
    workspace_paths: Sequence[str],
    time_window: TimeWindow,
    *,
    enabled: bool = True,
    command_timeout_seconds: float = 2.0,
    ticket_pattern: str = DEFAULT_TICKET_PATTERN,
) -> OptionalSourceResult[LocalGitWorkspaceSnapshot]:
    ...
```

### Guarantees
- **Allowlist boundary**: Caller passes only allowed workspace paths from Spec 002 `CompactedSession.workspace_path`. Deduplicates normalized paths so multiple sessions in the same repo trigger only one Git inspection per repo.
- **Zero-auth & zero-network**: Never executes `git fetch`, `git pull`, or remote commands; sets `GIT_TERMINAL_PROMPT=0` and `GIT_OPTIONAL_LOCKS=0`.
- **Disabled / missing git**: Returns `SourceStatus.SKIPPED` (when `enabled=False`) or `SourceStatus.ERROR` (when `git` binary is unavailable) with a clear `skip_reason`.
- **Per-workspace graceful degradation**: Non-Git folders, corrupted `.git`, unborn branches, detached HEAD, missing remotes, or timeouts degrade only that workspace (setting source status to `PARTIAL` if some workspaces succeeded and others degraded, or `SKIPPED`/`ERROR` if none could be inspected).
- **Secret redaction**: Every commit subject and branch name is scrubbed through `standup_ai.privacy.redactor.redact_text()` before being stored in `LocalGitWorkspaceSnapshot`.

---

## 3. Deterministic Classification & Enrichment Pipeline (`standup_ai.signals.pipeline`)

```python
def enrich_sessions(
    privacy_result: PrivacyPipelineResult,
    *,
    enable_local_git: bool = True,
    external_merge_signals: Sequence[ExternalMergeSignal] = (),
    ticket_pattern: str = DEFAULT_TICKET_PATTERN,
    git_timeout_seconds: float = 2.0,
) -> EnrichmentReport:
    ...
```

### Guarantees
1. **Honest validation invariant**: `EvidenceCategory.APPLIED_VALIDATED` is emitted ONLY when a file-editing session is backed by either a verified `is_merged_to_default=True` local commit or an `ExternalMergeSignal(merged=True)`. When `enable_local_git=False` or Git is unavailable/non-Git/remote-less (and no `ExternalMergeSignal(merged=True)` matches), `APPLIED_VALIDATED` is NEVER emitted.
2. **Prose-only invariant**: Any `EvidenceItem` with `EvidenceCategory.PROSE_INFERRED` ALWAYS has `inferred=True`.
3. **Time-window attribution**: Only events and commits inside `privacy_result.time_window` contribute to classification and `WorkItem` timestamps.
4. **Multi-agent de-duplication**: Multiple sessions (across Claude Code and Copilot CLI) and local Git commits matching the same primary ticket key collapse into one `WorkItem` with deduplicated `agents`, `session_ids`, `commits`, and `edited_files`.
