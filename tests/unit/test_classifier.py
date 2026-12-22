from datetime import datetime, timedelta, timezone

from standup_ai.models import (
    AgentType,
    EventKind,
    PlanItem,
    TimeWindow,
    TimeWindowMode,
)
from standup_ai.privacy.models import (
    CompactedEvent,
    CompactedSession,
    CompactionStats,
    OmissionSummary,
    PrivacyPipelineResult,
    RedactionSummary,
)
from standup_ai.signals.classifier import classify_session_evidence
from standup_ai.signals.models import (
    EvidenceCategory,
    ExternalMergeSignal,
    GitCommitInfo,
    LocalGitWorkspaceSnapshot,
)


def _session(*, events=(), edited_files=(), plan_items=(), workspace="C:\\work\\repo"):
    if edited_files:
        events = (
            *events,
            _event(EventKind.TOOL_CALL, "edit"),
        )
    return CompactedSession(
        session_id="session-1",
        agent=AgentType.COPILOT_CLI,
        workspace_path=workspace,
        source_path="synthetic.jsonl",
        summary="Synthetic work",
        plan_items=tuple(plan_items),
        events=tuple(events),
        edited_files=tuple(edited_files),
        compaction=CompactionStats(),
        redaction_count=0,
        redaction_counts_by_category={},
    )


def _result(session):
    now = datetime.now(timezone.utc)
    window = TimeWindow(
        now - timedelta(days=1), now + timedelta(seconds=1),
        TimeWindowMode.LAST_24H, "UTC"
    )
    return PrivacyPipelineResult(
        time_window=window,
        searched_paths=(),
        sessions=(session,),
        omissions=OmissionSummary(),
        redactions=RedactionSummary(),
        compaction=CompactionStats(),
    )


def _event(kind, tool=None, timestamp=None):
    return CompactedEvent(
        event_id="e1",
        timestamp=timestamp or datetime.now(timezone.utc),
        kind=kind,
        text="synthetic",
        tool_name=tool,
        target_paths=("src/app.py",) if tool in {"edit", "write_file", "apply_patch"} else (),
    )


def test_classifies_edit_with_verified_merged_commit_as_validated():
    session = _session(edited_files=("src/app.py",))
    snapshot = LocalGitWorkspaceSnapshot(
        workspace_path=session.workspace_path,
        repo_root=session.workspace_path,
        is_git_repo=True,
        active_branch="main",
        remote_default_branch="origin/main",
        commits=(
            GitCommitInfo(
                sha="abc123", short_sha="abc123", timestamp=datetime.now(timezone.utc),
                author_email="dev@example.test", author_name="Synthetic Developer",
                subject="implement", changed_files=("src/app.py",),
                is_merged_to_default=True,
            ),
        ),
    )

    evidence = classify_session_evidence(_result(session), (snapshot,))

    assert evidence[0].category == EvidenceCategory.APPLIED_VALIDATED
    assert evidence[0].inferred is False


def test_classifies_read_only_and_prose_sessions_deterministically():
    research = _session(events=(_event(EventKind.TOOL_CALL, "read_file"),))
    prose = _session()

    research_evidence = classify_session_evidence(_result(research))
    prose_evidence = classify_session_evidence(_result(prose))

    assert research_evidence[0].category == EvidenceCategory.PROPOSED_RESEARCH
    assert prose_evidence[0].category == EvidenceCategory.PROSE_INFERRED
    assert prose_evidence[0].inferred is True


def test_mixed_edits_and_unchecked_plan_keep_both_evidence_items():
    session = _session(
        edited_files=("src/app.py",),
        plan_items=(PlanItem("Review edge cases", completed=False),),
    )

    evidence = classify_session_evidence(_result(session))

    assert [item.category for item in evidence] == [
        EvidenceCategory.APPLIED_PENDING_REVIEW,
        EvidenceCategory.PROPOSED_RESEARCH,
    ]


def test_external_merge_signal_can_validate_matching_branch():
    session = _session(edited_files=("src/app.py",))
    snapshot = LocalGitWorkspaceSnapshot(
        workspace_path=session.workspace_path,
        repo_root=session.workspace_path,
        is_git_repo=True,
        active_branch="feature/PROJ-123",
    )
    signal = ExternalMergeSignal(source_id="github", branch_name="feature/PROJ-123", merged=True)

    evidence = classify_session_evidence(
        _result(session), (snapshot,), external_merge_signals=(signal,)
    )

    assert evidence[0].category == EvidenceCategory.APPLIED_VALIDATED


def test_events_outside_time_window_do_not_supply_tool_evidence():
    old = datetime.now(timezone.utc) - timedelta(days=3)
    session = _session(events=(_event(EventKind.TOOL_CALL, "read_file", old),))

    evidence = classify_session_evidence(_result(session))

    assert evidence[0].category == EvidenceCategory.PROSE_INFERRED
    assert evidence[0].inferred


def test_clean_repo_with_unmatched_edit_notes_missing_git_changes():
    session = _session(edited_files=("src/removed.py",))
    snapshot = LocalGitWorkspaceSnapshot(
        workspace_path=session.workspace_path,
        repo_root=session.workspace_path,
        is_git_repo=True,
        active_branch="main",
        remote_default_branch="origin/main",
    )

    evidence = classify_session_evidence(_result(session), (snapshot,))

    assert evidence[0].category == EvidenceCategory.APPLIED_PENDING_REVIEW
    assert "no matching Git changes found" in evidence[0].summary
    assert "reverted or discarded" in evidence[0].summary


def test_unrelated_ticket_commit_does_not_validate_session_edits():
    session = _session(
        edited_files=("src/other.py",),
        workspace="C:\\work\\repo",
    )
    merged_commit = GitCommitInfo(
        sha="unrelated",
        short_sha="unrelated",
        timestamp=datetime.now(timezone.utc),
        author_email="dev@example.test",
        author_name="Synthetic Developer",
        subject="PROJ-456 unrelated merged work",
        branch_refs=("feature/PROJ-456",),
        changed_files=("src/different.py",),
        is_merged_to_default=True,
        ticket_keys=("PROJ-456",),
    )
    snapshot = LocalGitWorkspaceSnapshot(
        workspace_path=session.workspace_path,
        repo_root=session.workspace_path,
        is_git_repo=True,
        active_branch="main",
        remote_default_branch="origin/main",
        commits=(merged_commit,),
    )

    evidence = classify_session_evidence(_result(session), (snapshot,))

    assert evidence[0].category == EvidenceCategory.APPLIED_PENDING_REVIEW


def test_external_merge_signal_requires_correlation_and_treats_workspace_path_as_scope():
    session = _session(edited_files=("src/app.py",), workspace="C:\\work\\repo")
    session_commit = GitCommitInfo(
        sha="1111111111111111",
        short_sha="1111111",
        timestamp=datetime.now(timezone.utc),
        author_email="dev@example.test",
        author_name="Synthetic Developer",
        subject="PROJ-123 work",
        branch_refs=("feature/PROJ-123",),
        changed_files=("src/app.py",),
        ticket_keys=("PROJ-123",),
    )
    unrelated_commit = GitCommitInfo(
        sha="2222222222222222",
        short_sha="2222222",
        timestamp=datetime.now(timezone.utc),
        author_email="dev@example.test",
        author_name="Synthetic Developer",
        subject="OTHER-999 unrelated",
        branch_refs=("feature/OTHER-999",),
        changed_files=("src/other.py",),
        ticket_keys=("OTHER-999",),
    )
    snapshot = LocalGitWorkspaceSnapshot(
        workspace_path=session.workspace_path,
        repo_root=session.workspace_path,
        is_git_repo=True,
        active_branch="feature/PROJ-123",
        remote_default_branch="origin/main",
        commits=(session_commit, unrelated_commit),
    )

    workspace_only = ExternalMergeSignal(
        source_id="github",
        workspace_path=session.workspace_path,
        merged=True,
    )
    unrelated_in_same_workspace = ExternalMergeSignal(
        source_id="github",
        workspace_path=session.workspace_path,
        branch_name="feature/OTHER-999",
        ticket_key="OTHER-999",
        commit_shas=("2222222222222222",),
        merged=True,
    )
    different_workspace_same_branch = ExternalMergeSignal(
        source_id="github",
        workspace_path="C:\\work\\other-repo",
        branch_name="feature/PROJ-123",
        ticket_key="PROJ-123",
        merged=True,
    )
    scoped_branch_match = ExternalMergeSignal(
        source_id="github",
        workspace_path=session.workspace_path,
        branch_name="feature/PROJ-123",
        pr_reference="PR #42",
        merged=True,
    )
    scoped_sha_match = ExternalMergeSignal(
        source_id="github",
        workspace_path=session.workspace_path,
        commit_shas=("1111111111111111",),
        pr_reference="PR #43",
        merged=True,
    )

    for non_matching in (
        workspace_only,
        unrelated_in_same_workspace,
        different_workspace_same_branch,
    ):
        evidence = classify_session_evidence(
            _result(session), (snapshot,), external_merge_signals=(non_matching,)
        )
        assert evidence[0].category == EvidenceCategory.APPLIED_PENDING_REVIEW

    for matching in (scoped_branch_match, scoped_sha_match):
        evidence = classify_session_evidence(
            _result(session), (snapshot,), external_merge_signals=(matching,)
        )
        assert evidence[0].category == EvidenceCategory.APPLIED_VALIDATED

