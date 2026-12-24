# Data Model: Pluggable LLM Provider Adapters (`004-llm-provider-adapters`)

**Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

All models are Python `dataclasses` under `src/standup_ai/providers/models.py`, following the repository's existing style (`standup_ai.models`, `standup_ai.privacy.models`, `standup_ai.signals.models`).

## Enumerations

### `ProviderCategory` (`str, Enum`)
- `AGENT_CLI = "agent_cli"`
- `DIRECT_API = "direct_api"`
- `LOCAL_MODEL = "local_model"`

### `ProviderId` (`str, Enum`)
- `COPILOT_CLI = "copilot_cli"`
- `CLAUDE_CLI = "claude_cli"`
- `OPENAI = "openai"`
- `ANTHROPIC = "anthropic"`
- `GITHUB_MODELS = "github_models"`
- `OPENAI_COMPATIBLE = "openai_compatible"`
- `OLLAMA = "ollama"`

### `AvailabilityState` (`str, Enum`)
- `AVAILABLE = "available"`
- `UNAVAILABLE = "unavailable"` (binary not installed / not configured)
- `UNAUTHENTICATED = "unauthenticated"` (CLI installed or key missing/invalid)
- `UNREACHABLE = "unreachable"` (local Ollama server not running or network unreachable)

### `ProviderErrorCode` (`str, Enum`)
- `UNAVAILABLE = "unavailable"`
- `UNAUTHENTICATED = "unauthenticated"`
- `PRIVACY_VIOLATION = "privacy_violation"`
- `TIMEOUT = "timeout"`
- `RATE_LIMITED = "rate_limited"`
- `ENDPOINT_ERROR = "endpoint_error"`
- `INVALID_CONFIG = "invalid_config"`
- `INVALID_OUTPUT = "invalid_output"`
- `CREDENTIAL_STORE_ERROR = "credential_store_error"`

## Core Entities

### `CredentialReference` (frozen dataclass)
Opaque pointer to a secret in the OS credential store (never holds the secret value).
- `service: str` (default `"standup-from-ai-sessions"`)
- `account: str` (e.g., `"llm-api-key:openai"`)

### `ProviderConfig` (frozen dataclass)
Non-secret configuration for a selected provider (`FR-002`, `FR-008`, `FR-009`, `FR-012`).
- `provider_id: ProviderId`
- `model: str | None = None` (required for `direct_api` and `ollama`; optional override for `agent_cli`)
- `base_url: str | None = None` (optional override; for `ollama`, defaults to `"http://127.0.0.1:11434"` and MUST pass loopback validation)
- `timeout_seconds: float = 30.0` (must be `> 0`)
- `credential_ref: CredentialReference | None = None` (used only by `direct_api` providers; never stores raw key)
- `executable_path: str | None = None` (optional explicit binary path override for `agent_cli`)

**Validation Rules**:
- `timeout_seconds <= 0` → `INVALID_CONFIG`
- `provider_id == ProviderId.OLLAMA` and non-loopback `base_url` (`hostname not in {"127.0.0.1", "localhost", "::1"}`) → `INVALID_CONFIG` (`FR-012`)
- `provider_id == ProviderId.OPENAI_COMPATIBLE` and missing `base_url` → `INVALID_CONFIG`
- Never accepts or serializes a raw `api_key` field.

### `ProviderAvailability` (frozen dataclass)
Result of probing one provider during auto-detection (`FR-003`).
- `provider_id: ProviderId`
- `category: ProviderCategory`
- `state: AvailabilityState`
- `reason: str` (human-readable diagnostic)
- `remediation: str | None = None` (concrete next step if not `AVAILABLE`)
- `detected_models: tuple[str, ...] = ()` (populated for Ollama when reachable)
- `executable_path: str | None = None` (resolved binary path for local CLIs)

### `ProviderDetectionReport` (frozen dataclass)
Aggregate result of first-run / on-demand local provider detection (`FR-003`, Clarification Q3).
- `providers: tuple[ProviderAvailability, ...]`
- `recommended_provider: ProviderId | None`
- `requires_explicit_choice: bool` (`True` when ≥2 authenticated local agent CLIs are available, per Clarification Q3)
- `guidance: str` (human-readable summary for onboarding UI/CLI)

**Recommendation Rules (FR-003 + Clarification Q3)**:
1. Let `avail_clis` = all `AGENT_CLI` providers with `state == AVAILABLE`.
2. If `len(avail_clis) == 1`: `recommended_provider = avail_clis[0].provider_id`, `requires_explicit_choice = False`.
3. If `len(avail_clis) >= 2`: `recommended_provider = None`, `requires_explicit_choice = True` (user must explicitly choose).
4. Else if `OLLAMA` has `state == AVAILABLE`: `recommended_provider = ProviderId.OLLAMA`, `requires_explicit_choice = False`.
5. Else: `recommended_provider = None`, `requires_explicit_choice = True` (guide user to configure Direct API key or install a local CLI / Ollama).

### `RedactedWorkItem` (frozen dataclass)
Single compacted, redacted unit of work passed to synthesis.
- `summary: str`
- `workspace: str | None = None`
- `ticket_key: str | None = None`
- `evidence_category: str | None = None` (`applied_validated`, `applied_pending_review`, `proposed_research`, `prose_only`)
- `signals: tuple[str, ...] = ()`
- `timestamp_iso: str | None = None`

### `RedactedPayload` (frozen dataclass)
Privacy-attested payload boundary (`FR-004`).
- `items: tuple[RedactedWorkItem, ...]`
- `window_start_iso: str`
- `window_end_iso: str`
- `redacted: bool = True` (MUST be `True`; `False` is rejected with `PRIVACY_VIOLATION`)
- `source_session_count: int = 0`
- `omitted_session_count: int = 0`

### `SynthesisRequest` (frozen dataclass)
Vendor-agnostic request accepted by every provider adapter (`FR-001`, `FR-004`).
- `payload: RedactedPayload`
- `language: str = "en"` (ISO 639-1 code, e.g., `"en"`, `"es"`)
- `max_lines_per_block: int = 6` (Constitution Principle III)
- `custom_instructions: str | None = None` (optional user template notes; also scanned/masked for residual secrets)

### `DraftItem` (frozen dataclass)
Structured standup bullet within blocks 1–3.
- `text: str`
- `ticket_key: str | None = None`
- `inferred: bool = False`

### `AiNoteItem` (frozen dataclass)
Structured standup bullet within block 4 (`AI-specific note`, Constitution Principle III).
- `text: str`
- `evidence_category: str` (one of `applied_validated`, `applied_pending_review`, `proposed_research`, `prose_only`)
- `ticket_key: str | None = None`
- `inferred: bool = False`

### `StandupSynthesisDraft` (frozen dataclass)
Validated structured output shared across all providers (`FR-006`).
- `completed_yesterday: tuple[DraftItem, ...]`
- `planned_today: tuple[DraftItem, ...]`
- `blockers_approvals_decisions: tuple[DraftItem, ...]`
- `ai_specific_notes: tuple[AiNoteItem, ...]`

### `SynthesisResponse` (frozen dataclass)
Envelope returned by every provider adapter (`FR-001`, `FR-010`).
- `draft: StandupSynthesisDraft`
- `provider_id: ProviderId`
- `model: str | None`
- `elapsed_ms: int`
- `within_budget: bool` (`elapsed_ms <= 30_000`)
- `residual_secrets_masked: int = 0` (count of residual secret/password patterns masked with `****` at the provider boundary)

### `ProviderError` (Exception)
Structured, secret-safe failure raised by all adapters (`FR-009`).
- `code: ProviderErrorCode`
- `provider_id: ProviderId`
- `message: str` (sanitized; never contains secrets)
- `remediation: str` (concrete user-facing fix)
- `elapsed_ms: int | None = None`
