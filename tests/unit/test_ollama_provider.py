"""Unit tests for the local Ollama LLM provider adapter (strict loopback, zero external egress)."""

import json
from typing import Any
from urllib.error import URLError
from urllib.request import Request
import pytest

from standup_ai.providers.models import (
    AvailabilityState,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
    SynthesisRequest,
)
from standup_ai.providers.ollama import OllamaProvider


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
            "completed_yesterday": [{"text": "Ran offline Ollama synthesis", "ticket_key": "LOC-1", "inferred": False}],
            "planned_today": [{"text": "Verify zero egress", "ticket_key": "LOC-1", "inferred": False}],
            "blockers_approvals_decisions": [],
            "ai_specific_notes": [
                {
                    "text": "Executed locally on loopback",
                    "evidence_category": "applied_validated",
                    "ticket_key": "LOC-1",
                    "inferred": False,
                }
            ],
        }
    )


def _sample_request() -> SynthesisRequest:
    return SynthesisRequest(
        payload=RedactedPayload(
            items=(RedactedWorkItem(summary="Local model smoke test", ticket_key="LOC-1"),),
            window_start_iso="2026-04-01T00:00:00Z",
            window_end_iso="2026-04-02T00:00:00Z",
            redacted=True,
        )
    )


def test_ollama_rejects_remote_host_zero_egress() -> None:
    with pytest.raises(ProviderError) as exc_info:
        OllamaProvider(
            ProviderConfig(provider_id=ProviderId.OLLAMA, base_url="http://192.168.1.99:11434")
        )
    assert exc_info.value.code is ProviderErrorCode.INVALID_CONFIG


def test_ollama_probe_available_no_models_and_unreachable() -> None:
    ok = OllamaProvider(
        http_opener=lambda req, timeout: _FakeHttpResponse(
            {"models": [{"name": "llama3.2:latest"}, {"name": "qwen2.5:7b"}]}
        )
    )
    avail = ok.probe()
    assert avail.state is AvailabilityState.AVAILABLE
    assert avail.detected_models == ("llama3.2:latest", "qwen2.5:7b")

    empty = OllamaProvider(http_opener=lambda req, timeout: _FakeHttpResponse({"models": []}))
    assert empty.probe().state is AvailabilityState.UNAVAILABLE

    down = OllamaProvider(http_opener=lambda req, timeout: (_ for _ in ()).throw(URLError("refused")))
    avail_down = down.probe()
    assert avail_down.state is AvailabilityState.UNREACHABLE
    assert "ollama serve" in (avail_down.remediation or "")


def test_ollama_synthesize_uses_loopback_chat_endpoint_with_json_format() -> None:
    calls: list[tuple[str, dict[str, Any] | None]] = []

    def fake_opener(req: Request, timeout: float) -> _FakeHttpResponse:
        if req.full_url.endswith("/api/tags"):
            calls.append((req.full_url, None))
            return _FakeHttpResponse({"models": [{"name": "llama3.2:latest"}]})
        body = json.loads((req.data or b"").decode("utf-8"))
        calls.append((req.full_url, body))
        return _FakeHttpResponse({"message": {"role": "assistant", "content": _valid_draft_str()}})

    provider = OllamaProvider(
        ProviderConfig(provider_id=ProviderId.OLLAMA, base_url="http://localhost:11434"),
        http_opener=fake_opener,
    )
    resp = provider.synthesize(_sample_request())

    assert resp.provider_id is ProviderId.OLLAMA
    assert resp.model == "llama3.2:latest"
    assert resp.draft.completed_yesterday[0].text == "Ran offline Ollama synthesis"
    assert calls[-1][0] == "http://localhost:11434/api/chat"
    assert calls[-1][1] is not None
    assert calls[-1][1]["stream"] is False
    assert calls[-1][1]["format"] == "json"


def test_ollama_timeout_and_fail_fast_invalid_output() -> None:
    timeout_provider = OllamaProvider(
        ProviderConfig(provider_id=ProviderId.OLLAMA, model="llama3.2:latest", timeout_seconds=1.0),
        http_opener=lambda req, timeout: (_ for _ in ()).throw(TimeoutError("timed out")),
    )
    with pytest.raises(ProviderError) as exc_info:
        timeout_provider.synthesize(_sample_request())
    assert exc_info.value.code is ProviderErrorCode.TIMEOUT

    chat_calls = 0

    def bad_output_opener(req: Request, timeout: float) -> _FakeHttpResponse:
        nonlocal chat_calls
        chat_calls += 1
        return _FakeHttpResponse({"message": {"role": "assistant", "content": "invalid json"}})

    bad_provider = OllamaProvider(
        ProviderConfig(provider_id=ProviderId.OLLAMA, model="llama3.2:latest"),
        http_opener=bad_output_opener,
    )
    with pytest.raises(ProviderError) as exc_info2:
        bad_provider.synthesize(_sample_request())
    assert exc_info2.value.code is ProviderErrorCode.INVALID_OUTPUT
    assert chat_calls == 1
