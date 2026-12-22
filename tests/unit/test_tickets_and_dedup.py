from datetime import datetime, timezone

from standup_ai.models import AgentType
from standup_ai.signals.models import EvidenceCategory, EvidenceItem, GitCommitInfo
from standup_ai.signals.tickets import extract_ticket_keys, match_session_ticket


def test_ticket_extraction_excludes_common_technical_tokens_and_supports_custom_pattern():
    assert extract_ticket_keys("UTF-8 SHA-256 ISO-8601 PROJ-123") == ("PROJ-123",)
    assert extract_ticket_keys("BUG-8", pattern=r"\b(BUG-\d+)\b") == ("BUG-8",)


def test_ticket_precedence_branch_then_prompt_then_commit():
    commit = GitCommitInfo(
        sha="abc", short_sha="abc", timestamp=datetime.now(timezone.utc),
        author_email="dev@example.test", author_name="Developer",
        subject="COM-2 update",
    )

    assert match_session_ticket("feature/BR-1", "APP-3", (commit,))[0] == "BR-1"
    assert match_session_ticket("feature/no-ticket", "APP-3", (commit,))[0] == "APP-3"
    assert match_session_ticket("feature/no-ticket", "none", (commit,))[0] == "COM-2"


def test_deduplicator_merges_same_ticket_and_retains_ticketless_work():
    from standup_ai.signals.deduplicator import deduplicate_work_items
    from standup_ai.signals.models import WorkItem

    # The deduplicator accepts pre-matched evidence records to keep ticket selection
    # independent from aggregation.
    first = WorkItem(
        work_item_id="ticket:PROJ-123", ticket_key="PROJ-123",
        primary_category=EvidenceCategory.APPLIED_PENDING_REVIEW,
        agents=(AgentType.CLAUDE_CODE,), session_ids=("s1",),
        first_activity_at=datetime(2026, 12, 22, 10, tzinfo=timezone.utc),
        last_activity_at=datetime(2026, 12, 22, 10, tzinfo=timezone.utc),
    )
    second = WorkItem(
        work_item_id="ticket:PROJ-123", ticket_key="PROJ-123",
        primary_category=EvidenceCategory.PROPOSED_RESEARCH,
        agents=(AgentType.COPILOT_CLI,), session_ids=("s2",),
        first_activity_at=datetime(2026, 12, 22, 11, tzinfo=timezone.utc),
        last_activity_at=datetime(2026, 12, 22, 11, tzinfo=timezone.utc),
    )
    ticketless_first = WorkItem(
        work_item_id="first",
        ticket_key=None,
        workspace_paths=("C:\\work\\repo",),
        branch_names=("feature/no-ticket",),
        agents=(AgentType.CLAUDE_CODE,),
        session_ids=("s3",),
        primary_category=EvidenceCategory.PROPOSED_RESEARCH,
    )
    ticketless_second = WorkItem(
        work_item_id="second",
        ticket_key=None,
        workspace_paths=("c:/work/repo",),
        branch_names=("feature/no-ticket",),
        agents=(AgentType.COPILOT_CLI,),
        session_ids=("s4",),
        primary_category=EvidenceCategory.PROSE_INFERRED,
    )

    result = deduplicate_work_items(
        (first, second, ticketless_first, ticketless_second)
    )

    ticket = next(item for item in result if item.ticket_key == "PROJ-123")
    ticketless = next(item for item in result if item.ticket_key is None)
    assert len(result) == 2
    assert set(ticket.agents) == {AgentType.CLAUDE_CODE, AgentType.COPILOT_CLI}
    assert ticket.session_ids == ("s1", "s2")
    assert ticket.primary_category == EvidenceCategory.APPLIED_PENDING_REVIEW
    assert set(ticketless.session_ids) == {"s3", "s4"}

