"""Core models and utilities for local AI session standup generation."""

from standup_ai.models import (
    AgentType,
    EventKind,
    IngestionWarning,
    NormalizedSession,
    PlanItem,
    SessionEvent,
    SessionScanResult,
    TimeWindow,
    TimeWindowMode,
    WarningCode,
    WorkingSchedule,
)
from standup_ai.state import load_last_generated_at, save_last_generated_at
from standup_ai.time_window import compute_time_window
from standup_ai.ingestion import SessionSourcePaths, resolve_default_paths, scan_sessions

__all__ = [
    "AgentType",
    "EventKind",
    "IngestionWarning",
    "NormalizedSession",
    "PlanItem",
    "SessionEvent",
    "SessionScanResult",
    "SessionSourcePaths",
    "TimeWindow",
    "TimeWindowMode",
    "WarningCode",
    "WorkingSchedule",
    "compute_time_window",
    "load_last_generated_at",
    "resolve_default_paths",
    "scan_sessions",
    "save_last_generated_at",
]
