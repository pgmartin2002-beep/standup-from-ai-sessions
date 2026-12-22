# Contract: Workspace Privacy, Compaction, and Redaction API

**Feature**: `002-workspace-privacy-and-redaction`  
**Date**: 2026-12-22

## 1. Settings Persistence (`standup_ai.config`)

```python
def default_config_dir(
    platform_name: str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
) -> Path: ...

def load_privacy_settings(
    config_path: Path | None = None,
) -> tuple[PrivacySettings, tuple[IngestionWarning, ...]]: ...

def save_privacy_settings(
    settings: PrivacySettings,
    config_path: Path | None = None,
) -> Path: ...
```

- `default_config_dir` resolves `%APPDATA%\standup-from-ai-sessions` on Windows (`nt`) and `$XDG_CONFIG_HOME/standup-from-ai-sessions` (fallback `~/.config/standup-from-ai-sessions`) on POSIX.
- `load_privacy_settings` returns fail-closed defaults (`PrivacySettings()`, empty allowlist) with no warnings when `config.json` does not exist, and fail-closed defaults with `WarningCode.INVALID_CONFIG_FILE` when malformed/unreadable.
- `save_privacy_settings` raises `ValueError` if any path or field contains a detected secret or disallowed secret key, and writes atomically via temp file + `os.replace`.

## 2. Workspace Discovery & Policy Evaluation (`standup_ai.privacy.workspace`)

```python
def path_is_within(candidate: str | Path, root: str | Path) -> bool: ...

def evaluate_workspace(
    workspace_path: str | None,
    settings: PrivacySettings,
) -> tuple[bool, OmissionReason | None]: ...

def discover_workspaces(
    paths: SessionSourcePaths | None = None,
    settings: PrivacySettings | None = None,
    *,
    agents: Collection[AgentType] | None = None,
) -> WorkspaceDiscoveryResult: ...
```

- `path_is_within` enforces normalized segment-boundary matching (Windows case-insensitive, POSIX case-sensitive).
- `evaluate_workspace` returns:
  - `(False, OmissionReason.MISSING_WORKSPACE_PATH)` if `workspace_path` is `None` or blank.
  - `(False, OmissionReason.MATCHED_DENYLIST)` if `workspace_path` is within any denylist entry (takes precedence over allowlist).
  - `(True, None)` if `workspace_path` is within any allowlist entry.
  - `(False, OmissionReason.OUTSIDE_ALLOWLIST)` otherwise (including empty allowlist).
- `discover_workspaces` reads only lightweight session workspace metadata—never opening full transcripts.

## 3. Local Secret Redactor (`standup_ai.privacy.redactor`)

```python
def redact_text(text: str) -> tuple[str, dict[SecretCategory, int]]: ...

def contains_secret(text: str) -> bool: ...
```

- `redact_text` deterministically replaces all detected secrets with `[REDACTED:<CATEGORY>]` and returns per-category match counts.
- `contains_secret` returns `True` if `redact_text` detects at least one secret.
- Neither function logs, raises with, or returns raw secret values.

## 4. Local Compactor (`standup_ai.privacy.compactor`)

```python
def compact_session(
    session: NormalizedSession,
    settings: PrivacySettings | None = None,
) -> CompactedSession: ...
```

- Drops `EventKind.OTHER`, bounds `TOOL_RESULT` and message lengths, enforces `max_session_chars`, preserves all `USER_MESSAGE` items, edited file paths, and UTC timestamps, and runs secret redaction across every retained field.

## 5. End-to-End Privacy Pipeline (`standup_ai.privacy.pipeline`)

```python
def run_privacy_pipeline(
    time_window: TimeWindow,
    settings: PrivacySettings | None = None,
    paths: SessionSourcePaths | None = None,
    *,
    agents: Collection[AgentType] | None = None,
) -> PrivacyPipelineResult: ...
```

- Enforces workspace filtering before full transcript parsing via Spec 001's `scan_sessions(..., workspace_filter=...)`.
- Compacts and redacts all admitted sessions.
- Returns `PrivacyPipelineResult` with `sessions`, `omissions`, `redactions`, aggregated `compaction` stats, and `warnings`, ready for Spec 003 (deterministic signal correlation), Spec 005 (draft generation), and Spec 006 (mandatory human preview UI).
