"""Unit tests for Direct API LLM provider adapters (OpenAI, Anthropic, GitHub Models, OpenAI-compatible)."""

import io
import json
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request
import pytest

from standup_ai.providers.credentials import InMemoryCredentialStore
from standup_ai.providers.direct_api import DirectApiProvider
from standup_ai.providers.models import (
    AvailabilityState,
    CredentialReference,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
    SynthesisRequest,
)


class _FakeHttpResponse:
    def __init__(self, body: dict[str, Any]) -> None:
        self._bytes = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _valid_draft_str() -> str:
    return json.dumps(
        {
            "completed_yesterday": [{"text": "Shipped direct API adapter", "ticket_key": "API-1", "inferred": False}],
            "planned_today": [{"text": "Test Ollama adapter", "ticket_key": "API-1", "inferred": False}],
            "blockers_approvals_decisions": [],
            "ai_specific_notes": [
                {
                    "text": "Validated HTTP error mapping",
                    "evidence_category": "applied_validated",
                    "ticket_key": "API-1",
                    "inferred": False,
                }
            ],
        }
    )


def _sample_request() -> SynthesisRequest:
    return SynthesisRequest(
        payload=RedactedPayload(
            items=(RedactedWorkItem(summary="Implemented DirectApiProvider", ticket_key="API-1"),),
            window_start_iso="2026-04-01T00:00:00Z",
            window_end_iso="2026-04-02T00:00:00Z",
            redacted=True,
        )
    )


def test_openai_compatible_and_github_models_send_bearer_header_and_parse_response() -> None:
    store = InMemoryCredentialStore()
    store.set_secret(CredentialReference.for_provider(ProviderId.OPENAI_COMPATIBLE), "sk-synthetic-compat-9999")
    captured: dict[str, Any] = {}

    def fake_opener(req: Request, timeout: float) -> _FakeHttpResponse:
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["body"] = json.loads((req.data or b"").decode("utf-8"))
        return _FakeHttpResponse({"choices": [{"message": {"content": _valid_draft_str()}}]})

    provider = DirectApiProvider(
        ProviderConfig(
            provider_id=ProviderId.OPENAI_COMPATIBLE,
            base_url="https://gateway.example.internal/v1",
            model="custom-model",
        ),
        credential_store=store,
        http_opener=fake_opener,
    )
    assert provider.probe().state is AvailabilityState.AVAILABLE
    resp = provider.synthesize(_sample_request())

    assert captured["url"] == "https://gateway.example.internal/v1/chat/completions"
    assert captured["auth"] == "Bearer sk-synthetic-compat-9999"
    assert captured["body"]["model"] == "custom-model"
    assert resp.draft.completed_yesterday[0].text == "Shipped direct API adapter"


def test_anthropic_uses_messages_endpoint_and_x_api_key() -> None:
    store = InMemoryCredentialStore()
    store.set_secret(CredentialReference.for_provider(ProviderId.ANTHROPIC), "sk-ant-synthetic-key-0001")
    captured: dict[str, Any] = {}

    def fake_opener(req: Request, timeout: float) -> _FakeHttpResponse:
        captured["url"] = req.full_url
        captured["x_api_key"] = req.get_header("X-api-key")
        captured["version"] = req.get_header("Anthropic-version")
        return _FakeHttpResponse({"content": [{"type": "text", "text": _valid_draft_str()}]})

    provider = DirectApiProvider(
        ProviderConfig(provider_id=ProviderId.ANTHROPIC),
        credential_store=store,
        http_opener=fake_opener,
    )
    resp = provider.synthesize(_sample_request())
    assert captured["url"].endswith("/messages")
    assert captured["x_api_key"] == "sk-ant-synthetic-key-0001"
    assert captured["version"] == "2023-06-01"
    assert resp.provider_id is ProviderId.ANTHROPIC


def test_missing_api_key_returns_unauthenticated_on_probe_and_synthesize() -> None:
    provider = DirectApiProvider(
        ProviderConfig(provider_id=ProviderId.OPENAI),
        credential_store=InMemoryCredentialStore(),
    )
    assert provider.probe().state is AvailabilityState.UNAUTHENTICATED
    with pytest.raises(ProviderError) as exc_info:
        provider.synthesize(_sample_request())
    assert exc_info.value.code is ProviderErrorCode.UNAUTHENTICATED


def test_http_errors_mapped_and_api_key_never_leaks() -> None:
    secret_key = "sk-super-secret-do-not-leak-7777"
    store = InMemoryCredentialStore()
    store.set_secret(CredentialReference.for_provider(ProviderId.OPENAI), secret_key)

    def _make_http_error(code: int) -> Any:
        def opener(req: Request, timeout: float) -> Any:
            raise HTTPError(
                req.full_url,
                code,
                f"error echoing {secret_key}",
                hdrs=None,  # type: ignore[arg-type]
                fp=io.BytesIO(f"server error for {secret_key}".encode("utf-8")),
            )

        return opener

    for status, expected_code in (
        (401, ProviderErrorCode.UNAUTHENTICATED),
        (429, ProviderErrorCode.RATE_LIMITED),
        (500, ProviderErrorCode.ENDPOINT_ERROR),
    ):
        provider = DirectApiProvider(
            ProviderConfig(provider_id=ProviderId.OPENAI),
            credential_store=store,
            http_opener=_make_http_error(status),
        )
        with pytest.raises(ProviderError) as exc_info:
            provider.synthesize(_sample_request())
        assert exc_info.value.code is expected_code
        assert secret_key not in exc_info.value.message
        assert secret_key not in exc_info.value.remediation


def test_timeout_and_zero_retry_on_malformed_json() -> None:
    store = InMemoryCredentialStore()
    store.set_secret(CredentialReference.for_provider(ProviderId.GITHUB_MODELS), "ghp_synthetic_0001")

    def timeout_opener(req: Request, timeout: float) -> Any:
        raise TimeoutError("timed out")

    provider = DirectApiProvider(
        ProviderConfig(provider_id=ProviderId.GITHUB_MODELS, timeout_seconds=1.0),
        credential_store=store,
        http_opener=timeout_opener,
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.synthesize(_sample_request())
    assert exc_info.value.code is ProviderErrorCode.TIMEOUT

    calls = 0

    def bad_json_opener(req: Request, timeout: float) -> _FakeHttpResponse:
        nonlocal calls
        calls += 1
        return _FakeHttpResponse({"choices": [{"message": {"content": "not valid json"}}]})

    provider2 = DirectApiProvider(
        ProviderConfig(provider_id=ProviderId.GITHUB_MODELS),
        credential_store=store,
        http_opener=bad_json_opener,
    )
    with pytest.raises(ProviderError) as exc_info2:
        provider2.synthesize(_sample_request())
    assert exc_info2.value.code is ProviderErrorCode.INVALID_OUTPUT
    assert calls == 1


def test_named_direct_api_provider_classes_exported_and_validated() -> None:
    from standup_ai.providers import AnthropicProvider, OpenAiCompatibleProvider, create_provider

    store = InMemoryCredentialStore()
    openai_adapter = OpenAiCompatibleProvider(
        ProviderConfig(provider_id=ProviderId.OPENAI),
        credential_store=store,
    )
    assert isinstance(openai_adapter, DirectApiProvider)
    assert openai_adapter.provider_id is ProviderId.OPENAI

    anthropic_adapter = AnthropicProvider(credential_store=store)
    assert isinstance(anthropic_adapter, DirectApiProvider)
    assert anthropic_adapter.provider_id is ProviderId.ANTHROPIC

    assert isinstance(
        create_provider(ProviderConfig(provider_id=ProviderId.ANTHROPIC), credential_store=store),
        AnthropicProvider,
    )
    assert isinstance(
        create_provider(ProviderConfig(provider_id=ProviderId.GITHUB_MODELS), credential_store=store),
        OpenAiCompatibleProvider,
    )

    with pytest.raises(ProviderError) as exc_info:
        OpenAiCompatibleProvider(ProviderConfig(provider_id=ProviderId.ANTHROPIC))
    assert exc_info.value.code is ProviderErrorCode.INVALID_CONFIG

    with pytest.raises(ProviderError) as exc_info2:
        AnthropicProvider(ProviderConfig(provider_id=ProviderId.OPENAI))
    assert exc_info2.value.code is ProviderErrorCode.INVALID_CONFIG
