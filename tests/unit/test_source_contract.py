import pytest

from standup_ai.sources.contract import OptionalSourceResult, SourceStatus
from standup_ai.signals.models import (
    EvidenceCategory,
    EvidenceItem,
    GitCommitInfo,
    WorkItem,
)
from datetime import datetime, timezone


def test_optional_source_result_requires_source_id():
    with pytest.raises(ValueError, match="source_id"):
        OptionalSourceResult(source_id=" ", status=SourceStatus.OK)


@pytest.mark.parametrize(
    "status", [SourceStatus.SKIPPED, SourceStatus.PARTIAL, SourceStatus.ERROR]
)
def test_non_ok_result_requires_skip_reason(status):
    with pytest.raises(ValueError, match="skip_reason"):
        OptionalSourceResult(source_id="local_git", status=status)


def test_ok_result_does_not_require_skip_reason():
    result = OptionalSourceResult(source_id="local_git", status=SourceStatus.OK)

    assert result.skip_reason is None


def test_signal_models_enforce_timestamp_and_inference_invariants():
    with pytest.raises(ValueError, match="timestamp must be timezone-aware"):
        GitCommitInfo(
            sha="abc",
            short_sha="abc",
            timestamp=datetime(2026, 12, 22),
            author_email="dev@example.test",
            author_name="Developer",
            subject="change",
        )
    with pytest.raises(ValueError, match="inferred=True"):
        EvidenceItem(
            category=EvidenceCategory.PROSE_INFERRED,
            inferred=False,
            summary="prose",
        )


def test_work_item_rejects_reversed_activity_bounds():
    with pytest.raises(ValueError, match="first_activity_at"):
        WorkItem(
            work_item_id="ticket:PROJ-123",
            ticket_key="PROJ-123",
            primary_category=EvidenceCategory.PROPOSED_RESEARCH,
            first_activity_at=datetime(2026, 12, 22, 12, tzinfo=timezone.utc),
            last_activity_at=datetime(2026, 12, 22, 11, tzinfo=timezone.utc),
        )

