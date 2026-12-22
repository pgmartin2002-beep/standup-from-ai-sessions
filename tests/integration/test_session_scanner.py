import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.ingestion.scanner import scan_sessions
from standup_ai.models import AgentType, TimeWindow, TimeWindowMode, WarningCode

FIXTURES = Path(__file__).parents[1] / "fixtures"


def _window():
    return TimeWindow(
        datetime(2026, 12, 19, 0, tzinfo=timezone.utc),
        datetime(2026, 12, 19, 23, 59, 59, 999999, tzinfo=timezone.utc),
        TimeWindowMode.PREVIOUS_WORKING_DAY,
        "UTC",
    )


def test_scanner_filters_each_event_across_agents_and_reports_paths(tmp_path):
    claude_root = tmp_path / "claude"
    copilot_home = tmp_path / "copilot"
    claude_root.mkdir()
    (copilot_home / "session-state").mkdir(parents=True)
    shutil.copy(
        FIXTURES / "claude_code" / "v1" / "session_multiday_midnight.jsonl",
        claude_root / "session.jsonl",
    )
    shutil.copytree(
        FIXTURES / "copilot_cli" / "v1" / "session_multiday",
        copilot_home / "session-state" / "copilot-multiday",
    )
    result = scan_sessions(_window(), SessionSourcePaths(claude_root, copilot_home))
    assert len(result.sessions) == 2
    assert all(len(session.events) == 1 for session in result.sessions)
    assert {
        session.events[0].event_id for session in result.sessions
    } == {"inside-window", "copilot-inside"}
    assert result.searched_paths == (
        str(claude_root),
        str(copilot_home / "session-state"),
    )


def test_scanner_excludes_zero_match_and_applies_workspace_filter(tmp_path):
    claude_root = tmp_path / "claude"
    copilot_home = tmp_path / "copilot"
    claude_root.mkdir()
    (copilot_home / "session-state").mkdir(parents=True)
    source = claude_root / "session.jsonl"
    source.write_text(
        json.dumps(
            {
                "type": "user",
                "timestamp": "2026-12-22T09:00:00Z",
                "cwd": "C:\\private",
                "message": {"content": "outside time"},
            }
        ),
        encoding="utf-8",
    )
    result = scan_sessions(
        _window(),
        SessionSourcePaths(claude_root, copilot_home),
        agents=[AgentType.CLAUDE_CODE],
    )
    assert not result.sessions
    denied = scan_sessions(
        TimeWindow(
            datetime(2026, 12, 22, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 22, 23, 59, 59, tzinfo=timezone.utc),
            TimeWindowMode.PREVIOUS_WORKING_DAY,
            "UTC",
        ),
        SessionSourcePaths(claude_root, copilot_home),
        agents=[AgentType.CLAUDE_CODE],
        workspace_filter=lambda workspace: workspace != r"C:\private",
    )
    assert not denied.sessions


def test_copilot_workspace_filter_uses_yaml_before_transcript(tmp_path):
    claude_root = tmp_path / "claude"
    copilot_home = tmp_path / "copilot"
    session_dir = copilot_home / "session-state" / "copilot-private"
    session_dir.mkdir(parents=True)
    (session_dir / "workspace.yaml").write_text(
        r"cwd: 'C:\private-project'" + "\n", encoding="utf-8"
    )
    (session_dir / "events.jsonl").write_text(
        '{"id":"private","type":"user.message","timestamp":"2026-12-22T09:00:00Z","data":{"content":"private"}}',
        encoding="utf-8",
    )
    result = scan_sessions(
        TimeWindow(
            datetime(2026, 12, 22, tzinfo=timezone.utc),
            datetime(2026, 12, 23, tzinfo=timezone.utc),
            TimeWindowMode.PREVIOUS_WORKING_DAY,
            "UTC",
        ),
        SessionSourcePaths(claude_root, copilot_home),
        agents=[AgentType.COPILOT_CLI],
        workspace_filter=lambda workspace: workspace != r"C:\private-project",
    )
    assert not result.sessions
    assert result.warnings == ()


def test_empty_scan_reports_searched_paths(tmp_path):
    claude = tmp_path / "missing-claude"
    copilot = tmp_path / "missing-copilot"
    result = scan_sessions(_window(), SessionSourcePaths(claude, copilot))
    assert not result.sessions and not result.warnings
    assert result.searched_paths == (str(claude), str(copilot / "session-state"))


def test_mixed_directory_degrades_gracefully_with_structured_warnings(tmp_path):
    claude_root = tmp_path / "claude"
    copilot_home = tmp_path / "copilot"
    claude_root.mkdir()
    copilot_state = copilot_home / "session-state"
    copilot_state.mkdir(parents=True)
    shutil.copy(
        FIXTURES / "claude_code" / "v1" / "session_basic.jsonl",
        claude_root / "valid.jsonl",
    )
    shutil.copy(
        FIXTURES / "claude_code" / "v1" / "session_malformed_and_no_cwd.jsonl",
        claude_root / "partially-malformed.jsonl",
    )
    shutil.copy(
        FIXTURES / "claude_code" / "unknown_version" / "session_v99.jsonl",
        claude_root / "unknown.jsonl",
    )
    shutil.copytree(
        FIXTURES / "copilot_cli" / "v1" / "session_no_companions",
        copilot_state / "copilot-valid",
    )
    shutil.copytree(
        FIXTURES / "copilot_cli" / "unknown_version" / "session_v99",
        copilot_state / "copilot-unknown",
    )
    wide_window = TimeWindow(
        datetime(2026, 12, 18, tzinfo=timezone.utc),
        datetime(2026, 12, 23, tzinfo=timezone.utc),
        TimeWindowMode.PREVIOUS_WORKING_DAY,
        "UTC",
    )
    result = scan_sessions(wide_window, SessionSourcePaths(claude_root, copilot_home))
    assert len(result.sessions) == 3
    codes = {warning.code for warning in result.warnings}
    assert {
        WarningCode.UNKNOWN_FORMAT_VERSION,
        WarningCode.MALFORMED_LINE,
        WarningCode.MISSING_TIMESTAMP,
        WarningCode.MISSING_COMPANION_FILE,
    } <= codes


def test_scan_100_synthetic_sessions_under_three_seconds(tmp_path):
    claude_root = tmp_path / "claude"
    claude_root.mkdir()
    for index in range(100):
        source = claude_root / f"session-{index}.jsonl"
        source.write_text(
            json.dumps(
                {
                    "type": "user",
                    "uuid": f"event-{index}",
                    "timestamp": "2026-12-19T12:00:00Z",
                    "cwd": r"C:\workspace\synthetic",
                    "message": {"content": "synthetic event"},
                }
            ),
            encoding="utf-8",
        )
    import time

    started = time.perf_counter()
    result = scan_sessions(_window(), SessionSourcePaths(claude_root, tmp_path / "copilot"))
    elapsed = time.perf_counter() - started
    assert len(result.sessions) == 100
    assert elapsed < 3


def test_scanner_survives_invalid_utf8_in_one_session(tmp_path):
    claude_root = tmp_path / "claude"
    claude_root.mkdir()
    record = json.dumps(
        {
            "type": "user",
            "timestamp": "2026-12-19T09:00:00Z",
            "cwd": "C:\\workspace\\demo",
            "message": {"content": "Valid work"},
        }
    ).encode("utf-8")
    (claude_root / "a_damaged.jsonl").write_bytes(b"\xff\xfe\n" + record + b"\n")
    (claude_root / "b_valid.jsonl").write_bytes(record + b"\n")
    paths = SessionSourcePaths(claude_root, tmp_path / "missing")
    for workspace_filter in (None, lambda workspace: workspace == "C:\\workspace\\demo"):
        result = scan_sessions(_window(), paths, workspace_filter=workspace_filter)
        assert len(result.sessions) == 2
        assert [(w.code, w.line_number) for w in result.warnings] == [
            (WarningCode.MALFORMED_LINE, 1)
        ]
