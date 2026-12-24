"""End-to-end integration tests for Spec 005 standup draft generation and formatting."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from standup_ai.draft import (
    BlockKey,
    GenerationOptions,
    OutputFormat,
    StandupTemplate,
    build_redacted_payload_from_work_items,
    generate_standup_draft,
)
from standup_ai.providers.contract import LLMProvider
from standup_ai.providers.models import (
    AiNoteItem,
    AvailabilityState,
    DraftItem,
    ProviderAvailability,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
    StandupSynthesisDraft,
    SynthesisRequest,
    SynthesisResponse,
)
from standup_ai.signals.models import EvidenceCategory, EvidenceItem, WorkItem
from standup_ai.state import load_last_generated_at


class StubLLMProvider(LLMProvider):
    """Deterministic in-memory provider stub that records calls and returns synthetic drafts."""

    def __init__(self, draft: StandupSynthesisDraft | None = None, *, error: ProviderError | None = None) -> None:
        self._draft = draft
        self._error = error
        self.calls: list[SynthesisRequest] = []

    @property
    def provider_id(self) -> ProviderId:
        return ProviderId.COPILOT_CLI

    def probe_availability(self) -> ProviderAvailability:
        return ProviderAvailability(
            provider_id=self.provider_id,
            state=AvailabilityState.AVAILABLE,
            detail="stub available",
        )

    def generate_standup(self, request: SynthesisRequest) -> SynthesisResponse:
        self.calls.append(request)
        if self._error is not None:
            raise self._error
        assert self._draft is not None
        return SynthesisResponse.build(
            draft=self._draft,
            provider_id=self.provider_id,
            model="stub-model",
            elapsed_ms=120,
        )


def test_end_to_end_generation_from_work_items_slack_and_teams_without_persisting_draft(
    tmp_path: Path,
) -> None:
    work_items = [
        WorkItem(
            work_item_id="wi-1",
            ticket_key="PROJ-123",
            workspace_paths=(r"C:\workspace\company\api",),
            branch_names=("feat/PROJ-123-auth",),
            primary_category=EvidenceCategory.APPLIED_VALIDATED,
            evidence=(
                EvidenceItem(
                    category=EvidenceCategory.APPLIED_VALIDATED,
                    inferred=False,
                    summary="Login migration merged in PR #45",
                    pr_references=("https://github.com/org/repo/pull/45",),
                ),
            ),
        ),
        WorkItem(
            work_item_id="wi-2",
            ticket_key="PROJ-134",
            workspace_paths=(r"C:\workspace\company\api",),
            branch_names=("feat/PROJ-134-reporting",),
            primary_category=EvidenceCategory.APPLIED_PENDING_REVIEW,
            evidence=(
                EvidenceItem(
                    category=EvidenceCategory.APPLIED_PENDING_REVIEW,
                    inferred=False,
                    summary="Reporting endpoint draft implemented locally",
                    unchecked_plan_items=("Add pagination tests",),
                ),
            ),
        ),
        WorkItem(
            work_item_id="wi-3",
            ticket_key=None,
            workspace_paths=(r"C:\workspace\company\api",),
            primary_category=EvidenceCategory.PROPOSED_RESEARCH,
            evidence=(
                EvidenceItem(
                    category=EvidenceCategory.PROPOSED_RESEARCH,
                    inferred=False,
                    summary="Research on report caching ruled out Redis",
                ),
            ),
        ),
    ]
    payload = build_redacted_payload_from_work_items(
        work_items,
        window_start_iso="2026-12-23T00:00:00+00:00",
        window_end_iso="2026-12-24T00:00:00+00:00",
        source_session_count=3,
    )

    stub_response = StandupSynthesisDraft(
        completed_yesterday=(
            DraftItem(
                text="Login migration: [PR #45](https://github.com/org/repo/pull/45) merged.",
                ticket_key="PROJ-123",
            ),
        ),
        planned_today=(
            DraftItem(
                text="Finish reporting endpoint and add pagination tests on feat/PROJ-134-reporting.",
                ticket_key="PROJ-134",
            ),
        ),
        blockers_approvals_decisions=(),
        ai_specific_notes=(
            AiNoteItem(
                text="Agent refactored auth module (PR #45)",
                evidence_category="applied_validated",
                ticket_key="PROJ-123",
            ),
            AiNoteItem(
                text="Agent drafted reporting endpoint locally",
                evidence_category="applied_validated",  # LLM tries to upgrade -> must be capped!
                ticket_key="PROJ-134",
            ),
            AiNoteItem(
                text="Research on report caching ruled out Redis (no ticket)",
                evidence_category="proposed_research",
                ticket_key=None,
            ),
        ),
    )
    provider = StubLLMProvider(stub_response)
    state_file = tmp_path / "state.json"
    fixed_now = datetime(2026, 12, 24, 9, 15, tzinfo=timezone.utc)

    draft = generate_standup_draft(
        payload,
        provider,
        GenerationOptions(language="en", output_format=OutputFormat.TEAMS, only_local_sessions=True),
        state_path=state_file,
        now=fixed_now,
    )

    assert len(provider.calls) == 1
    assert draft.output_format == OutputFormat.TEAMS
    assert "**Completed yesterday**" in draft.editable_text
    assert "[PR #45](https://github.com/org/repo/pull/45)" in draft.editable_text
    assert "_Any blockers, approvals, or decisions needed from engineering mgmt?_" in draft.editable_text

    # Deterministic ceiling capped PROJ-134 back to applied_pending_review
    ai_block = draft.get_block(BlockKey.AI_NOTE)
    assert ai_block.items[1].evidence_category == "applied_pending_review"
    assert "(applied, pending human review)" in draft.editable_text

    # Switching to Slack does NOT call the LLM again
    slack_text = draft.render(OutputFormat.SLACK)
    assert len(provider.calls) == 1
    assert "*Completed yesterday*" in slack_text
    assert "<https://github.com/org/repo/pull/45|PR #45>" in slack_text

    # Only last_generated_at timestamp is persisted; zero draft content on disk
    saved_ts, warn = load_last_generated_at(state_file)
    assert warn is None
    assert saved_ts == fixed_now
    assert list(tmp_path.iterdir()) == [state_file]
    assert "Login migration" not in state_file.read_text(encoding="utf-8")


def test_cross_language_spanish_output_from_english_sessions() -> None:
    payload = RedactedPayload(
        items=(
            RedactedWorkItem(
                summary="Implemented auth retry logic on branch feat/PROJ-200",
                ticket_key="PROJ-200",
                evidence_category="applied_pending_review",
            ),
        ),
        window_start_iso="2026-12-23T00:00:00+00:00",
        window_end_iso="2026-12-24T00:00:00+00:00",
        redacted=True,
    )
    stub_response = StandupSynthesisDraft(
        completed_yesterday=(
            DraftItem(text="Implementada lógica de reintento en autenticación.", ticket_key="PROJ-200"),
        ),
        planned_today=(),
        blockers_approvals_decisions=(
            DraftItem(text="Pendiente aprobación de presupuesto para licencia X."),
        ),
        ai_specific_notes=(
            AiNoteItem(
                text="El agente aplicó cambios en feat/PROJ-200",
                evidence_category="applied_pending_review",
                ticket_key="PROJ-200",
            ),
        ),
    )
    provider = StubLLMProvider(stub_response)

    draft = generate_standup_draft(
        payload,
        provider,
        GenerationOptions(
            language="es",
            output_format=OutputFormat.SLACK,
            only_local_sessions=True,
            record_timestamp=False,
        ),
    )

    assert "*Completado ayer*" in draft.editable_text
    assert "PROJ-200" in draft.editable_text
    assert "¿Cuáles son tus prioridades principales para hoy?" in draft.editable_text
    assert "[inferred]" in draft.editable_text
    assert "aplicado, pendiente de revisión humana" in draft.editable_text


def test_malformed_provider_error_propagates_without_fabricating_draft(tmp_path: Path) -> None:
    payload = RedactedPayload(
        items=(),
        window_start_iso="2026-12-23T00:00:00+00:00",
        window_end_iso="2026-12-24T00:00:00+00:00",
        redacted=True,
    )
    provider = StubLLMProvider(
        error=ProviderError(
            code=ProviderErrorCode.INVALID_OUTPUT,
            provider_id=ProviderId.COPILOT_CLI,
            message="Provider returned malformed JSON.",
            remediation="Retry generation.",
        )
    )
    state_file = tmp_path / "state.json"

    with pytest.raises(ProviderError) as exc_info:
        generate_standup_draft(payload, provider, state_path=state_file)

    assert exc_info.value.code == ProviderErrorCode.INVALID_OUTPUT
    assert not state_file.exists()


def test_custom_template_in_generation_options() -> None:
    payload = RedactedPayload(
        items=(),
        window_start_iso="2026-12-23T00:00:00+00:00",
        window_end_iso="2026-12-24T00:00:00+00:00",
        redacted=True,
    )
    provider = StubLLMProvider(
        StandupSynthesisDraft(
            completed_yesterday=(),
            planned_today=(),
            blockers_approvals_decisions=(),
            ai_specific_notes=(),
        )
    )
    custom = StandupTemplate(
        headings={
            BlockKey.COMPLETED_YESTERDAY: "1. Done",
            BlockKey.PLANNED_TODAY: "2. Next",
            BlockKey.BLOCKERS: "3. Help",
            BlockKey.AI_NOTE: "4. AI",
        },
        header="Team Standup",
    )
    draft = generate_standup_draft(
        payload,
        provider,
        GenerationOptions(template=custom, record_timestamp=False),
    )
    assert draft.editable_text.startswith("Team Standup\n\n**1. Done**")
