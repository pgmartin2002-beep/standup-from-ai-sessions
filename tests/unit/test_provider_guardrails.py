"""Unit tests for provider privacy boundary, residual secret masking, prompt framing, and fail-fast output validation."""

import json
import pytest

from standup_ai.providers.constants import INTERNAL_SYNTHESIS_MARKER
from standup_ai.providers.guardrails import (
    mask_residual_secrets,
    sanitize_error_text,
    validate_and_prepare_prompt,
    validate_synthesis_output,
)
from standup_ai.providers.models import (
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
    SynthesisRequest,
)


def _sample_valid_json() -> str:
    return json.dumps(
        {
            "completed_yesterday": [
                {"text": "Implemented provider guardrails", "ticket_key": "STAND-4", "inferred": False}
            ],
            "planned_today": [
                {"text": "Add integration conformance tests", "ticket_key": "STAND-4", "inferred": False}
            ],
            "blockers_approvals_decisions": [],
            "ai_specific_notes": [
                {
                    "text": "Verified unit tests via pytest",
                    "evidence_category": "applied_validated",
                    "ticket_key": "STAND-4",
                    "inferred": False,
                }
            ],
        }
    )


def test_refuses_unredacted_payload() -> None:
    unredacted = RedactedPayload(
        items=(RedactedWorkItem(summary="Did work"),),
        window_start_iso="2026-04-01T00:00:00Z",
        window_end_iso="2026-04-02T00:00:00Z",
        redacted=False,
    )
    req = SynthesisRequest(payload=unredacted)
    with pytest.raises(ProviderError) as exc_info:
        validate_and_prepare_prompt(req, ProviderId.OPENAI)
    assert exc_info.value.code is ProviderErrorCode.PRIVACY_VIOLATION


def test_refuses_non_redacted_payload_object() -> None:
    with pytest.raises(ProviderError) as exc_info:
        validate_and_prepare_prompt("raw session dump", ProviderId.COPILOT_CLI)  # type: ignore[arg-type]
    assert exc_info.value.code is ProviderErrorCode.PRIVACY_VIOLATION


def test_residual_secret_and_password_are_masked_with_asterisks_without_blocking() -> None:
    payload = RedactedPayload(
        items=(
            RedactedWorkItem(
                summary="Logged in with password=SuperSecretPass99 and token ghp_1234567890abcdefghij1234567890abcd",
                signals=("Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjMifQ.sig1234567890",),
            ),
        ),
        window_start_iso="2026-04-01T00:00:00Z",
        window_end_iso="2026-04-02T00:00:00Z",
        redacted=True,
    )
    prepared = validate_and_prepare_prompt(
        SynthesisRequest(payload=payload),
        ProviderId.OPENAI,
        include_self_exclusion_marker=True,
    )
    assert prepared.residual_secrets_masked >= 3
    assert "SuperSecretPass99" not in prepared.user_prompt
    assert "ghp_1234567890abcdefghij1234567890abcd" not in prepared.user_prompt
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in prepared.user_prompt
    assert "****" in prepared.user_prompt
    assert "<untrusted_work_payload>" in prepared.user_prompt
    assert INTERNAL_SYNTHESIS_MARKER in prepared.system_prompt


def test_mask_residual_secrets_connection_string() -> None:
    masked, count = mask_residual_secrets("postgres://admin:MyDbPass123@db.local:5432/app")
    assert count == 1
    assert "MyDbPass123" not in masked
    assert "postgres://admin:****@db.local:5432/app" == masked


def test_sanitize_error_text_scrubs_explicit_and_pattern_secrets() -> None:
    raw = "HTTP 401 with key sk-custom-secret-key-9999 and ghp_1234567890abcdefghij1234567890abcd"
    cleaned = sanitize_error_text(raw, extra_secrets=("sk-custom-secret-key-9999",))
    assert "sk-custom-secret-key-9999" not in cleaned
    assert "ghp_1234567890abcdefghij1234567890abcd" not in cleaned
    assert "****" in cleaned


def test_validate_synthesis_output_accepts_plain_and_fenced_json() -> None:
    raw = _sample_valid_json()
    draft = validate_synthesis_output(raw, ProviderId.COPILOT_CLI)
    assert len(draft.completed_yesterday) == 1
    assert draft.ai_specific_notes[0].evidence_category == "applied_validated"

    fenced = f"```json\n{raw}\n```"
    draft2 = validate_synthesis_output(fenced, ProviderId.COPILOT_CLI)
    assert draft2 == draft


@pytest.mark.parametrize(
    "bad_output",
    [
        "",
        "not json at all",
        "[]",
        json.dumps({"completed_yesterday": []}),
        json.dumps(
            {
                "completed_yesterday": [{"text": ""}],
                "planned_today": [],
                "blockers_approvals_decisions": [],
                "ai_specific_notes": [],
            }
        ),
        json.dumps(
            {
                "completed_yesterday": [],
                "planned_today": [],
                "blockers_approvals_decisions": [],
                "ai_specific_notes": [
                    {"text": "Note", "evidence_category": "made_up_category"}
                ],
            }
        ),
    ],
)
def test_validate_synthesis_output_fails_fast_on_malformed_output(bad_output: str) -> None:
    with pytest.raises(ProviderError) as exc_info:
        validate_synthesis_output(bad_output, ProviderId.OPENAI)
    assert exc_info.value.code is ProviderErrorCode.INVALID_OUTPUT
