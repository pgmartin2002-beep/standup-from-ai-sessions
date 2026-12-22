import subprocess
import time
from datetime import datetime, timedelta, timezone

from standup_ai.models import AgentType, EventKind, TimeWindow, TimeWindowMode
from standup_ai.privacy.models import (
    CompactedEvent,
    CompactedSession,
    CompactionStats,
    OmissionSummary,
    PrivacyPipelineResult,
    RedactionSummary,
)
from standup_ai.signals import EvidenceCategory, enrich_sessions
from standup_ai.sources import SourceStatus


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _session(session_id, workspace, *, summary=None, events=(), edited_files=(), agent=AgentType.COPILOT_CLI):
    return CompactedSession(
        session_id=session_id,
        agent=agent,
        workspace_path=str(workspace),
        source_path=f"{session_id}.jsonl",
        summary=summary,
        plan_items=(),
        events=tuple(events),
        edited_files=tuple(edited_files),
        compaction=CompactionStats(),
        redaction_count=0,
        redaction_counts_by_category={},
    )


def _event(event_id, kind, *, tool=None, path=None, timestamp=None, text="synthetic event"):
    return CompactedEvent(
        event_id=event_id,
        timestamp=timestamp or datetime.now(timezone.utc),
        kind=kind,
        text=text,
        tool_name=tool,
        target_paths=(path,) if path else (),
    )


def _privacy_result(sessions):
    now = datetime.now(timezone.utc)
    window = TimeWindow(
        start=now - timedelta(days=2),
        end=now + timedelta(seconds=2),
        mode=TimeWindowMode.LAST_48H,
        timezone="UTC",
    )
    return PrivacyPipelineResult(
        time_window=window,
        searched_paths=(),
        sessions=tuple(sessions),
        omissions=OmissionSummary(),
        redactions=RedactionSummary(),
        compaction=CompactionStats(),
    )


def _git_repo(tmp_path, *, with_remote=True):
    repo = tmp_path / "allowed"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Synthetic Developer")
    _git(repo, "config", "user.email", "dev@example.test")
    (repo / "done.py").write_text("print('done')\n")
    _git(repo, "add", "done.py")
    _git(repo, "commit", "-m", "merged synthetic work")
    if with_remote:
        remote = tmp_path / "origin.git"
        _git(tmp_path, "init", "--bare", str(remote))
        _git(repo, "remote", "add", "origin", str(remote))
        _git(repo, "push", "-u", "origin", "main")
        _git(repo, "remote", "set-head", "origin", "main")
    return repo


def test_pipeline_classifies_all_categories_and_only_inspects_session_workspaces(tmp_path):
    repo = _git_repo(tmp_path)
    (repo / "pending.py").write_text("print('pending')\n")
    sessions = (
        _session(
            "validated",
            repo,
            events=(_event("edit-done", EventKind.TOOL_CALL, tool="edit", path="done.py"),),
        ),
        _session(
            "pending",
            repo,
            events=(_event("edit-pending", EventKind.TOOL_CALL, tool="edit", path="pending.py"),),
        ),
        _session(
            "research",
            repo,
            events=(_event("read", EventKind.TOOL_CALL, tool="read_file"),),
        ),
        _session("prose", repo),
    )
    excluded = tmp_path / "not-allowed"
    excluded.mkdir()
    result = enrich_sessions(_privacy_result(sessions))

    categories = {
        evidence.session_ids[0]: evidence.category
        for item in result.work_items
        for evidence in item.evidence
    }
    assert categories == {
        "validated": EvidenceCategory.APPLIED_VALIDATED,
        "pending": EvidenceCategory.APPLIED_PENDING_REVIEW,
        "research": EvidenceCategory.PROPOSED_RESEARCH,
        "prose": EvidenceCategory.PROSE_INFERRED,
    }
    assert result.sources[0].status == SourceStatus.OK
    assert {item.workspace_path for item in result.sources[0].items} == {str(repo)}
    assert result.sources[0].items[0].workspace_path != str(excluded)


def test_pipeline_disabled_git_never_claims_local_validation(tmp_path):
    repo = _git_repo(tmp_path)
    session = _session(
        "disabled",
        repo,
        events=(_event("edit", EventKind.TOOL_CALL, tool="edit", path="done.py"),),
    )

    result = enrich_sessions(_privacy_result((session,)), enable_local_git=False)

    assert result.sources[0].status == SourceStatus.SKIPPED
    assert result.sources[0].skip_reason
    assert result.work_items[0].primary_category == EvidenceCategory.APPLIED_PENDING_REVIEW


def test_pipeline_surfaces_warning_for_reverted_or_discarded_edits(tmp_path):
    repo = _git_repo(tmp_path)
    session = _session(
        "discarded",
        repo,
        events=(_event("edit", EventKind.TOOL_CALL, tool="edit", path="discarded.py"),),
    )

    result = enrich_sessions(_privacy_result((session,)))

    assert any("no matching Git changes found" in warning.message for warning in result.warnings)


def test_pipeline_degrades_for_missing_git_non_git_and_remote_less_workspaces(
    tmp_path, monkeypatch
):
    import standup_ai.signals.local_git as local_git

    non_git = tmp_path / "not-a-repository"
    non_git.mkdir()
    non_git_result = enrich_sessions(
        _privacy_result((_session("non-git", non_git),))
    )
    assert non_git_result.sources[0].status == SourceStatus.ERROR
    assert non_git_result.sources[0].skip_reason

    remote_less_parent = tmp_path / "remote-less"
    remote_less_parent.mkdir()
    remote_less = _git_repo(remote_less_parent, with_remote=False)
    edited = _session(
        "remote-less-edit",
        remote_less,
        events=(_event("edit", EventKind.TOOL_CALL, tool="edit", path="done.py"),),
    )
    remote_result = enrich_sessions(_privacy_result((edited,)))
    assert remote_result.sources[0].status == SourceStatus.PARTIAL
    assert remote_result.work_items[0].primary_category == EvidenceCategory.APPLIED_PENDING_REVIEW

    monkeypatch.setattr(local_git.shutil, "which", lambda _: None)
    missing_git = enrich_sessions(_privacy_result((edited,)))
    assert missing_git.sources[0].status == SourceStatus.ERROR
    assert missing_git.work_items[0].primary_category == EvidenceCategory.APPLIED_PENDING_REVIEW


def test_pipeline_deduplicates_same_ticket_across_agents_and_git_commit(tmp_path):
    repo = _git_repo(tmp_path)
    _git(repo, "checkout", "-b", "feature/PROJ-123")
    (repo / "ticket.py").write_text("print('ticket')\n")
    _git(repo, "add", "ticket.py")
    _git(repo, "commit", "-m", "PROJ-123 complete")
    _git(repo, "checkout", "main")
    _git(repo, "merge", "--no-ff", "feature/PROJ-123", "-m", "merge PROJ-123")
    _git(repo, "push")
    first = _session(
        "claude",
        repo,
        summary="PROJ-123",
        events=(_event("edit-1", EventKind.TOOL_CALL, tool="edit", path="ticket.py"),),
        agent=AgentType.CLAUDE_CODE,
    )
    second = _session(
        "copilot",
        repo,
        summary="PROJ-123",
        events=(_event("edit-2", EventKind.TOOL_CALL, tool="edit", path="ticket.py"),),
        agent=AgentType.COPILOT_CLI,
    )

    result = enrich_sessions(_privacy_result((first, second)))

    assert len(result.work_items) == 1
    item = result.work_items[0]
    assert item.ticket_key == "PROJ-123"
    assert set(item.session_ids) == {"claude", "copilot"}
    assert set(item.agents) == {AgentType.CLAUDE_CODE, AgentType.COPILOT_CLI}
    assert any(commit.subject.startswith("PROJ-123") for commit in item.commits)


def test_pipeline_keeps_strict_event_window_and_runs_ten_repositories_quickly(tmp_path):
    repo = _git_repo(tmp_path)
    now = datetime.now(timezone.utc)
    old_event = _event(
        "old-edit",
        EventKind.TOOL_CALL,
        tool="edit",
        path="done.py",
        timestamp=now - timedelta(days=3),
    )
    old_session = _session("old", repo, events=(old_event,))
    result = enrich_sessions(_privacy_result((old_session,)), enable_local_git=False)
    assert result.work_items[0].primary_category == EvidenceCategory.PROSE_INFERRED

    workspaces = []
    for index in range(10):
        workspace = tmp_path / f"workspace-{index}"
        workspace.mkdir()
        _git(workspace, "init", "-b", "main")
        _git(workspace, "config", "user.name", "Synthetic Developer")
        _git(workspace, "config", "user.email", "dev@example.test")
        (workspace / "file.py").write_text("synthetic\n")
        _git(workspace, "add", "file.py")
        _git(workspace, "commit", "-m", f"synthetic {index}")
        workspaces.append(_session(f"session-{index}", workspace))
    started = time.perf_counter()
    report = enrich_sessions(_privacy_result(workspaces))
    elapsed = time.perf_counter() - started

    assert len(report.sources[0].items) == 10
    assert elapsed < 3.0


def test_pipeline_excludes_out_of_window_user_messages_from_ticket_matching(tmp_path):
    repo = _git_repo(tmp_path, with_remote=False)
    now = datetime.now(timezone.utc)
    old = now - timedelta(days=3)
    session = _session(
        "multi-day",
        repo,
        events=(
            _event(
                "old-msg",
                EventKind.USER_MESSAGE,
                timestamp=old,
                text="Started investigating OLD-111 three days ago",
            ),
            _event(
                "new-msg",
                EventKind.USER_MESSAGE,
                timestamp=now,
                text="Now implementing NEW-222 today",
            ),
            _event("edit-new", EventKind.TOOL_CALL, tool="edit", path="done.py", timestamp=now),
        ),
    )

    report = enrich_sessions(_privacy_result((session,)), enable_local_git=False)

    assert len(report.work_items) == 1
    assert report.work_items[0].ticket_key == "NEW-222"
    assert "OLD-111" not in report.work_items[0].related_tickets

