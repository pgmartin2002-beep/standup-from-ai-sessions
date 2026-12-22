# Research: Workspace Privacy, Local Compaction, and Secret Redaction

**Feature**: `002-workspace-privacy-and-redaction`  
**Date**: 2026-12-22

## Decision 1: Zero New Runtime Dependencies

- **Decision**: Implement workspace filtering, settings persistence, transcript compaction, and secret redaction using Python 3.11+ standard library only (`re`, `json`, `os`, `pathlib`, `dataclasses`, `collections`, `tempfile`).
- **Rationale**: Keeps installation on Windows fast and pure-Python (Constitution Principle V, ADR-001), avoids native C/Rust build toolchains, and keeps processing well under the 2-second target for 100 sessions (`SC-005`).
- **Alternatives considered**:
  - `detect-secrets` / `trufflehog` / `presidio`: heavy dependency trees, slower startup, external binaries or NLP models, and higher false-positive rates on engineering prose/commit SHAs.
  - `pydantic`: unnecessary overhead when frozen stdlib dataclasses already match Spec 001's `models.py` conventions.

## Decision 2: Segment-Boundary Cross-Platform Path Matching

- **Decision**: Reuse and extend `normalize_workspace_path` from `src/standup_ai/ingestion/paths.py`, comparing paths on segment boundaries (`candidate == root` or `candidate.startswith(root + sep)`), with case-folding for Windows paths (drive-letter `C:\...` or UNC `\\server\share\...`) and case-preserving comparison for POSIX paths (`/...`).
- **Rationale**: Prevents sibling-prefix collisions (`C:\work\app` vs `C:\work\app-private`), handles mixed `/` and `\`, resolves `..` and `.`, strips trailing separators (while preserving drive roots like `C:\` and `/`), and ensures denylist entries always override allowlist entries regardless of nesting depth.
- **Alternatives considered**:
  - `Path.is_relative_to()`: depends on the host OS `Path` flavor, which makes testing Windows rules on POSIX or vice versa harder; explicit Windows/POSIX flavor detection matching Spec 001's `normalize_workspace_path` is deterministic across platforms.

## Decision 3: Enforcing Pre-Parse Exclusion with Omission Tracking

- **Decision**: Leverage Spec 001's `scan_sessions(..., workspace_filter=...)` hook by wrapping `evaluate_workspace(workspace, settings)` in a stateful filter callback that records every excluded candidate's `OmissionReason` (`outside_allowlist`, `matched_denylist`, `missing_workspace_path`) and normalized workspace path before returning `False`.
- **Rationale**: Spec 001's `scan_sessions` already invokes `workspace_filter` after lightweight workspace metadata extraction (`_claude_workspace` / `copilot_workspace_path`) and *before* `parser.parse()`. Tracking omissions inside this filter guarantees zero full transcript reads on excluded sessions (`FR-005`, `SC-001`) without duplicating scanner traversal logic.
- **Alternatives considered**:
  - Filtering after `scan_sessions()` returns: violates Constitution Principle I and `FR-005` because excluded transcripts would have been opened and parsed first.

## Decision 4: Deterministic Ordered Secret Redaction Engine

- **Decision**: Compile a prioritized list of deterministic regex rules ordered from most specific / multi-line to generic key-value patterns:
  1. `PRIVATE_KEY`: Multi-line PEM blocks (`-----BEGIN [A-Z0-9 ]*PRIVATE KEY----- ... -----END [A-Z0-9 ]*PRIVATE KEY-----`).
  2. `CONNECTION_STRING`: URI credentials (`(?:postgres|postgresql|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|amqp|amqps|mssql|sqlserver|https?|ftp)://[^/\s:@]+:[^/\s@]+@[^\s"'<>]+`) and ADO/ODBC-style `Password=...;User ID=...` connection strings.
  3. `BEARER_TOKEN`: HTTP `Authorization: Bearer <token>`, `Bearer <token>`, and `Authorization: Basic <b64>` headers.
  4. `JWT`: 3-segment base64url JWTs starting with `eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}`.
  5. `API_KEY`: High-signal provider prefixes (`gh[pousr]_[A-Za-z0-9]{20,}`, `github_pat_[A-Za-z0-9_]{20,}`, `sk-ant-[A-Za-z0-9_-]{16,}`, `sk-(?:proj-)?[A-Za-z0-9_-]{20,}`, `(?:AKIA|ASIA)[0-9A-Z]{16}`, `xox[baprs]-[A-Za-z0-9-]{10,}`, `AIza[0-9A-Za-z_-]{35}`).
  6. `PASSWORD`: Explicit credential assignments (`(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|private[_-]?key)\s*[:=]\s*["']?([^\s"';,]{6,})["']?`), preserving the key name and replacing only the secret value with `[REDACTED:PASSWORD]` (or `[REDACTED:API_KEY]` for `api_key` / `access_token`).
- **Rationale**: Ordering multi-line PEM blocks and connection strings before generic patterns prevents partial/nested replacements. Requiring structured prefixes or explicit credential keys ensures 0% false positives on git commit SHAs (40-char hex), Windows/POSIX file paths, Jira keys (`PROJ-123`), and public HTTPS URLs (`SC-003`).
- **Alternatives considered**:
  - Shannon entropy scanning alone: notorious for false positives on base64 hashes, git SHAs, UUIDs, and minified code snippets.

## Decision 5: Local Transcript Compaction Strategy

- **Decision**: Two-stage local compaction per allowed session:
  1. **Event filtering & per-item bounding**: Drop `EventKind.OTHER` noise events; keep `USER_MESSAGE`, `ASSISTANT_MESSAGE`, `TOOL_CALL`, and `TOOL_RESULT`. Bound `TOOL_RESULT` text to `max_tool_output_chars` (default `300`) and individual message text to `max_message_chars` (default `2000`), appending `… [truncated]` when shortened. Always preserve `tool_name`, `target_paths`, and UTC `timestamp`.
  2. **Per-session budget enforcement**: Cap total retained text per session at `max_session_chars` (default `12000`). If over budget, retain all `USER_MESSAGE` items and file-editing `TOOL_CALL` items first, then allocate remaining budget to the most recent `ASSISTANT_MESSAGE` and `TOOL_RESULT` items, preserving chronological order and marking `truncated = True` in `CompactionStats`.
- **Rationale**: Real Copilot CLI sessions observed locally have >50% `EventKind.OTHER` events and large tool outputs. Dropping `OTHER` and bounding tool results immediately achieves >70% size reduction (`SC-004`) while preserving 100% of user prompts, edited file paths, key decisions, and timestamps.

## Decision 6: Settings Persistence & Anti-Secret Validation

- **Decision**: Store settings as JSON in `<config_dir>/config.json`, using a shared `default_config_dir()` helper (`%APPDATA%\standup-from-ai-sessions\` on Windows, `$XDG_CONFIG_HOME/standup-from-ai-sessions/` or `~/.config/standup-from-ai-sessions/` on POSIX) also reused by `state.py`. Write atomically via a temporary file in the same directory + `os.replace()`. On save and load, reject known secret key names (e.g., `api_key`, `token`, `password`, `secret`, `pat`, `credentials`) and scan string values with the redactor so no secret can ever be written to plain-text config (`FR-010`).
- **Rationale**: Matches Constitution Principle I & V, prevents torn writes on Windows, and fails closed to empty allowlist with `WarningCode.INVALID_CONFIG_FILE` if `config.json` is malformed or unreadable.
