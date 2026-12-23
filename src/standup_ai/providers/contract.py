"""Shared protocols for LLM provider adapters and OS credential storage."""

from typing import Protocol

from standup_ai.providers.models import (
    CredentialReference,
    ProviderAvailability,
    ProviderCategory,
    ProviderId,
    SynthesisRequest,
    SynthesisResponse,
)


class LLMProvider(Protocol):
    """Vendor-agnostic contract implemented by all LLM provider adapters."""

    @property
    def provider_id(self) -> ProviderId: ...

    @property
    def category(self) -> ProviderCategory: ...

    def probe(self) -> ProviderAvailability: ...

    def synthesize(self, request: SynthesisRequest) -> SynthesisResponse: ...


class CredentialStore(Protocol):
    """Abstraction over native OS credential storage for API keys."""

    def get_secret(self, ref: CredentialReference) -> str | None: ...

    def set_secret(self, ref: CredentialReference, value: str) -> None: ...

    def delete_secret(self, ref: CredentialReference) -> None: ...
