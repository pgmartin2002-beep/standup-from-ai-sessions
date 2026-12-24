"""Direct API LLM provider adapters (OpenAI, Anthropic, GitHub Models, OpenAI-compatible)."""

from collections.abc import Callable
import json
import socket
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from standup_ai.providers.constants import (
    DEFAULT_ANTHROPIC_BASE_URL,
    DEFAULT_GITHUB_MODELS_BASE_URL,
    DEFAULT_OPENAI_BASE_URL,
)
from standup_ai.providers.contract import CredentialStore
from standup_ai.providers.credentials import OsKeyringCredentialStore
from standup_ai.providers.guardrails import (
    sanitize_error_text,
    validate_and_prepare_prompt,
    validate_synthesis_output,
)
from standup_ai.providers.models import (
    AvailabilityState,
    CredentialReference,
    ProviderAvailability,
    ProviderCategory,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    SynthesisRequest,
    SynthesisResponse,
)

HttpOpener = Callable[[Request, float], Any]

_DEFAULT_BASE_URLS: dict[ProviderId, str] = {
    ProviderId.OPENAI: DEFAULT_OPENAI_BASE_URL,
    ProviderId.ANTHROPIC: DEFAULT_ANTHROPIC_BASE_URL,
    ProviderId.GITHUB_MODELS: DEFAULT_GITHUB_MODELS_BASE_URL,
}

_DEFAULT_MODELS: dict[ProviderId, str] = {
    ProviderId.OPENAI: "gpt-4o-mini",
    ProviderId.ANTHROPIC: "claude-3-5-haiku-latest",
    ProviderId.GITHUB_MODELS: "gpt-4o-mini",
    ProviderId.OPENAI_COMPATIBLE: "gpt-4o-mini",
}


def _default_http_opener(request: Request, timeout: float) -> Any:
    return urlopen(request, timeout=timeout)


class DirectApiProvider:
    """Adapter for OpenAI, Anthropic, GitHub Models, and OpenAI-compatible HTTPS endpoints."""

    def __init__(
        self,
        config: ProviderConfig,
        *,
        credential_store: CredentialStore | None = None,
        http_opener: HttpOpener | None = None,
    ) -> None:
        if config.category is not ProviderCategory.DIRECT_API:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=config.provider_id,
                message=f"DirectApiProvider cannot handle provider_id '{config.provider_id.value}'.",
                remediation="Use create_provider(config) to instantiate the matching provider.",
            )
        self._config = config
        self._credential_store: CredentialStore = credential_store or OsKeyringCredentialStore()
        self._http_opener: HttpOpener = http_opener or _default_http_opener

    @property
    def provider_id(self) -> ProviderId:
        return self._config.provider_id

    @property
    def category(self) -> ProviderCategory:
        return ProviderCategory.DIRECT_API

    @property
    def base_url(self) -> str:
        if self._config.base_url:
            return self._config.base_url.rstrip("/")
        return _DEFAULT_BASE_URLS[self.provider_id]

    @property
    def model(self) -> str:
        return self._config.model or _DEFAULT_MODELS[self.provider_id]

    def _credential_ref(self) -> CredentialReference:
        return self._config.credential_ref or CredentialReference.for_provider(self.provider_id)

    def probe(self) -> ProviderAvailability:
        ref = self._credential_ref()
        try:
            secret = self._credential_store.get_secret(ref)
        except ProviderError as exc:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNAVAILABLE,
                reason=exc.message,
                remediation=exc.remediation,
            )
        if not secret:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNAUTHENTICATED,
                reason=f"No API key is stored in the OS credential store for '{self.provider_id.value}'.",
                remediation=(
                    f"Store an API key for '{self.provider_id.value}' in the OS credential store "
                    "or select a local agent CLI / Ollama provider."
                ),
            )
        return ProviderAvailability(
            provider_id=self.provider_id,
            category=self.category,
            state=AvailabilityState.AVAILABLE,
            reason=f"API key is configured in the OS credential store for '{self.provider_id.value}'.",
            detected_models=(self.model,),
        )

    def _build_request(self, api_key: str, system_prompt: str, user_prompt: str) -> Request:
        if self.provider_id is ProviderId.ANTHROPIC:
            url = f"{self.base_url}/messages"
            body = json.dumps(
                {
                    "model": self.model,
                    "max_tokens": 2048,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                }
            ).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            }
            return Request(url, data=body, headers=headers, method="POST")

        url = f"{self.base_url}/chat/completions"
        body = json.dumps(
            {
                "model": self.model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        return Request(url, data=body, headers=headers, method="POST")

    def _extract_content(self, response_body: str, elapsed_ms: int) -> str:
        try:
            data = json.loads(response_body)
        except json.JSONDecodeError as exc:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_OUTPUT,
                provider_id=self.provider_id,
                message=f"Direct API returned non-JSON envelope: {exc.msg}.",
                remediation="Verify the endpoint base_url and model configuration.",
                elapsed_ms=elapsed_ms,
            ) from exc

        if self.provider_id is ProviderId.ANTHROPIC:
            content = data.get("content")
            if isinstance(content, list) and content:
                texts = [
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and isinstance(block.get("text"), str)
                ]
                joined = "\n".join(t for t in texts if t)
                if joined.strip():
                    return joined
            raise ProviderError(
                code=ProviderErrorCode.INVALID_OUTPUT,
                provider_id=self.provider_id,
                message="Anthropic API response did not contain any text content blocks.",
                remediation="Retry generation or verify the selected Anthropic model.",
                elapsed_ms=elapsed_ms,
            )

        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                message = first.get("message")
                if isinstance(message, dict) and isinstance(message.get("content"), str):
                    return message["content"]
        raise ProviderError(
            code=ProviderErrorCode.INVALID_OUTPUT,
            provider_id=self.provider_id,
            message="Chat completions API response did not contain choices[0].message.content.",
            remediation="Verify the endpoint supports OpenAI chat completions format.",
            elapsed_ms=elapsed_ms,
        )

    def synthesize(self, request: SynthesisRequest) -> SynthesisResponse:
        prepared = validate_and_prepare_prompt(
            request,
            self.provider_id,
            include_self_exclusion_marker=False,
        )
        ref = self._credential_ref()
        api_key = self._credential_store.get_secret(ref)
        if not api_key:
            raise ProviderError(
                code=ProviderErrorCode.UNAUTHENTICATED,
                provider_id=self.provider_id,
                message=f"No API key found in the OS credential store for '{self.provider_id.value}'.",
                remediation=f"Save a valid API key for '{self.provider_id.value}' in the OS credential store and retry.",
            )

        http_req = self._build_request(api_key, prepared.system_prompt, prepared.user_prompt)
        started = time.monotonic()
        try:
            with self._http_opener(http_req, self._config.timeout_seconds) as resp:
                raw_bytes = resp.read()
                response_text = (
                    raw_bytes.decode("utf-8", errors="replace")
                    if isinstance(raw_bytes, (bytes, bytearray))
                    else str(raw_bytes)
                )
        except HTTPError as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            status = getattr(exc, "code", 0)
            err_body = ""
            try:
                raw_err = exc.read()
                if isinstance(raw_err, (bytes, bytearray)):
                    err_body = raw_err.decode("utf-8", errors="replace")
            except Exception:
                pass
            safe_detail = sanitize_error_text(err_body or str(exc), extra_secrets=(api_key,))[:240]
            if status in (401, 403):
                raise ProviderError(
                    code=ProviderErrorCode.UNAUTHENTICATED,
                    provider_id=self.provider_id,
                    message=f"Direct API authentication failed (HTTP {status}).",
                    remediation=f"Update your API key for '{self.provider_id.value}' in the OS credential store.",
                    elapsed_ms=elapsed_ms,
                ) from exc
            if status == 429:
                raise ProviderError(
                    code=ProviderErrorCode.RATE_LIMITED,
                    provider_id=self.provider_id,
                    message=f"Direct API rate limit exceeded (HTTP 429): {safe_detail or 'rate limited'}.",
                    remediation="Wait briefly and retry, or switch to a local agent CLI or Ollama provider.",
                    elapsed_ms=elapsed_ms,
                ) from exc
            raise ProviderError(
                code=ProviderErrorCode.ENDPOINT_ERROR,
                provider_id=self.provider_id,
                message=f"Direct API request failed (HTTP {status}): {safe_detail or 'endpoint error'}.",
                remediation="Verify your endpoint URL, model name, and service status.",
                elapsed_ms=elapsed_ms,
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            raise ProviderError(
                code=ProviderErrorCode.TIMEOUT,
                provider_id=self.provider_id,
                message=f"Direct API request timed out after {self._config.timeout_seconds:.1f}s.",
                remediation="Retry with a smaller time window or increase timeout_seconds.",
                elapsed_ms=elapsed_ms,
            ) from exc
        except URLError as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderError(
                    code=ProviderErrorCode.TIMEOUT,
                    provider_id=self.provider_id,
                    message=f"Direct API request timed out after {self._config.timeout_seconds:.1f}s.",
                    remediation="Retry with a smaller time window or increase timeout_seconds.",
                    elapsed_ms=elapsed_ms,
                ) from exc
            safe_reason = sanitize_error_text(str(exc.reason), extra_secrets=(api_key,))[:200]
            raise ProviderError(
                code=ProviderErrorCode.ENDPOINT_ERROR,
                provider_id=self.provider_id,
                message=f"Could not reach direct API endpoint: {safe_reason}.",
                remediation="Check your internet connection and endpoint URL, or switch to Ollama.",
                elapsed_ms=elapsed_ms,
            ) from exc

        elapsed_ms = int((time.monotonic() - started) * 1000)
        content = self._extract_content(response_text, elapsed_ms)
        draft = validate_synthesis_output(content, self.provider_id, elapsed_ms=elapsed_ms)
        return SynthesisResponse.build(
            draft=draft,
            provider_id=self.provider_id,
            model=self.model,
            elapsed_ms=elapsed_ms,
            residual_secrets_masked=prepared.residual_secrets_masked,
        )


_OPENAI_COMPATIBLE_PROVIDERS = frozenset(
    {
        ProviderId.OPENAI,
        ProviderId.GITHUB_MODELS,
        ProviderId.OPENAI_COMPATIBLE,
    }
)


class OpenAiCompatibleProvider(DirectApiProvider):
    """Direct API adapter for OpenAI, GitHub Models, and OpenAI-compatible endpoints."""

    def __init__(
        self,
        config: ProviderConfig | None = None,
        *,
        credential_store: CredentialStore | None = None,
        http_opener: HttpOpener | None = None,
    ) -> None:
        resolved = config or ProviderConfig(provider_id=ProviderId.OPENAI)
        if resolved.provider_id not in _OPENAI_COMPATIBLE_PROVIDERS:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=resolved.provider_id,
                message=(
                    f"OpenAiCompatibleProvider cannot handle provider_id '{resolved.provider_id.value}'."
                ),
                remediation="Use AnthropicProvider for Anthropic or create_provider(config).",
            )
        super().__init__(
            resolved,
            credential_store=credential_store,
            http_opener=http_opener,
        )


class AnthropicProvider(DirectApiProvider):
    """Direct API adapter for the Anthropic Messages API."""

    def __init__(
        self,
        config: ProviderConfig | None = None,
        *,
        credential_store: CredentialStore | None = None,
        http_opener: HttpOpener | None = None,
    ) -> None:
        resolved = config or ProviderConfig(provider_id=ProviderId.ANTHROPIC)
        if resolved.provider_id is not ProviderId.ANTHROPIC:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=resolved.provider_id,
                message=(
                    f"AnthropicProvider cannot handle provider_id '{resolved.provider_id.value}'."
                ),
                remediation="Use ProviderId.ANTHROPIC or create_provider(config).",
            )
        super().__init__(
            resolved,
            credential_store=credential_store,
            http_opener=http_opener,
        )
