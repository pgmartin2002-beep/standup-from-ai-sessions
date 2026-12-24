"""Provider factory for instantiating any supported LLMProvider adapter from ProviderConfig."""

from collections.abc import Callable
from typing import Any

from standup_ai.providers.agent_cli import ClaudeCliProvider, CopilotCliProvider
from standup_ai.providers.contract import CredentialStore, LLMProvider
from standup_ai.providers.direct_api import (
    AnthropicProvider,
    OpenAiCompatibleProvider,
)
from standup_ai.providers.models import (
    ProviderCategory,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
)
from standup_ai.providers.ollama import OllamaProvider
from standup_ai.providers.subprocess_runner import CommandRunner


def create_provider(
    config: ProviderConfig,
    *,
    credential_store: CredentialStore | None = None,
    runner: CommandRunner | None = None,
    resolver: Callable[[str, str | None], str | None] | None = None,
    http_opener: Callable[[Any, float], Any] | None = None,
) -> LLMProvider:
    """Instantiate the concrete LLMProvider adapter matching config.provider_id."""
    if not isinstance(config, ProviderConfig):
        raise ProviderError(
            code=ProviderErrorCode.INVALID_CONFIG,
            provider_id=ProviderId.COPILOT_CLI,
            message="create_provider requires a ProviderConfig instance.",
            remediation="Pass a validated ProviderConfig object.",
        )

    if config.provider_id is ProviderId.DEMO_MOCK:
        from standup_ai.demo.provider import DemoOfflineProvider

        return DemoOfflineProvider()
    if config.provider_id is ProviderId.COPILOT_CLI:
        return CopilotCliProvider(config, runner=runner, resolver=resolver)
    if config.provider_id is ProviderId.CLAUDE_CLI:
        return ClaudeCliProvider(config, runner=runner, resolver=resolver)
    if config.provider_id is ProviderId.OLLAMA:
        return OllamaProvider(config, http_opener=http_opener)
    if config.provider_id is ProviderId.ANTHROPIC:
        return AnthropicProvider(
            config,
            credential_store=credential_store,
            http_opener=http_opener,
        )
    if config.category is ProviderCategory.DIRECT_API:
        return OpenAiCompatibleProvider(
            config,
            credential_store=credential_store,
            http_opener=http_opener,
        )

    raise ProviderError(
        code=ProviderErrorCode.INVALID_CONFIG,
        provider_id=config.provider_id,
        message=f"Unsupported provider_id '{config.provider_id}'.",
        remediation="Select one of the supported providers.",
    )
