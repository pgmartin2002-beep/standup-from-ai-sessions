"""Unit tests for Spec 005 deterministic post-processing and honesty guardrails."""

from __future__ import annotations

from standup_ai.draft.models import BlockKey, GenerationOptions
from standup_ai.draft.postprocess import postprocess_synthesis_draft
from standup_ai.draft.prompt_builder import (
    build_redacted_payload_from_work_items,
    build_standup_instructions,
    normalize_evidence_category,
)
from standup_ai.providers.models import (
    AiNoteItem,
    DraftItem,
    RedactedPayload,
    RedactedWorkItem,
    StandupSynthesisDraft,
)
from standup_ai.signals.models import EvidenceCategory, EvidenceItem, WorkItem


def _sample_payload(items: tuple[RedactedWorkItem, ...]) -> RedactedPayload:
    return RedactedPayload(
        items=items,
        window_start_iso="2026-12-23T00:00:00+00:00",
        window_end_iso="2026-12-24T00:00:00+00:00",
        redacted=True,
        source_session_count=len(items),
    )


def test_deterministic_evidence_ceiling_prevents_llm_certainty_upgrade() -> None:
    payload = _sample_payload(
        (
            RedactedWorkItem(
                summary="Uncommitted refactor on auth module",
                ticket_key="PROJ-123",
                evidence_category="applied_pending_review",
            ),
            RedactedWorkItem(
                summary="Read-only research ruling out Redis caching",
                ticket_key=None,
                evidence_category="proposed_research",
            ),
        )
    )
    # Stubbed LLM attempts to hallucinate 'applied_validated' for both items and a new ticket
    synthesis = StandupSynthesisDraft(
        completed_yesterday=(),
        planned_today=(),
        blockers_approvals_decisions=(),
        ai_specific_notes=(
            AiNoteItem(
                text="Refactored auth module",
                evidence_category="applied_validated",
                ticket_key="PROJ-123",
                inferred=False,
            ),
            AiNoteItem(
                text="Ruled out Redis caching",
                evidence_category="applied_validated",
                ticket_key=None,
                inferred=False,
            ),
            AiNoteItem(
                text="Suggested rotating tokens",
                evidence_category="applied_validated",
                ticket_key="PROJ-999",
                inferred=False,
            ),
        ),
    )

    blocks = postprocess_synthesis_draft(synthesis, payload, GenerationOptions())
    ai_block = next(b for b in blocks if b.key == BlockKey.AI_NOTE)
    assert ai_block.items[0].evidence_category == "applied_pending_review"
    assert ai_block.items[0].inferred is False
    assert ai_block.items[1].evidence_category == "proposed_research"
    assert ai_block.items[2].evidence_category == "prose_only"
    assert ai_block.items[2].inferred is True


def test_ticket_grouping_merges_duplicate_ticket_items() -> None:
    payload = _sample_payload(
        (
            RedactedWorkItem(
                summary="Login migration commits",
                ticket_key="PROJ-123",
                evidence_category="applied_validated",
            ),
        )
    )
    synthesis = StandupSynthesisDraft(
        completed_yesterday=(
            DraftItem(text="Migrated OAuth callback", ticket_key="PROJ-123"),
            DraftItem(text="Added unit tests for callback", ticket_key="proj-123"),
            DraftItem(text="Reviewed 2 team PRs", ticket_key="PROJ-130"),
        ),
        planned_today=(),
        blockers_approvals_decisions=(),
        ai_specific_notes=(),
    )

    blocks = postprocess_synthesis_draft(synthesis, payload, GenerationOptions())
    completed = next(b for b in blocks if b.key == BlockKey.COMPLETED_YESTERDAY)
    assert len(completed.items) == 2
    assert completed.items[0].ticket_key == "PROJ-123"
    assert "Migrated OAuth callback" in completed.items[0].text
    assert "Added unit tests for callback" in completed.items[0].text


def test_hard_six_line_cap_consolidates_overflow() -> None:
    payload = _sample_payload(())
    many_items = tuple(DraftItem(text=f"Completed task {i}", ticket_key=f"PROJ-{i}") for i in range(1, 10))
    synthesis = StandupSynthesisDraft(
        completed_yesterday=many_items,
        planned_today=(),
        blockers_approvals_decisions=(),
        ai_specific_notes=(),
    )

    blocks = postprocess_synthesis_draft(synthesis, payload, GenerationOptions(language="en"))
    completed = next(b for b in blocks if b.key == BlockKey.COMPLETED_YESTERDAY)
    assert len(completed.items) == 6
    assert "+4 more item(s)" in completed.items[-1].text


def test_sparse_source_strips_placeholders_forces_inferred_blockers_and_adds_questions() -> None:
    payload = _sample_payload(())
    synthesis = StandupSynthesisDraft(
        completed_yesterday=(DraftItem(text="None"),),
        planned_today=(DraftItem(text="N/A"),),
        blockers_approvals_decisions=(
            DraftItem(text="Need eng mgmt decision on shared staging", inferred=False),
        ),
        ai_specific_notes=(
            AiNoteItem(text="Ninguno", evidence_category="prose_only", inferred=True),
        ),
    )

    blocks = postprocess_synthesis_draft(
        synthesis,
        payload,
        GenerationOptions(language="es", only_local_sessions=True),
    )
    by_key = {b.key: b for b in blocks}

    assert len(by_key[BlockKey.COMPLETED_YESTERDAY].items) == 0
    assert by_key[BlockKey.COMPLETED_YESTERDAY].empty_question is not None
    assert by_key[BlockKey.COMPLETED_YESTERDAY].empty_question.startswith("¿")

    assert len(by_key[BlockKey.PLANNED_TODAY].items) == 0
    assert by_key[BlockKey.PLANNED_TODAY].empty_question is not None

    # Local-sessions-only blocker MUST be marked inferred=True
    assert len(by_key[BlockKey.BLOCKERS].items) == 1
    assert by_key[BlockKey.BLOCKERS].items[0].inferred is True

    assert len(by_key[BlockKey.AI_NOTE].items) == 0
    assert by_key[BlockKey.AI_NOTE].empty_question is not None


def test_work_item_bridge_normalizes_prose_inferred_and_preserves_signals() -> None:
    assert normalize_evidence_category(EvidenceCategory.PROSE_INFERRED) == "prose_only"

    work_item = WorkItem(
        work_item_id="wi-1",
        ticket_key="PROJ-134",
        workspace_paths=(r"C:\workspace\app",),
        branch_names=("feat/PROJ-134-reporting",),
        primary_category=EvidenceCategory.PROSE_INFERRED,
        evidence=(
            EvidenceItem(
                category=EvidenceCategory.PROSE_INFERRED,
                inferred=True,
                summary="Proposed pagination design",
                unchecked_plan_items=("Add CSV export endpoint",),
            ),
        ),
    )
    payload = build_redacted_payload_from_work_items(
        [work_item],
        window_start_iso="2026-12-23T00:00:00+00:00",
        window_end_iso="2026-12-24T00:00:00+00:00",
        source_session_count=1,
    )
    assert payload.redacted is True
    assert payload.items[0].evidence_category == "prose_only"
    assert "branch:feat/PROJ-134-reporting" in payload.items[0].signals
    assert "unchecked_plan:Add CSV export endpoint" in payload.items[0].signals

    instructions = build_standup_instructions(GenerationOptions(only_local_sessions=True, language="es"))
    assert "unchecked plan items" in instructions
    assert "unfinished branches" in instructions
    assert "'es'" in instructions
