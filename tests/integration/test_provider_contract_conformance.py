"""Parameterized contract conformance tests across all 7 LLMProvider adapters."""

import json
from typing import Any
from urllib.request import Request
import pytest

from standup_ai.providers import (
    CredentialReference,
    InMemoryCredentialStore,
    LLMProvider,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
    SynthesisRequest,
    create_provider,
)
from standup_ai.providers.subprocess_runner import SubprocessResult


class _FakeHttpResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


_VALID_DRAFT_DICT = {
    "completed_yesterday": [
        {"text": "Completed contract conformance suite", "ticket_key": "SPEC-004", "inferred": False}
    ],
    "planned_today": [
        {"text": "Begin Spec 005 standup synthesis workflow", "ticket_key": "SPEC-005", "inferred": False}
    ],
    "blockers_approvals_decisions": [],
    "ai_specific_notes": [
        {
            "text": "Verified all 7 provider adapters pass shared contract",
            "evidence_category": "applied_validated",
            "ticket_key": "SPEC-004",
            "inferred": False,
        }
    ],
}
_VALID_DRAFT_JSON = json.dumps(_VALID_DRAFT_DICT)


def _build_provider(
    provider_id: ProviderId,
    *,
    output_text: str = _VALID_DRAFT_JSON,
    transmitted_sink: list[str] | None = None,
    call_counter: list[int] | None = None,
) -> LLMProvider:
    store = InMemoryCredentialStore()
    store.set_secret(CredentialReference.for_provider(provider_id), "sk-synthetic-conformance-0001")

    def fake_runner(args, stdin_text, timeout, cwd) -> SubprocessResult:
        if call_counter is not None:
            call_counter.append(1)
        if transmitted_sink is not None:
            transmitted_sink.append(" ".join(args) + "\n" + (stdin_text or ""))
        return SubprocessResult(returncode=0, stdout=output_text, stderr="", elapsed_ms=110)

    def fake_http(req: Request, timeout: float) -> _FakeHttpResponse:
        if call_counter is not None:
            call_counter.append(1)
        if transmitted_sink is not None and req.data:
            transmitted_sink.append(req.data.decode("utf-8", errors="replace"))
        if provider_id is ProviderId.ANTHROPIC:
            return _FakeHttpResponse({"content": [{"type": "text", "text": output_text}]})
        if provider_id is ProviderId.OLLAMA:
            return _FakeHttpResponse({"message": {"role": "assistant", "content": output_text}})
        return _FakeHttpResponse({"choices": [{"message": {"content": output_text}}]})

    base_url = None
    model = None
    if provider_id is ProviderId.OPENAI_COMPATIBLE:
        base_url = "https://compat.example.internal/v1"
    elif provider_id is ProviderId.OLLAMA:
        base_url = "http://127.0.0.1:11434"
        model = "llama3.2:latest"

    cfg = ProviderConfig(provider_id=provider_id, base_url=base_url, model=model)
    return create_provider(
        cfg,
        credential_store=store,
        runner=fake_runner,
        resolver=lambda name, explicit: name,
        http_opener=fake_http,
    )


@pytest.mark.parametrize("provider_id", list(ProviderId))
def test_all_providers_produce_identical_standup_draft_structure(provider_id: ProviderId) -> None:
    transmitted: list[str] = []
    provider = _build_provider(provider_id, transmitted_sink=transmitted)
    req = SynthesisRequest(
        payload=RedactedPayload(
            items=(
                RedactedWorkItem(
                    summary="Fixed login with password=LeakyPassword42",
                    ticket_key="SPEC-004",
                    evidence_category="applied_validated",
                ),
            ),
            window_start_iso="2026-04-01T00:00:00Z",
            window_end_iso="2026-04-02T00:00:00Z",
            redacted=True,
            source_session_count=1,
        )
    )
    response = provider.synthesize(req)

    assert response.provider_id is provider_id
    assert response.within_budget is True
    assert response.residual_secrets_masked >= 1
    assert response.draft.ai_specific_notes[0].evidence_category == "applied_validated"
    if provider_id is ProviderId.DEMO_MOCK:
        assert not transmitted
        assert "LeakyPassword42" not in response.draft.completed_yesterday[0].text
        assert "****" in response.draft.completed_yesterday[0].text
    else:
        assert response.draft.completed_yesterday[0].text == "Completed contract conformance suite"
        # Verify the residual password was masked with **** before transmission
        assert transmitted
        assert "LeakyPassword42" not in transmitted[0]
        assert "****" in transmitted[0]


@pytest.mark.parametrize("provider_id", list(ProviderId))
def test_all_providers_reject_unredacted_payload(provider_id: ProviderId) -> None:
    calls: list[int] = []
    provider = _build_provider(provider_id, call_counter=calls)
    req = SynthesisRequest(
        payload=RedactedPayload(
            items=(RedactedWorkItem(summary="Raw unredacted text"),),
            window_start_iso="2026-04-01T00:00:00Z",
            window_end_iso="2026-04-02T00:00:00Z",
            redacted=False,
        )
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.synthesize(req)
    assert exc_info.value.code is ProviderErrorCode.PRIVACY_VIOLATION
    assert calls == []


@pytest.mark.parametrize(
    "provider_id",
    [pid for pid in ProviderId if pid is not ProviderId.DEMO_MOCK],
)
def test_all_providers_fail_fast_without_retry_on_malformed_output(provider_id: ProviderId) -> None:
    calls: list[int] = []
    provider = _build_provider(provider_id, output_text="{broken json", call_counter=calls)
    req = SynthesisRequest(
        payload=RedactedPayload(
            items=(RedactedWorkItem(summary="Work summary"),),
            window_start_iso="2026-04-01T00:00:00Z",
            window_end_iso="2026-04-02T00:00:00Z",
            redacted=True,
        )
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.synthesize(req)
    assert exc_info.value.code is ProviderErrorCode.INVALID_OUTPUT
    assert len(calls) == 1
