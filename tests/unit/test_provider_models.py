"""Unit tests for LLM provider models, validation rules, and provider config persistence."""

import json
from pathlib import Path
import pytest

from standup_ai.config import load_provider_config, save_provider_config
from standup_ai.models import WarningCode
from standup_ai.providers.models import (
    AiNoteItem,
    CredentialReference,
    DraftItem,
    ProviderCategory,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedWorkItem,
    StandupSynthesisDraft,
    SynthesisResponse,
    validate_ollama_loopback_url,
)


def test_provider_config_defaults_and_categories() -> None:
    cfg = ProviderConfig(provider_id=ProviderId.OPENAI)
    assert cfg.category is ProviderCategory.DIRECT_API
    assert cfg.credential_ref == CredentialReference.for_provider(ProviderId.OPENAI)
    assert cfg.timeout_seconds == 30.0


def test_provider_config_rejects_non_positive_timeout() -> None:
    with pytest.raises(ProviderError) as exc_info:
        ProviderConfig(provider_id=ProviderId.COPILOT_CLI, timeout_seconds=0)
    assert exc_info.value.code is ProviderErrorCode.INVALID_CONFIG

    with pytest.raises(ProviderError) as exc_info_bool:
        ProviderConfig(provider_id=ProviderId.COPILOT_CLI, timeout_seconds=True)  # type: ignore[arg-type]
    assert exc_info_bool.value.code is ProviderErrorCode.INVALID_CONFIG


def test_provider_config_openai_compatible_requires_base_url() -> None:
    with pytest.raises(ProviderError) as exc_info:
        ProviderConfig(provider_id=ProviderId.OPENAI_COMPATIBLE)
    assert exc_info.value.code is ProviderErrorCode.INVALID_CONFIG

    valid = ProviderConfig(
        provider_id=ProviderId.OPENAI_COMPATIBLE,
        base_url="https://llm.internal.example/v1/",
    )
    assert valid.base_url == "https://llm.internal.example/v1"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://[::1]:11434",
        "https://localhost:8443/",
    ],
)
def test_ollama_loopback_urls_accepted(url: str) -> None:
    cfg = ProviderConfig(provider_id=ProviderId.OLLAMA, base_url=url)
    assert cfg.base_url == url.rstrip("/")


@pytest.mark.parametrize(
    "url",
    [
        "http://192.168.1.50:11434",
        "http://10.0.0.5:11434",
        "https://ollama.example.com",
        "http://0.0.0.0:11434",
        "ftp://127.0.0.1:11434",
    ],
)
def test_ollama_non_loopback_urls_rejected(url: str) -> None:
    with pytest.raises(ProviderError) as exc_info:
        validate_ollama_loopback_url(url)
    assert exc_info.value.code is ProviderErrorCode.INVALID_CONFIG


def test_synthesis_response_within_budget_boundary() -> None:
    draft = StandupSynthesisDraft(
        completed_yesterday=(DraftItem(text="Finished PR"),),
        planned_today=(),
        blockers_approvals_decisions=(),
        ai_specific_notes=(AiNoteItem(text="Applied patch", evidence_category="applied_validated"),),
    )
    ok = SynthesisResponse.build(
        draft=draft, provider_id=ProviderId.COPILOT_CLI, model=None, elapsed_ms=30_000
    )
    slow = SynthesisResponse.build(
        draft=draft, provider_id=ProviderId.COPILOT_CLI, model=None, elapsed_ms=30_001
    )
    assert ok.within_budget is True
    assert slow.within_budget is False


def test_evidence_category_validation() -> None:
    with pytest.raises(ValueError):
        RedactedWorkItem(summary="Test", evidence_category="not_a_real_category")
    with pytest.raises(ValueError):
        AiNoteItem(text="Test", evidence_category="invalid")


def test_save_and_load_provider_config_roundtrip_and_secret_rejection(tmp_path: Path) -> None:
    config_file = tmp_path / "provider.json"
    cfg = ProviderConfig(
        provider_id=ProviderId.OPENAI,
        model="gpt-4o-mini",
        timeout_seconds=25.0,
    )
    save_provider_config(cfg, config_file)
    loaded, warnings = load_provider_config(config_file)
    assert warnings == ()
    assert loaded == cfg

    # Verify plain-text secret keys or values in JSON are rejected on load
    bad_file = tmp_path / "bad_provider.json"
    bad_file.write_text(
        json.dumps({"provider_id": "openai", "api_key": "sk-proj-1234567890abcdef1234567890"}),
        encoding="utf-8",
    )
    rejected, rej_warnings = load_provider_config(bad_file)
    assert rejected is None
    assert len(rej_warnings) == 1
    assert rej_warnings[0].code is WarningCode.SECRET_REJECTED_IN_CONFIG
