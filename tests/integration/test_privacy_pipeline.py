import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from standup_ai.config import PrivacySettings
from standup_ai.ingestion.parsers.claude_v1 import ClaudeCodeV1Parser
from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.models import AgentType, TimeWindow, TimeWindowMode, WarningCode
from standup_ai.privacy.models import OmissionReason, SecretCategory
from standup_ai.privacy.pipeline import run_privacy_pipeline


def _window():
    return TimeWindow(
        datetime(2026, 12, 18, 0, tzinfo=timezone.utc),
        datetime(2026, 12, 23, 0, tzinfo=timezone.utc),
        TimeWindowMode.PREVIOUS_WORKING_DAY,
        "UTC",
    )


def _claude_event(cwd, content):
    event = {
        "type": "user",
        "uuid": "synthetic-event",
        "timestamp": "2026-12-22T09:00:00Z",
        "message": {"content": content},
    }
    if cwd is not None:
        event["cwd"] = cwd
    return json.dumps(event) + "\n"


def test_pipeline_filters_before_parse_and_reports_omissions(tmp_path, monkeypatch):
    claude = tmp_path / "claude"
    copilot = tmp_path / "copilot"
    claude.mkdir()
    copilot_fixture = (
        Path(__file__).parents[1]
        / "fixtures"
        / "copilot_cli"
        / "v1"
        / "session_multiday"
    )
    shutil.copytree(copilot_fixture, copilot / "session-state" / "copilot-allowed")

    fixture = Path(__file__).parents[1] / "fixtures" / "privacy" / "secret_leaks_claude.jsonl"
    (claude / "allowed.jsonl").write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")
    (claude / "denied.jsonl").write_text(
        _claude_event(r"C:\work\private", "must never be parsed"),
        encoding="utf-8",
    )
    (claude / "unapproved.jsonl").write_text(
        _claude_event(r"C:\personal", "must never be parsed"),
        encoding="utf-8",
    )
    (claude / "missing.jsonl").write_text(
        _claude_event(None, "must never be parsed"),
        encoding="utf-8",
    )
    parsed_sources = []
    original_parse = ClaudeCodeV1Parser.parse

    def track_parse(self, source, context):
        parsed_sources.append(Path(source).name)
        return original_parse(self, source, context)

    monkeypatch.setattr(ClaudeCodeV1Parser, "parse", track_parse)
    result = run_privacy_pipeline(
        _window(),
        PrivacySettings(
            workspace_allowlist=(r"C:\work", r"C:\workspace"),
            workspace_denylist=(r"C:\work\private",),
        ),
        SessionSourcePaths(claude, copilot),
    )

    assert {session.agent for session in result.sessions} == {
        AgentType.CLAUDE_CODE,
        AgentType.COPILOT_CLI,
    }
    assert parsed_sources == ["allowed.jsonl"]
    assert result.omissions.total_omitted == 3
    assert result.omissions.counts_by_reason == {
        OmissionReason.OUTSIDE_ALLOWLIST: 1,
        OmissionReason.MATCHED_DENYLIST: 1,
        OmissionReason.MISSING_WORKSPACE_PATH: 1,
    }
    assert WarningCode.MISSING_WORKSPACE_PATH in {warning.code for warning in result.warnings}
    assert all(result.redactions.counts_by_category[category] >= 1 for category in SecretCategory)
    rendered = repr(result)
    for raw in (
        "synthetic-private-material",
        "synthetic-password",
        "synthetic-bearer-token",
        "synthetic-signature",
        "synthetic-api-key",
        "synthetic-access-token",
        "ghp_",
        "github_pat_",
        "sk-ant-",
        "sk-proj-",
        "AKIA",
        "xoxb-",
        "AIza",
    ):
        assert raw not in rendered
    assert len(result.sessions) == 2


def test_empty_allowlist_and_empty_scan_are_fail_closed(tmp_path):
    claude = tmp_path / "claude"
    claude.mkdir()
    (claude / "session.jsonl").write_text(
        _claude_event(r"C:\work\repo", "private prompt"), encoding="utf-8"
    )
    result = run_privacy_pipeline(
        _window(),
        PrivacySettings(),
        SessionSourcePaths(claude, tmp_path / "copilot"),
        agents=(AgentType.CLAUDE_CODE,),
    )
    assert result.sessions == ()
    assert result.omissions.total_omitted == 1


def test_pipeline_processes_100_synthetic_sessions_under_two_seconds(tmp_path):
    claude = tmp_path / "claude"
    claude.mkdir()
    for index in range(100):
        record = {
            "type": "user",
            "uuid": f"event-{index}",
            "timestamp": "2026-12-22T09:00:00Z",
            "cwd": r"C:\work\synthetic",
            "message": {"content": "synthetic user request"},
        }
        (claude / f"session-{index}.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    started = time.perf_counter()
    result = run_privacy_pipeline(
        _window(),
        PrivacySettings(workspace_allowlist=(r"C:\work",)),
        SessionSourcePaths(claude, tmp_path / "copilot"),
        agents=(AgentType.CLAUDE_CODE,),
    )
    assert len(result.sessions) == 100
    assert time.perf_counter() - started < 2.0
