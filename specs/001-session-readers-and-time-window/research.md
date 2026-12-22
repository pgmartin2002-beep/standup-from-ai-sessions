# Phase 0 Research: Session Readers and Time Window

**Feature**: `001-session-readers-and-time-window`  
**Date**: 2026-12-22

## 1. Python Domain Models & Packaging on Windows
- **Decision**: Use Python `>=3.11` with `src/` layout (`src/standup_ai/`), standard library `dataclasses` + `enum` for Spec 001 domain models, `PyYAML` for `workspace.yaml`, `tzdata` for Windows IANA timezone support, and `pytest` for testing.
- **Rationale**:
  - ADR-001 selects Python + FastAPI + lightweight static UI with zero native C++ compilation on Windows.
  - Using stdlib `dataclasses` in the core ingestion layer keeps Spec 001 lightweight, fast, and independent of web-framework serialization (FastAPI/Pydantic can wrap or convert these models cleanly in Spec 006).
  - Windows does not ship an IANA timezone database in the OS; `tzdata` ensures `zoneinfo.ZoneInfo` works identically on Windows and POSIX, including DST transitions (23h/25h days).
  - The stdlib only exposes the host timezone as a fixed offset, not as an IANA name. `tzlocal` (pure Python) resolves the name on Windows and POSIX, so the default schedule follows the user's local time.
- **Alternatives considered**:
  - *Pydantic v2 models directly in Spec 001*: Adds binary wheel dependency (`pydantic-core`) to the lowest-level core package and can lag behind newest Python releases (e.g., 3.15). Deferred to the HTTP API layer in Spec 006.
  - *`pytz`*: Deprecated in favor of stdlib `zoneinfo` + `tzdata`.

## 2. Reading Copilot CLI `session-store.db` Safely
- **Decision**: Open `session-store.db` using Python stdlib `sqlite3` in read-only URI mode (`sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)`) and handle `sqlite3.Error` gracefully with a structured warning.
- **Rationale**:
  - A developer may run the standup tool while an active Copilot CLI session has `session-store.db` open. Read-only URI mode prevents accidental database creation, writes, or lock contention.
  - Per Clarification Q2, `events.jsonl` is the primary source for full messages and tool calls; `session-store.db` (`sessions`, `turns`, `session_files` tables) enriches metadata (`cwd`, `repository`, `branch`, `summary`) and serves as a fallback when `events.jsonl` is absent.
- **Alternatives considered**:
  - *Copying the SQLite file to a temp folder first*: Unnecessary I/O overhead when read-only mode + short timeout handles typical local access; can be added later only if WAL lock issues appear in practice.
  - *Ignoring `session-store.db`*: Would lose fallback capability and clean repo/branch metadata when `workspace.yaml` is missing.

## 3. Versioned Parser Architecture (Claude Code & Copilot CLI)
- **Decision**: Implement a per-agent parser registry (`ParserRegistry`) holding ordered versioned parser classes (`ClaudeCodeV1Parser`, `CopilotCliV1Parser`). Each parser implements `can_parse(source) -> bool` and `parse(source) -> ParsedSessionResult`.
- **Rationale**:
  - Constitution Principle IV mandates versioned parsers per agent so undocumented transcript schema changes degrade gracefully with a visible warning (`unknown_format_version`) instead of crashing.
  - Adding a `v2` parser later requires registering a new parser class + synthetic fixture set without modifying `v1` logic.
  - Line-by-line JSONL parsing catches `json.JSONDecodeError` per line, emits a `malformed_line` warning with line number, and continues parsing the rest of the file. Lines with invalid UTF-8 are handled the same way.
  - Claude Code records carry a `version` field with the CLI release (e.g. `"2.0.75"`), not a transcript format version. Dotted releases are ignored for format detection; only an explicit format version can reject a session.
- **Alternatives considered**:
  - *Single monolithic parser with `if/else` checks*: Harder to test per format version and more likely to silently misparse new schemas.

## 4. Path Resolution & Normalization on Windows
- **Decision**: Resolve paths using `pathlib.Path` with `os.path.expandvars` and `Path.expanduser()`, honoring `COPILOT_HOME` for Copilot CLI, `%USERPROFILE%` on Windows, and `%APPDATA%\standup-from-ai-sessions\` (Windows) / `$XDG_CONFIG_HOME/standup-from-ai-sessions/` (POSIX) for local state (`state.json`). Normalize workspace paths with `os.path.normpath` (and drive-letter casing normalization on Windows) while preserving original path fidelity.
- **Rationale**:
  - Constitution Principle V requires Windows-first path handling (`%USERPROFILE%`, `%APPDATA%`, backslashes, `COPILOT_HOME`) while remaining cross-platform.
  - Normalizing drive letter casing (`c:\...` vs `C:\...`) and mixed separators (`/` vs `\`) prevents duplicate workspace discovery in Spec 002.
- **Alternatives considered**:
  - *Calling `Path.resolve(strict=True)` on `cwd` values from transcripts*: Fails when a historical session references a deleted/renamed directory or a POSIX path inside a synthetic test fixture running on Windows. String/logical path normalization works reliably on synthetic fixtures too.

## 5. Time Window Calculation & DST Handling
- **Decision**: Compute `TimeWindow` using timezone-aware `datetime` objects (`zoneinfo.ZoneInfo`) with explicit `now` injection for deterministic testing. For `previous_working_day`, step backward calendar day by day in the user's timezone until finding a day whose weekday is in `working_days` and whose ISO date (`YYYY-MM-DD`) is not in `holidays` (capped at 366 days lookback), then set `start = 00:00:00.000000` on that day and `end = 23:59:59.999999` on the calendar day before today, in that timezone.
- **Rationale**:
  - Per Clarification Q1, ending just before today prevents overlap between consecutive daily standups, and starting at the previous working day keeps weekend and holiday work.
  - Computing start/end in the user's local `ZoneInfo` automatically handles 23-hour and 25-hour DST days accurately when comparing against UTC event timestamps.
- **Alternatives considered**:
  - *Subtracting 24h in UTC*: Breaks midnight attribution in non-UTC timezones and across DST transitions.
