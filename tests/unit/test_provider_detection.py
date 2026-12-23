"""Unit tests for provider auto-detection rules and provider factory."""

import io
import json
from typing import Any
from urllib.error import URLError

from standup_ai.providers.credentials import InMemoryCredentialStore
from standup_ai.providers.detection import detect_providers
from standup_ai.providers.factory import create_provider
from standup_ai.providers.models import (
    AvailabilityState,
    CredentialReference,
    ProviderConfig,
    ProviderId,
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


def _ollama_down(req: Any, timeout: float) -> Any:
    raise URLError("connection refused")


def _ollama_up(req: Any, timeout: float) -> Any:
    return _FakeHttpResponse({"models": [{"name": "llama3.2:latest"}]})


def test_detect_single_authenticated_cli_recommends_it() -> None:
    report = detect_providers(
        credential_store=InMemoryCredentialStore(),
        resolver=lambda name, explicit: "copilot" if name == "copilot" else None,
        runner=lambda args, stdin, timeout, cwd: SubprocessResult(0, "1.0.129", "", 20),
        http_opener=_ollama_down,
    )
    assert report.recommended_provider is ProviderId.COPILOT_CLI
    assert report.requires_explicit_choice is False


def test_detect_multiple_authenticated_clis_requires_explicit_choice() -> None:
    report = detect_providers(
        credential_store=InMemoryCredentialStore(),
        resolver=lambda name, explicit: name,
        runner=lambda args, stdin, timeout, cwd: SubprocessResult(0, "ok", "", 20),
        http_opener=_ollama_up,
    )
    assert report.recommended_provider is None
    assert report.requires_explicit_choice is True
    assert "copilot_cli" in report.guidance and "claude_cli" in report.guidance


def test_detect_zero_clis_with_reachable_ollama_recommends_ollama() -> None:
    report = detect_providers(
        credential_store=InMemoryCredentialStore(),
        resolver=lambda name, explicit: None,
        http_opener=_ollama_up,
    )
    assert report.recommended_provider is ProviderId.OLLAMA
    assert report.requires_explicit_choice is False
    ollama_status = next(p for p in report.providers if p.provider_id is ProviderId.OLLAMA)
    assert ollama_status.state is AvailabilityState.AVAILABLE
    assert ollama_status.detected_models == ("llama3.2:latest",)


def test_detect_none_available_returns_setup_guidance() -> None:
    report = detect_providers(
        credential_store=InMemoryCredentialStore(),
        resolver=lambda name, explicit: None,
        http_opener=_ollama_down,
    )
    assert report.recommended_provider is None
    assert report.requires_explicit_choice is False
    assert "copilot login" in report.guidance
    assert "ollama serve" in report.guidance


def test_detect_falls_back_to_configured_direct_api_when_local_unavailable() -> None:
    store = InMemoryCredentialStore()
    store.set_secret(CredentialReference.for_provider(ProviderId.OPENAI), "sk-synthetic-123456")
    report = detect_providers(
        credential_store=store,
        resolver=lambda name, explicit: None,
        http_opener=_ollama_down,
    )
    assert report.recommended_provider is ProviderId.OPENAI
    assert report.requires_explicit_choice is False


def test_factory_creates_all_seven_providers() -> None:
    store = InMemoryCredentialStore()
    configs = [
        ProviderConfig(provider_id=ProviderId.COPILOT_CLI),
        ProviderConfig(provider_id=ProviderId.CLAUDE_CLI),
        ProviderConfig(provider_id=ProviderId.OPENAI),
        ProviderConfig(provider_id=ProviderId.ANTHROPIC),
        ProviderConfig(provider_id=ProviderId.GITHUB_MODELS),
        ProviderConfig(provider_id=ProviderId.OPENAI_COMPATIBLE, base_url="https://api.local.example/v1"),
        ProviderConfig(provider_id=ProviderId.OLLAMA),
    ]
    for cfg in configs:
        provider = create_provider(cfg, credential_store=store)
        assert provider.provider_id is cfg.provider_id
        assert provider.category is cfg.category
