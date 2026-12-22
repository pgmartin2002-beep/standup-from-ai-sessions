# Data Model: Session Readers and Time Window

**Feature**: `001-session-readers-and-time-window`  
**Date**: 2026-12-22

## Enumerations

### `AgentType`
- `CLAUDE_CODE = "claude_code"`
- `COPILOT_CLI = "copilot_cli"`

### `TimeWindowMode`
- `PREVIOUS_WORKING_DAY = "previous_working_day"`
- `LAST_24H = "last_24h"`
- `LAST_48H = "last_48h"`
- `LAST_72H = "last_72h"`
- `SINCE_LAST_GENERATED = "since_last_generated"`

### `EventKind`
- `USER_MESSAGE = "user_message"`
- `ASSISTANT_MESSAGE = "assistant_message"`
- `TOOL_CALL = "tool_call"`
- `TOOL_RESULT = "tool_result"`
- `OTHER = "other"`

### `WarningCode`
- `UNKNOWN_FORMAT_VERSION = "unknown_format_version"`
- `MALFORMED_LINE = "malformed_line"`
- `MISSING_TIMESTAMP = "missing_timestamp"`
- `MISSING_COMPANION_FILE = "missing_companion_file"`
- `MISSING_WORKSPACE_PATH = "missing_workspace_path"`
- `SQLITE_READ_ERROR = "sqlite_read_error"`
- `FALLBACK_WINDOW_USED = "fallback_window_used"`
- `HOLIDAY_LOOKBACK_EXCEEDED = "holiday_lookback_exceeded"`
- `INVALID_STATE_FILE = "invalid_state_file"`

---

## Core Entities

### `WorkingSchedule`
| Field | Type | Required | Default / Validation |
|---|---|---|---|
| `working_days` | `frozenset[int]` | Yes | `{0, 1, 2, 3, 4}` (Mon=0..Sun=6); MUST be non-empty, values in `0..6` |
| `timezone` | `str` | Yes | Host local IANA timezone (e.g. `"Europe/Madrid"` or `"UTC"`); MUST resolve via `ZoneInfo` |
| `holidays` | `frozenset[date]` | No | Empty set; parsed from `YYYY-MM-DD` strings |

### `TimeWindow`
| Field | Type | Required | Description |
|---|---|---|---|
| `start` | `datetime` (tz-aware) | Yes | Inclusive window start in `timezone` |
| `end` | `datetime` (tz-aware) | Yes | Inclusive window end in `timezone` (`start <= end`) |
| `mode` | `TimeWindowMode` | Yes | Requested or effective mode |
| `timezone` | `str` | Yes | IANA timezone name used for calculation |
| `fallback_used` | `bool` | Yes | `True` when `since_last_generated` fell back to `previous_working_day` |

### `PlanItem`
| Field | Type | Required | Description |
|---|---|---|---|
| `text` | `str` | Yes | Checklist item text extracted from `plan.md` |
| `completed` | `bool` | Yes | `True` for `- [x]` / `- [X]`, `False` for `- [ ]` |

### `SessionEvent`
| Field | Type | Required | Description |
|---|---|---|---|
| `event_id` | `str` | Yes | Source event UUID or deterministic line index fallback |
| `timestamp` | `datetime` (tz-aware, UTC) | Yes | Event timestamp normalized to UTC |
| `kind` | `EventKind` | Yes | Normalized event category |
| `text` | `str` | No | Message text or summary payload (default `""`) |
| `tool_name` | `str \| None` | No | Tool identifier for `TOOL_CALL` / `TOOL_RESULT` (e.g. `edit`, `Write`, `powershell`) |
| `target_paths` | `tuple[str, ...]` | No | File paths targeted by file-editing or file-reading tool calls |

### `NormalizedSession`
| Field | Type | Required | Description |
|---|---|---|---|
| `agent` | `AgentType` | Yes | Originating coding agent |
| `format_version` | `str` | Yes | Matched parser version (e.g. `"v1"`) |
| `session_id` | `str` | Yes | Unique session identifier within the agent |
| `workspace_path` | `str \| None` | No | Normalized workspace (`cwd`); `None` if undeterminable (emits `MISSING_WORKSPACE_PATH`) |
| `repository` | `str \| None` | No | Repository name/slug when present in metadata |
| `branch` | `str \| None` | No | Active Git branch when present in metadata |
| `summary` | `str \| None` | No | Optional session title/summary from metadata |
| `plan_items` | `tuple[PlanItem, ...]` | No | Checklist items parsed from `plan.md` when present |
| `source_path` | `str` | Yes | Primary file/directory path from which the session was read |
| `events` | `tuple[SessionEvent, ...]` | Yes | Chronologically ordered in-window events (non-empty for active scan results) |

### `IngestionWarning`
| Field | Type | Required | Description |
|---|---|---|---|
| `code` | `WarningCode` | Yes | Machine-readable warning code |
| `message` | `str` | Yes | Clear human-readable explanation |
| `agent` | `AgentType \| None` | No | Related agent if applicable |
| `source_path` | `str \| None` | No | Affected file or directory path |
| `line_number` | `int \| None` | No | 1-based line number for `MALFORMED_LINE` / `MISSING_TIMESTAMP` |

### `SessionScanResult`
| Field | Type | Required | Description |
|---|---|---|---|
| `time_window` | `TimeWindow` | Yes | Resolved active time window |
| `searched_paths` | `tuple[str, ...]` | Yes | Exact root directories inspected during the scan |
| `sessions` | `tuple[NormalizedSession, ...]` | Yes | Matched sessions containing >=1 in-window event |
| `warnings` | `tuple[IngestionWarning, ...]` | Yes | All non-fatal warnings collected during discovery, windowing, and parsing |

---

## Relationships & Invariants

1. `SessionScanResult` **1 → 1** `TimeWindow` and **1 → 0..N** `NormalizedSession` / `IngestionWarning`.
2. Every `NormalizedSession` in `SessionScanResult.sessions` MUST have `len(events) >= 1`, and for every `event` in `events`: `time_window.start <= event.timestamp <= time_window.end`.
3. Events with missing or unparseable timestamps are never guessed; they emit `MISSING_TIMESTAMP` and are excluded from `events`.
4. `state.json` stores ONLY `{"last_generated_at": "<ISO-8601-UTC>"}` — never standup content or session excerpts. If `state.json` is unreadable or malformed, `load_last_generated_at` returns `(None, IngestionWarning(code=WarningCode.INVALID_STATE_FILE, ...))`.
5. Holiday lookback in `PREVIOUS_WORKING_DAY` mode is capped at `365` days; if exceeded, the window falls back to the previous calendar day (`00:00:00.000000`–`23:59:59.999999`) with `WarningCode.HOLIDAY_LOOKBACK_EXCEEDED`.
