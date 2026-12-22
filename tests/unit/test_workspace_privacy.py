from pathlib import Path

from standup_ai.config import PrivacySettings
from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.models import AgentType
from standup_ai.privacy.models import OmissionReason, WorkspaceStatus
from standup_ai.privacy.workspace import (
    discover_workspaces,
    evaluate_workspace,
    path_is_within,
)


def test_path_is_within_normalizes_and_respects_segment_boundaries():
    assert path_is_within(r"c:/work/app/./src", r"C:\work\app")
    assert path_is_within(r"C:\work\app\src", r"c:\WORK\APP")
    assert not path_is_within(r"C:\work\app-private", r"C:\work\app")
    assert path_is_within("/work/app/src/../src", "/work/app")
    assert not path_is_within("/work/application", "/work/app")
    assert not path_is_within("/Work/app", "/work")


def test_denylist_precedes_allowlist_and_empty_allowlist_fails_closed():
    settings = PrivacySettings(
        workspace_allowlist=(r"C:\work",),
        workspace_denylist=(r"C:\work\private",),
    )
    assert evaluate_workspace(r"C:\work\private\repo", settings) == (
        False,
        OmissionReason.MATCHED_DENYLIST,
    )
    assert evaluate_workspace(r"C:\work\public", settings) == (True, None)
    assert evaluate_workspace(r"C:\work-private", settings) == (
        False,
        OmissionReason.OUTSIDE_ALLOWLIST,
    )
    assert evaluate_workspace(r"C:\work\public", PrivacySettings()) == (
        False,
        OmissionReason.OUTSIDE_ALLOWLIST,
    )
    assert evaluate_workspace(None, settings) == (False, OmissionReason.MISSING_WORKSPACE_PATH)


def test_discovery_uses_workspace_metadata_without_parsing_transcripts(tmp_path, monkeypatch):
    claude = tmp_path / "claude"
    copilot = tmp_path / "copilot"
    claude.mkdir()
    state = copilot / "session-state" / "copilot-1"
    state.mkdir(parents=True)
    (claude / "one.jsonl").write_text(
        '{"type":"user","cwd":"C:\\\\work\\\\app","timestamp":"2026-12-22T09:00:00Z"}\n',
        encoding="utf-8",
    )
    (state / "workspace.yaml").write_text("cwd: 'C:\\\\work\\\\app'\n", encoding="utf-8")
    (state / "events.jsonl").write_text("not parsed by discovery", encoding="utf-8")

    def fail_if_parsed(*args, **kwargs):
        raise AssertionError("workspace discovery must not parse transcripts")

    monkeypatch.setattr("standup_ai.ingestion.scanner.scan_sessions", fail_if_parsed)
    result = discover_workspaces(
        SessionSourcePaths(claude, copilot),
        PrivacySettings(workspace_allowlist=(r"C:\work",)),
        agents=(AgentType.CLAUDE_CODE, AgentType.COPILOT_CLI),
    )
    assert len(result.workspaces) == 1
    assert result.workspaces[0].session_count == 2
    assert result.workspaces[0].status is WorkspaceStatus.ALLOWED
    assert result.workspaces[0].agents == (AgentType.CLAUDE_CODE, AgentType.COPILOT_CLI)
    assert not result.missing_workspace_sessions
