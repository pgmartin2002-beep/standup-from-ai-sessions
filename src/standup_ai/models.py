"""Immutable domain entities shared by ingestion and time-window code."""

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import Enum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tzlocal import get_localzone_name


class AgentType(str, Enum):
    CLAUDE_CODE = "claude_code"
    COPILOT_CLI = "copilot_cli"


class TimeWindowMode(str, Enum):
    PREVIOUS_WORKING_DAY = "previous_working_day"
    LAST_24H = "last_24h"
    LAST_48H = "last_48h"
    LAST_72H = "last_72h"
    SINCE_LAST_GENERATED = "since_last_generated"


class EventKind(str, Enum):
    USER_MESSAGE = "user_message"
    ASSISTANT_MESSAGE = "assistant_message"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    OTHER = "other"


class WarningCode(str, Enum):
    LOCAL_GIT_WARNING = "local_git_warning"
    UNKNOWN_FORMAT_VERSION = "unknown_format_version"
    MALFORMED_LINE = "malformed_line"
    MISSING_TIMESTAMP = "missing_timestamp"
    MISSING_COMPANION_FILE = "missing_companion_file"
    MISSING_WORKSPACE_PATH = "missing_workspace_path"
    SQLITE_READ_ERROR = "sqlite_read_error"
    FALLBACK_WINDOW_USED = "fallback_window_used"
    HOLIDAY_LOOKBACK_EXCEEDED = "holiday_lookback_exceeded"
    INVALID_STATE_FILE = "invalid_state_file"
    INVALID_CONFIG_FILE = "invalid_config_file"
    SECRET_REJECTED_IN_CONFIG = "secret_rejected_in_config"


def _default_timezone() -> str:
    # datetime only exposes a fixed offset, so ask the OS for the IANA name (needed for DST).
    try:
        return get_localzone_name() or "UTC"
    except (LookupError, ValueError):
        return "UTC"


@dataclass(frozen=True)
class WorkingSchedule:
    working_days: frozenset[int] = frozenset({0, 1, 2, 3, 4})
    timezone: str = field(default_factory=_default_timezone)
    holidays: frozenset[date] = frozenset()

    def __post_init__(self) -> None:
        if not self.working_days:
            raise ValueError("working_days must contain at least one weekday")
        if any(type(day) is not int or day < 0 or day > 6 for day in self.working_days):
            raise ValueError("working_days values must be integers from 0 through 6")
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Invalid IANA timezone: {self.timezone}") from exc


@dataclass(frozen=True)
class TimeWindow:
    start: datetime
    end: datetime
    mode: TimeWindowMode
    timezone: str
    fallback_used: bool = False

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.start.utcoffset() is None:
            raise ValueError("start must be timezone-aware")
        if self.end.tzinfo is None or self.end.utcoffset() is None:
            raise ValueError("end must be timezone-aware")
        if self.start > self.end:
            raise ValueError("start must be less than or equal to end")


@dataclass(frozen=True)
class PlanItem:
    text: str
    completed: bool


@dataclass(frozen=True)
class SessionEvent:
    event_id: str
    timestamp: datetime
    kind: EventKind
    text: str = ""
    tool_name: str | None = None
    target_paths: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        object.__setattr__(self, "timestamp", self.timestamp.astimezone(timezone.utc))


@dataclass(frozen=True)
class NormalizedSession:
    agent: AgentType
    format_version: str
    session_id: str
    workspace_path: str | None = None
    repository: str | None = None
    branch: str | None = None
    summary: str | None = None
    plan_items: tuple[PlanItem, ...] = ()
    source_path: str = ""
    events: tuple[SessionEvent, ...] = ()


@dataclass(frozen=True)
class IngestionWarning:
    code: WarningCode
    message: str
    agent: AgentType | None = None
    source_path: str | None = None
    line_number: int | None = None


@dataclass(frozen=True)
class SessionScanResult:
    time_window: TimeWindow
    searched_paths: tuple[str, ...]
    sessions: tuple[NormalizedSession, ...]
    warnings: tuple[IngestionWarning, ...]

    def __post_init__(self) -> None:
        for session in self.sessions:
            if not session.events:
                raise ValueError("scanned sessions must contain at least one in-window event")
            if any(
                not self.time_window.start <= event.timestamp <= self.time_window.end
                for event in session.events
            ):
                raise ValueError("session events must fall within the scan time window")
