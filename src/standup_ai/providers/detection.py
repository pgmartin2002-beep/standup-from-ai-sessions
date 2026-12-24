"""Auto-detection and recommendation logic across local agent CLIs, Ollama, and direct API providers."""

from collections.abc import Callable
from typing import Any

from standup_ai.providers.agent_cli import ClaudeCliProvider, CopilotCliProvider
from standup_ai.providers.constants import DEFAULT_OLLAMA_BASE_URL, DEFAULT_PROBE_TIMEOUT_SECONDS
from standup_ai.providers.contract import CredentialStore
from standup_ai.providers.direct_api import DirectApiProvider
from standup_ai.providers.models import (
    AvailabilityState,
    ProviderAvailability,
    ProviderCategory,
    ProviderConfig,
    ProviderDetectionReport,
    ProviderId,
)
from standup_ai.providers.ollama import OllamaProvider
from standup_ai.providers.subprocess_runner import CommandRunner


def detect_providers(
    *,
    credential_store: CredentialStore | None = None,
    runner: CommandRunner | None = None,
    resolver: Callable[[str, str | None], str | None] | None = None,
    http_opener: Callable[[Any, float], Any] | None = None,
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL,
    probe_timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS,
    include_direct_api: bool = True,
) -> ProviderDetectionReport:
    """Probe available providers and compute a deterministic, non-ambiguous recommendation."""
    availabilities: list[ProviderAvailability] = []

    copilot = CopilotCliProvider(
        ProviderConfig(provider_id=ProviderId.COPILOT_CLI),
        runner=runner,
        resolver=resolver,
        probe_timeout_seconds=probe_timeout_seconds,
    )
    claude = ClaudeCliProvider(
        ProviderConfig(provider_id=ProviderId.CLAUDE_CLI),
        runner=runner,
        resolver=resolver,
        probe_timeout_seconds=probe_timeout_seconds,
    )
    ollama = OllamaProvider(
        ProviderConfig(provider_id=ProviderId.OLLAMA, base_url=ollama_base_url),
        http_opener=http_opener,
        probe_timeout_seconds=probe_timeout_seconds,
    )

    availabilities.append(copilot.probe())
    availabilities.append(claude.probe())
    availabilities.append(ollama.probe())

    if include_direct_api:
        for pid in (ProviderId.OPENAI, ProviderId.ANTHROPIC, ProviderId.GITHUB_MODELS):
            provider = DirectApiProvider(
                ProviderConfig(provider_id=pid),
                credential_store=credential_store,
                http_opener=http_opener,
            )
            availabilities.append(provider.probe())

    available_clis = [
        item.provider_id
        for item in availabilities
        if item.category is ProviderCategory.AGENT_CLI and item.state is AvailabilityState.AVAILABLE
    ]
    ollama_available = any(
        item.provider_id is ProviderId.OLLAMA and item.state is AvailabilityState.AVAILABLE
        for item in availabilities
    )
    available_direct = [
        item.provider_id
        for item in availabilities
        if item.category is ProviderCategory.DIRECT_API and item.state is AvailabilityState.AVAILABLE
    ]

    # Clarification Q3: if >= 2 authenticated local agent CLIs are available, require explicit user choice.
    if len(available_clis) >= 2:
        names = ", ".join(pid.value for pid in available_clis)
        return ProviderDetectionReport(
            providers=tuple(availabilities),
            recommended_provider=None,
            requires_explicit_choice=True,
            guidance=(
                f"Multiple authenticated local agent CLIs detected ({names}). "
                "Please explicitly select which provider to use."
            ),
        )

    if len(available_clis) == 1:
        chosen = available_clis[0]
        return ProviderDetectionReport(
            providers=tuple(availabilities),
            recommended_provider=chosen,
            requires_explicit_choice=False,
            guidance=f"Recommended provider: {chosen.value} (authenticated local agent CLI, no extra API key required).",
        )

    if ollama_available:
        return ProviderDetectionReport(
            providers=tuple(availabilities),
            recommended_provider=ProviderId.OLLAMA,
            requires_explicit_choice=False,
            guidance="Recommended provider: ollama (local loopback daemon reachable, zero external egress).",
        )

    if len(available_direct) == 1:
        chosen = available_direct[0]
        return ProviderDetectionReport(
            providers=tuple(availabilities),
            recommended_provider=chosen,
            requires_explicit_choice=False,
            guidance=f"Recommended provider: {chosen.value} (API key configured in OS credential store).",
        )

    if len(available_direct) > 1:
        names = ", ".join(pid.value for pid in available_direct)
        return ProviderDetectionReport(
            providers=tuple(availabilities),
            recommended_provider=None,
            requires_explicit_choice=True,
            guidance=(
                f"Multiple direct API providers have stored keys ({names}). "
                "Please explicitly select which provider to use."
            ),
        )

    return ProviderDetectionReport(
        providers=tuple(availabilities),
        recommended_provider=None,
        requires_explicit_choice=False,
        guidance=(
            "No ready LLM provider was detected. Sign in to GitHub Copilot CLI (`copilot login`) or "
            "Claude Code CLI (`claude login`), start Ollama locally (`ollama serve`), or store an API key "
            "in your OS credential store."
        ),
    )


detect_local_providers = detect_providers
