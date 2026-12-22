import shutil
import sqlite3
from pathlib import Path

from standup_ai.ingestion.parsers.base import ParseContext
from standup_ai.ingestion.parsers.copilot_v1 import CopilotCliV1Parser
from standup_ai.models import EventKind, WarningCode
from tests.fixtures.copilot_cli.v1.make_session_store import create_session_store

FIXTURES = Path(__file__).parents[1] / "fixtures" / "copilot_cli"


def test_copilot_v1_reads_events_metadata_plan_and_targets():
    source = FIXTURES / "v1" / "session_basic"
    result = CopilotCliV1Parser().parse(
        source, ParseContext(source / "events.jsonl", source.name)
    )
    assert result.session is not None
    session = result.session
    assert session.workspace_path == r"C:\workspace\copilot demo"
    assert session.plan_items[0].completed
    assert not session.plan_items[1].completed
    assert session.events[1].kind is EventKind.TOOL_CALL
    assert session.events[1].target_paths == ("src/greeting.py",)


def test_copilot_missing_companions_and_unknown_version_warn():
    source = FIXTURES / "v1" / "session_no_companions"
    result = CopilotCliV1Parser().parse(
        source, ParseContext(source / "events.jsonl", source.name)
    )
    assert result.session is not None and len(result.session.events) == 1
    codes = {warning.code for warning in result.warnings}
    assert WarningCode.MISSING_COMPANION_FILE in codes
    assert WarningCode.MISSING_WORKSPACE_PATH in codes
    unknown = FIXTURES / "unknown_version" / "session_v99"
    result = CopilotCliV1Parser().parse(
        unknown, ParseContext(unknown / "events.jsonl", unknown.name)
    )
    assert result.session is None
    assert result.warnings[-1].code is WarningCode.UNKNOWN_FORMAT_VERSION


def test_copilot_uses_read_only_sqlite_fallback_when_events_missing(tmp_path):
    session_dir = tmp_path / "session-state" / "session-basic"
    session_dir.mkdir(parents=True)
    database = tmp_path / "session-store.db"
    create_session_store(database)
    result = CopilotCliV1Parser().parse(
        session_dir, ParseContext(session_dir / "events.jsonl", session_dir.name)
    )
    assert result.session is not None
    assert result.session.events[0].text == "SQLite fallback event"
    assert result.session.workspace_path == r"C:\workspace\sqlite-project"
    assert result.session.branch == "main"
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM turns").fetchone()[0] == 1


def test_copilot_reports_sqlite_read_errors(tmp_path):
    session_dir = tmp_path / "session-state" / "session-no-companions"
    shutil.copytree(FIXTURES / "v1" / "session_no_companions", session_dir)
    (tmp_path / "session-store.db").write_text("not a sqlite database", encoding="utf-8")
    result = CopilotCliV1Parser().parse(
        session_dir, ParseContext(session_dir / "events.jsonl", session_dir.name)
    )
    assert result.session is not None
    assert any(warning.code is WarningCode.SQLITE_READ_ERROR for warning in result.warnings)
    assert any(warning.code is WarningCode.MISSING_TIMESTAMP for warning in result.warnings)
