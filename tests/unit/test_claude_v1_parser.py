from pathlib import Path

from standup_ai.ingestion.parsers.base import ParseContext
from standup_ai.ingestion.parsers.claude_v1 import ClaudeCodeV1Parser
from standup_ai.models import EventKind, WarningCode

FIXTURES = Path(__file__).parents[1] / "fixtures" / "claude_code"


def test_claude_v1_normalizes_messages_tool_paths_and_windows_cwd():
    source = FIXTURES / "v1" / "session_basic.jsonl"
    result = ClaudeCodeV1Parser().parse(source, ParseContext(source, "fallback-id"))
    assert result.session is not None
    session = result.session
    assert session.session_id == "claude-basic"
    assert session.workspace_path == r"C:\workspace\demo app"
    assert [event.kind for event in session.events] == [
        EventKind.USER_MESSAGE,
        EventKind.TOOL_CALL,
        EventKind.TOOL_RESULT,
        EventKind.ASSISTANT_MESSAGE,
    ]
    assert session.events[1].target_paths == (r"src\greeting.py",)


def test_claude_malformed_lines_missing_timestamps_and_unknown_version_warn():
    parser = ClaudeCodeV1Parser()
    source = FIXTURES / "v1" / "session_malformed_and_no_cwd.jsonl"
    result = parser.parse(source, ParseContext(source, "malformed"))
    assert result.session is not None and len(result.session.events) == 1
    codes = [warning.code for warning in result.warnings]
    assert WarningCode.MALFORMED_LINE in codes
    assert WarningCode.MISSING_TIMESTAMP in codes
    assert WarningCode.MISSING_WORKSPACE_PATH in codes
    unknown = FIXTURES / "unknown_version" / "session_v99.jsonl"
    result = parser.parse(unknown, ParseContext(unknown, "unknown"))
    assert result.session is None
    assert result.warnings[-1].code is WarningCode.UNKNOWN_FORMAT_VERSION


def test_claude_real_record_fields_keep_session_branch_and_command():
    source = FIXTURES / "v1" / "session_real_fields.jsonl"
    result = ClaudeCodeV1Parser().parse(source, ParseContext(source, "real-fields"))
    assert not result.warnings
    session = result.session
    assert session is not None
    assert session.format_version == "v1"
    assert session.branch == "feature/DEMO-1-greeting"
    tool_call = next(event for event in session.events if event.kind is EventKind.TOOL_CALL)
    assert tool_call.tool_name == "Bash"
    assert "git push origin feature/DEMO-1-greeting" in tool_call.text
