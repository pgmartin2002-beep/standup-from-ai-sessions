from datetime import datetime, timezone
import json
from pathlib import Path

from standup_ai.config import PrivacySettings
from standup_ai.models import AgentType, EventKind, NormalizedSession, PlanItem, SessionEvent
from standup_ai.privacy.compactor import compact_session
from standup_ai.privacy.models import SecretCategory


def _session(events, **kwargs):
    return NormalizedSession(
        agent=AgentType.CLAUDE_CODE,
        format_version="v1",
        session_id="synthetic",
        workspace_path=r"C:\work\app",
        source_path="synthetic.jsonl",
        events=tuple(events),
        **kwargs,
    )


def test_compaction_drops_noise_bounds_output_and_redacts_all_fields():
    timestamp = datetime(2026, 12, 22, 10, tzinfo=timezone.utc)
    fixture = Path(__file__).parents[1] / "fixtures" / "privacy" / "bulky_tool_output_claude.jsonl"
    records = [json.loads(line) for line in fixture.read_text(encoding="utf-8").splitlines()]
    tool_record = next(
        record
        for record in records
        if isinstance(record.get("message", {}).get("content"), list)
        and record["message"]["content"][0].get("type") == "tool_result"
    )
    bulky_output = tool_record["message"]["content"][0]["content"]
    assert len(bulky_output) >= 50_000
    session = _session(
        [
            SessionEvent("noise", timestamp, EventKind.OTHER, "discard"),
            SessionEvent("prompt", timestamp, EventKind.USER_MESSAGE, "Fix password=synthetic-secret"),
            SessionEvent("tool", timestamp, EventKind.TOOL_CALL, "edit", "write_file", ("C:\\work\\app\\file.py",)),
            SessionEvent("result", timestamp, EventKind.TOOL_RESULT, bulky_output),
        ],
        summary="Token ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        plan_items=(PlanItem("secret=synthetic-plan-secret", False),),
    )
    compacted = compact_session(
        session,
        PrivacySettings(max_tool_output_chars=50, max_message_chars=100, max_session_chars=500),
    )
    assert [event.event_id for event in compacted.events] == ["prompt", "tool", "result"]
    assert compacted.events[0].text == "Fix password=[REDACTED:PASSWORD]"
    assert compacted.events[-1].was_truncated
    assert compacted.events[0].timestamp == timestamp
    assert compacted.edited_files == (r"C:\work\app\file.py",)
    assert compacted.summary == "Token [REDACTED:API_KEY]"
    assert "[REDACTED:PASSWORD]" in compacted.plan_items[0].text
    assert compacted.redaction_counts_by_category[SecretCategory.PASSWORD] == 2
    assert compacted.compaction.dropped_events == 1
    assert compacted.compaction.compacted_chars < compacted.compaction.original_chars * 0.3


def test_session_budget_retains_user_prompts_and_edited_paths():
    timestamp = datetime(2026, 12, 22, 10, tzinfo=timezone.utc)
    session = _session(
        [
            SessionEvent("prompt", timestamp, EventKind.USER_MESSAGE, "important prompt " * 20),
            SessionEvent("edit", timestamp, EventKind.TOOL_CALL, "edit", "write_file", ("C:\\work\\app\\x.py",)),
            SessionEvent("answer", timestamp, EventKind.ASSISTANT_MESSAGE, "old response " * 20),
            SessionEvent("answer2", timestamp, EventKind.ASSISTANT_MESSAGE, "recent response " * 20),
        ]
    )
    result = compact_session(
        session,
        PrivacySettings(max_message_chars=200, max_session_chars=500, max_tool_output_chars=50),
    )
    assert any(event.event_id == "prompt" for event in result.events)
    assert result.edited_files == (r"C:\work\app\x.py",)
    assert all(event.timestamp.tzinfo is not None for event in result.events)
    assert result.compaction.truncated
