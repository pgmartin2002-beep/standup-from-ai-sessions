"""Core data models, enums, and structured errors for LLM provider adapters."""

from dataclasses import dataclass
from enum import Enum
from urllib.parse import urlparse

from standup_ai.providers.constants import (
    ALLOWED_OLLAMA_HOSTS,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_TIMEOUT_SECONDS,
    GENERATION_BUDGET_MS,
    KEYRING_ACCOUNT_PREFIX,
    KEYRING_SERVICE_NAME,
    VALID_EVIDENCE_CATEGORIES,
)


class ProviderCategory(str, Enum):
    AGENT_CLI = "agent_cli"
    DIRECT_API = "direct_api"
    LOCAL_MODEL = "local_model"
    DEMO = "demo"


class ProviderId(str, Enum):
    COPILOT_CLI = "copilot_cli"
    CLAUDE_CLI = "claude_cli"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GITHUB_MODELS = "github_models"
    OPENAI_COMPATIBLE = "openai_compatible"
    OLLAMA = "ollama"
    DEMO_MOCK = "demo_mock"


class AvailabilityState(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNAUTHENTICATED = "unauthenticated"
    UNREACHABLE = "unreachable"


class ProviderErrorCode(str, Enum):
    UNAVAILABLE = "unavailable"
    UNAUTHENTICATED = "unauthenticated"
    PRIVACY_VIOLATION = "privacy_violation"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    ENDPOINT_ERROR = "endpoint_error"
    INVALID_CONFIG = "invalid_config"
    INVALID_OUTPUT = "invalid_output"
    CREDENTIAL_STORE_ERROR = "credential_store_error"


PROVIDER_CATEGORIES: dict[ProviderId, ProviderCategory] = {
    ProviderId.COPILOT_CLI: ProviderCategory.AGENT_CLI,
    ProviderId.CLAUDE_CLI: ProviderCategory.AGENT_CLI,
    ProviderId.OPENAI: ProviderCategory.DIRECT_API,
    ProviderId.ANTHROPIC: ProviderCategory.DIRECT_API,
    ProviderId.GITHUB_MODELS: ProviderCategory.DIRECT_API,
    ProviderId.OPENAI_COMPATIBLE: ProviderCategory.DIRECT_API,
    ProviderId.OLLAMA: ProviderCategory.LOCAL_MODEL,
    ProviderId.DEMO_MOCK: ProviderCategory.DEMO,
}


class ProviderError(Exception):
    """Structured, secret-safe error raised by all LLM provider adapters."""

    def __init__(
        self,
        code: ProviderErrorCode,
        provider_id: ProviderId,
        message: str,
        remediation: str,
        *,
        elapsed_ms: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.provider_id = provider_id
        self.message = message
        self.remediation = remediation
        self.elapsed_ms = elapsed_ms


def validate_ollama_loopback_url(base_url: str) -> str:
    """Validate that an Ollama endpoint strictly targets a loopback address."""
    parsed = urlparse(base_url.strip())
    hostname = (parsed.hostname or "").casefold()
    if parsed.scheme not in {"http", "https"} or hostname not in ALLOWED_OLLAMA_HOSTS:
        raise ProviderError(
            code=ProviderErrorCode.INVALID_CONFIG,
            provider_id=ProviderId.OLLAMA,
            message=(
                f"Ollama base_url '{base_url}' is not a local loopback address. "
                "Only 127.0.0.1, localhost, or ::1 are permitted to guarantee zero external egress."
            ),
            remediation=(
                f"Use a loopback URL such as {DEFAULT_OLLAMA_BASE_URL}, or use the "
                "openai_compatible direct API provider for remote self-hosted servers."
            ),
        )
    return base_url.strip().rstrip("/")


@dataclass(frozen=True)
class CredentialReference:
    service: str = KEYRING_SERVICE_NAME
    account: str = ""

    def __post_init__(self) -> None:
        if not self.service or not self.service.strip():
            raise ValueError("CredentialReference.service must be non-empty")
        if not self.account or not self.account.strip():
            raise ValueError("CredentialReference.account must be non-empty")

    @classmethod
    def for_provider(cls, provider_id: ProviderId) -> "CredentialReference":
        return cls(
            service=KEYRING_SERVICE_NAME,
            account=f"{KEYRING_ACCOUNT_PREFIX}{provider_id.value}",
        )


@dataclass(frozen=True)
class ProviderConfig:
    provider_id: ProviderId
    model: str | None = None
    base_url: str | None = None
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    credential_ref: CredentialReference | None = None
    executable_path: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.provider_id, ProviderId):
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=ProviderId.COPILOT_CLI,
                message="provider_id must be a ProviderId enum value.",
                remediation="Select a supported provider identifier.",
            )
        if isinstance(self.timeout_seconds, bool) or self.timeout_seconds <= 0:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=self.provider_id,
                message="timeout_seconds must be a positive number.",
                remediation="Configure timeout_seconds > 0 (default is 30 seconds).",
            )
        if self.provider_id is ProviderId.OLLAMA:
            effective_url = self.base_url or DEFAULT_OLLAMA_BASE_URL
            normalized = validate_ollama_loopback_url(effective_url)
            object.__setattr__(self, "base_url", normalized)
        elif self.provider_id is ProviderId.OPENAI_COMPATIBLE:
            if not self.base_url or not self.base_url.strip():
                raise ProviderError(
                    code=ProviderErrorCode.INVALID_CONFIG,
                    provider_id=self.provider_id,
                    message="openai_compatible provider requires a base_url.",
                    remediation="Provide the base_url of your OpenAI-compatible API endpoint.",
                )
            parsed = urlparse(self.base_url.strip())
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ProviderError(
                    code=ProviderErrorCode.INVALID_CONFIG,
                    provider_id=self.provider_id,
                    message=f"Invalid base_url '{self.base_url}'.",
                    remediation="Provide a valid http:// or https:// URL.",
                )
            object.__setattr__(self, "base_url", self.base_url.strip().rstrip("/"))
        elif self.base_url is not None:
            parsed = urlparse(self.base_url.strip())
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ProviderError(
                    code=ProviderErrorCode.INVALID_CONFIG,
                    provider_id=self.provider_id,
                    message=f"Invalid base_url '{self.base_url}'.",
                    remediation="Provide a valid http:// or https:// URL.",
                )
            object.__setattr__(self, "base_url", self.base_url.strip().rstrip("/"))

        if PROVIDER_CATEGORIES[self.provider_id] is ProviderCategory.DIRECT_API:
            if self.credential_ref is None:
                object.__setattr__(
                    self,
                    "credential_ref",
                    CredentialReference.for_provider(self.provider_id),
                )

    @property
    def category(self) -> ProviderCategory:
        return PROVIDER_CATEGORIES[self.provider_id]


@dataclass(frozen=True)
class ProviderAvailability:
    provider_id: ProviderId
    category: ProviderCategory
    state: AvailabilityState
    reason: str
    remediation: str | None = None
    detected_models: tuple[str, ...] = ()
    executable_path: str | None = None


@dataclass(frozen=True)
class ProviderDetectionReport:
    providers: tuple[ProviderAvailability, ...]
    recommended_provider: ProviderId | None
    requires_explicit_choice: bool
    guidance: str


@dataclass(frozen=True)
class RedactedWorkItem:
    summary: str
    workspace: str | None = None
    ticket_key: str | None = None
    evidence_category: str | None = None
    signals: tuple[str, ...] = ()
    timestamp_iso: str | None = None

    def __post_init__(self) -> None:
        if self.evidence_category is not None and self.evidence_category not in VALID_EVIDENCE_CATEGORIES:
            raise ValueError(
                f"evidence_category must be one of {sorted(VALID_EVIDENCE_CATEGORIES)}"
            )


@dataclass(frozen=True)
class RedactedPayload:
    items: tuple[RedactedWorkItem, ...]
    window_start_iso: str
    window_end_iso: str
    redacted: bool = True
    source_session_count: int = 0
    omitted_session_count: int = 0


@dataclass(frozen=True)
class SynthesisRequest:
    payload: RedactedPayload
    language: str = "en"
    max_lines_per_block: int = 6
    custom_instructions: str | None = None

    def __post_init__(self) -> None:
        if not self.language or not self.language.strip():
            raise ValueError("language must be non-empty")
        if isinstance(self.max_lines_per_block, bool) or self.max_lines_per_block < 1:
            raise ValueError("max_lines_per_block must be an integer >= 1")


@dataclass(frozen=True)
class DraftItem:
    text: str
    ticket_key: str | None = None
    inferred: bool = False


@dataclass(frozen=True)
class AiNoteItem:
    text: str
    evidence_category: str
    ticket_key: str | None = None
    inferred: bool = False

    def __post_init__(self) -> None:
        if self.evidence_category not in VALID_EVIDENCE_CATEGORIES:
            raise ValueError(
                f"evidence_category must be one of {sorted(VALID_EVIDENCE_CATEGORIES)}"
            )


@dataclass(frozen=True)
class StandupSynthesisDraft:
    completed_yesterday: tuple[DraftItem, ...]
    planned_today: tuple[DraftItem, ...]
    blockers_approvals_decisions: tuple[DraftItem, ...]
    ai_specific_notes: tuple[AiNoteItem, ...]


@dataclass(frozen=True)
class SynthesisResponse:
    draft: StandupSynthesisDraft
    provider_id: ProviderId
    model: str | None
    elapsed_ms: int
    within_budget: bool
    residual_secrets_masked: int = 0

    @classmethod
    def build(
        cls,
        *,
        draft: StandupSynthesisDraft,
        provider_id: ProviderId,
        model: str | None,
        elapsed_ms: int,
        residual_secrets_masked: int = 0,
    ) -> "SynthesisResponse":
        return cls(
            draft=draft,
            provider_id=provider_id,
            model=model,
            elapsed_ms=elapsed_ms,
            within_budget=elapsed_ms <= GENERATION_BUDGET_MS,
            residual_secrets_masked=residual_secrets_masked,
        )
