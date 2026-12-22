# Internal Library Contract: Session Ingestion & Time Window API

**Feature**: `001-session-readers-and-time-window`  
**Module**: `standup_ai.ingestion` & `standup_ai.time_window`

This contract defines the stable public Python interfaces consumed by downstream specs (Spec 002 Privacy & Redaction, Spec 003 Deterministic Signals, Spec 006 Local Web UI, Spec 007 Demo Mode).

---

## 1. Time Window Contract (`standup_ai.time_window`)

### `compute_time_window`
```python
def compute_time_window(
    mode: TimeWindowMode = TimeWindowMode.PREVIOUS_WORKING_DAY,
    schedule: WorkingSchedule | None = None,
    now: datetime | None = None,
    last_generated_at: datetime | None = None,
) -> tuple[TimeWindow, list[IngestionWarning]]: ...
```
- **Behavior**:
  - `PREVIOUS_WORKING_DAY`: returns `[prev_workday 00:00:00.000000, prev_workday 23:59:59.999999]` in `schedule.timezone`, skipping non-working weekdays and `schedule.holidays`. Holiday lookback is capped at `MAX_HOLIDAY_LOOKBACK_DAYS = 365`; if no working day is found within 365 days, falls back to the previous calendar day `[yesterday 00:00:00.000000, yesterday 23:59:59.999999]` and appends `WarningCode.HOLIDAY_LOOKBACK_EXCEEDED`.
  - `LAST_24H` / `LAST_48H` / `LAST_72H`: returns `[now - timedelta(hours=N), now]` in `schedule.timezone`.
  - `SINCE_LAST_GENERATED`: returns `[last_generated_at, now]` if `last_generated_at` is valid and `<= now`; otherwise falls back to `PREVIOUS_WORKING_DAY` with `fallback_used=True` and appends a `FALLBACK_WINDOW_USED` warning.
- **Errors**: Raises `ValueError` if `schedule.working_days` is empty or contains invalid weekday integers, or if `schedule.timezone` is not a valid IANA timezone.

### `LastGeneratedStore` (`standup_ai.state`)
```python
def load_last_generated_at(state_path: Path | None = None) -> tuple[datetime | None, IngestionWarning | None]: ...
def save_last_generated_at(timestamp: datetime, state_path: Path | None = None) -> Path: ...
```
- Default `state_path`: `%APPDATA%\standup-from-ai-sessions\state.json` on Windows; `$XDG_CONFIG_HOME/standup-from-ai-sessions/state.json` (fallback `~/.config/...`) on POSIX.
- Stores only `{"last_generated_at": "<ISO-8601 UTC>"}`.
- Returns `(None, None)` when `state.json` does not exist; returns `(None, IngestionWarning(code=WarningCode.INVALID_STATE_FILE, ...))` when `state.json` is corrupted or contains an invalid timestamp.

---

## 2. Session Path Resolution (`standup_ai.ingestion.paths`)

```python
@dataclass(frozen=True)
class SessionSourcePaths:
    claude_projects_dir: Path
    copilot_home_dir: Path

def resolve_default_paths(
    claude_override: str | Path | None = None,
    copilot_override: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> SessionSourcePaths: ...
```
- Claude Code default: `<USERPROFILE>/.claude/projects` (Windows) / `~/.claude/projects` (POSIX).
- Copilot CLI default: `$COPILOT_HOME` if set and non-empty, else `<USERPROFILE>/.copilot` (Windows) / `~/.copilot` (POSIX).
- Copilot session state dir: `<copilot_home_dir>/session-state`; SQLite index: `<copilot_home_dir>/session-store.db`.

---

## 3. Versioned Parser Protocol (`standup_ai.ingestion.parsers.base`)

```python
class SessionParser(Protocol):
    agent: AgentType
    format_version: str

    def can_parse(self, source: Path) -> bool: ...
    def parse(self, source: Path, context: ParseContext) -> ParseResult: ...
```
- Parsers are registered per `AgentType` in priority order (newest supported version first).
- If no registered parser matches a discovered session file/folder, the scanner skips it and emits `IngestionWarning(code=WarningCode.UNKNOWN_FORMAT_VERSION, ...)`.

---

## 4. Session Scanner Entry Point (`standup_ai.ingestion.scanner`)

```python
def scan_sessions(
    time_window: TimeWindow,
    paths: SessionSourcePaths | None = None,
    *,
    agents: Collection[AgentType] | None = None,
    workspace_filter: Callable[[str | None], bool] | None = None,
) -> SessionScanResult: ...
```
- Scans configured agent directories, parses sessions via versioned parsers, filters events strictly by `time_window.start <= event.timestamp <= time_window.end`, and returns only sessions with `>= 1` in-window event.
- Always populates `searched_paths` and `warnings` even when 0 sessions match.
- Optional `workspace_filter` allows Spec 002 to short-circuit disallowed workspaces before reading full transcript bodies:
  - For Copilot CLI, inspect `workspace.yaml` (or `session-store.db` metadata) before opening `events.jsonl`.
  - For Claude Code, inspect only the earliest JSONL header line containing `cwd` and stop immediately if `workspace_filter(cwd)` returns `False`.
  - If `workspace_path` cannot be determined (`None`), emit `WarningCode.MISSING_WORKSPACE_PATH` and evaluate `workspace_filter(None)` (so Spec 002 can exclude unknown-origin sessions by default).
