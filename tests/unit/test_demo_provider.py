"""Unit tests for the deterministic offline DemoOfflineProvider."""

from __future__ import annotations

import pytest

from standup_ai.demo.provider import DemoOfflineProvider
from standup_ai.providers.models import (
    AvailabilityState,
    ProviderCategory,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
    SynthesisRequest,
)


def _sample_payload(*, include_prose_only: bool = True, redacted: bool = True) -> RedactedPayload:
    items = [
        RedactedWorkItem(
            summary="Shipped AUTH-412 OAuth token refresh middleware (PR #418 merged)",
            evidence_category="applied_validated",
            ticket_key="AUTH-412",
            signals=(
                "merged-pr:PR #418",
                "file-edit:src/auth/token_rotator.py",
                "[github-blocker] PR #421 awaiting architecture approval",
                "[jira-next] AUTH-418 — Roll out OAuth refresh metrics (In Progress)",
                "[calendar-today] 10:00 — Payments Architecture Sync",
            ),
        ),
        RedactedWorkItem(
            summary="Implemented DATA-108 CSV streaming refactor (uncommitted edits)",
            evidence_category="applied_pending_review",
            ticket_key="DATA-108",
            signals=("file-edit:src/export/csv_stream.py",),
        ),
    ]
    if include_prose_only:
        items.append(
            RedactedWorkItem(
                summary="Discussed OPS-99 alert fatigue and warehouse timeout hypotheses",
                evidence_category="prose_only",
                ticket_key="OPS-99",
                signals=(),
            )
        )
    return RedactedPayload(
        window_start_iso="2026-03-18T00:00:00Z",
        window_end_iso="2026-03-18T23:59:59Z",
        items=tuple(items),
        redacted=redacted,
    )


def test_demo_provider_probe_is_available_offline() -> None:
    provider = DemoOfflineProvider()
    assert provider.provider_id == ProviderId.DEMO_MOCK
    assert provider.category == ProviderCategory.DEMO
    avail = provider.probe()
    assert avail.state == AvailabilityState.AVAILABLE
    assert avail.detected_models == ("demo-deterministic-v1",)


def test_demo_provider_is_deterministic_and_respects_max_lines() -> None:
    provider = DemoOfflineProvider()
    req = SynthesisRequest(payload=_sample_payload(), language="en", max_lines_per_block=6)
    first = provider.synthesize(req)
    second = provider.synthesize(req)
    assert first.draft == second.draft
    assert 1 <= len(first.draft.completed_yesterday) <= 6
    assert 1 <= len(first.draft.planned_today) <= 6
    assert 1 <= len(first.draft.blockers_approvals_decisions) <= 6
    assert 1 <= len(first.draft.ai_specific_notes) <= 6
    assert any(note.inferred for note in first.draft.ai_specific_notes)
    assert any("PR #421" in item.text for item in first.draft.blockers_approvals_decisions)
    assert any("AUTH-418" in item.text for item in first.draft.planned_today)


def test_demo_provider_responds_to_session_toggle_and_languages() -> None:
    provider = DemoOfflineProvider()
    without_prose = provider.synthesize(
        SynthesisRequest(payload=_sample_payload(include_prose_only=False), language="en")
    )
    assert not any(note.inferred for note in without_prose.draft.ai_specific_notes)

    spanish = provider.synthesize(
        SynthesisRequest(payload=_sample_payload(), language="es")
    )
    assert any("Implementada" in item.text for item in spanish.draft.completed_yesterday)
    assert any(note.inferred for note in spanish.draft.ai_specific_notes)

    fallback = provider.synthesize(
        SynthesisRequest(payload=_sample_payload(), language="fr")
    )
    assert len(fallback.draft.completed_yesterday) >= 1


def test_demo_provider_enforces_redaction_guardrail() -> None:
    provider = DemoOfflineProvider()
    with pytest.raises(ProviderError) as exc_info:
        provider.synthesize(
            SynthesisRequest(payload=_sample_payload(redacted=False))
        )
    assert exc_info.value.code == ProviderErrorCode.PRIVACY_VIOLATION
