"""Local Ollama LLM provider adapter (strict loopback-only, zero external egress)."""

from collections.abc import Callable
import json
import socket
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from standup_ai.providers.constants import (
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_PROBE_TIMEOUT_SECONDS,
)
from standup_ai.providers.guardrails import (
    sanitize_error_text,
    validate_and_prepare_prompt,
    validate_synthesis_output,
)
from standup_ai.providers.models import (
    AvailabilityState,
    ProviderAvailability,
    ProviderCategory,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    SynthesisRequest,
    SynthesisResponse,
    validate_ollama_loopback_url,
)

HttpOpener = Callable[[Request, float], Any]


def _default_http_opener(request: Request, timeout: float) -> Any:
    return urlopen(request, timeout=timeout)


class OllamaProvider:
    """Adapter for a local Ollama daemon bound to a loopback address (127.0.0.1 / localhost / ::1)."""

    def __init__(
        self,
        config: ProviderConfig | None = None,
        *,
        http_opener: HttpOpener | None = None,
        probe_timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS,
    ) -> None:
        cfg = config or ProviderConfig(
            provider_id=ProviderId.OLLAMA,
            base_url=DEFAULT_OLLAMA_BASE_URL,
        )
        if cfg.provider_id is not ProviderId.OLLAMA:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=cfg.provider_id,
                message="OllamaProvider requires provider_id=ProviderId.OLLAMA.",
                remediation="Use create_provider(config) to instantiate the matching provider.",
            )
        self._base_url = validate_ollama_loopback_url(cfg.base_url or DEFAULT_OLLAMA_BASE_URL)
        self._config = cfg
        self._http_opener: HttpOpener = http_opener or _default_http_opener
        self._probe_timeout = probe_timeout_seconds

    @property
    def provider_id(self) -> ProviderId:
        return ProviderId.OLLAMA

    @property
    def category(self) -> ProviderCategory:
        return ProviderCategory.LOCAL_MODEL

    @property
    def base_url(self) -> str:
        return self._base_url

    def _list_models(self, timeout: float) -> tuple[str, ...]:
        url = f"{self._base_url}/api/tags"
        req = Request(url, method="GET")
        with self._http_opener(req, timeout) as resp:
            raw = resp.read()
            text = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        data = json.loads(text)
        models = data.get("models", [])
        names: list[str] = []
        if isinstance(models, list):
            for entry in models:
                if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                    names.append(entry["name"])
        return tuple(names)

    def probe(self) -> ProviderAvailability:
        try:
            models = self._list_models(self._probe_timeout)
        except (HTTPError, URLError, TimeoutError, socket.timeout, OSError, json.JSONDecodeError) as exc:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNREACHABLE,
                reason=f"Local Ollama daemon is not reachable at {self._base_url}: {sanitize_error_text(str(exc))[:160]}",
                remediation="Start Ollama locally (`ollama serve`) and ensure at least one model is pulled (`ollama pull llama3.2`).",
            )

        if not models:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNAVAILABLE,
                reason=f"Local Ollama daemon is running at {self._base_url}, but no models are installed.",
                remediation="Pull a local model first (for example: `ollama pull llama3.2`).",
                detected_models=(),
            )
        return ProviderAvailability(
            provider_id=self.provider_id,
            category=self.category,
            state=AvailabilityState.AVAILABLE,
            reason=f"Local Ollama daemon is reachable at {self._base_url} with {len(models)} model(s).",
            detected_models=models,
        )

    def _resolve_model(self) -> str:
        if self._config.model:
            return self._config.model
        try:
            models = self._list_models(self._probe_timeout)
        except Exception as exc:
            raise ProviderError(
                code=ProviderErrorCode.UNAVAILABLE,
                provider_id=self.provider_id,
                message=f"Could not query local Ollama models at {self._base_url}.",
                remediation="Start Ollama locally (`ollama serve`) or specify an installed model name.",
            ) from exc
        if not models:
            raise ProviderError(
                code=ProviderErrorCode.UNAVAILABLE,
                provider_id=self.provider_id,
                message="No local Ollama models are installed.",
                remediation="Pull a local model (for example: `ollama pull llama3.2`) and retry.",
            )
        return models[0]

    def synthesize(self, request: SynthesisRequest) -> SynthesisResponse:
        # Defense-in-depth: re-verify loopback invariant before any socket call.
        validate_ollama_loopback_url(self._base_url)
        prepared = validate_and_prepare_prompt(
            request,
            self.provider_id,
            include_self_exclusion_marker=False,
        )
        model_name = self._resolve_model()
        url = f"{self._base_url}/api/chat"
        body = json.dumps(
            {
                "model": model_name,
                "stream": False,
                "format": "json",
                "messages": [
                    {"role": "system", "content": prepared.system_prompt},
                    {"role": "user", "content": prepared.user_prompt},
                ],
            }
        ).encode("utf-8")
        http_req = Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")

        started = time.monotonic()
        try:
            with self._http_opener(http_req, self._config.timeout_seconds) as resp:
                raw = resp.read()
                response_text = (
                    raw.decode("utf-8", errors="replace")
                    if isinstance(raw, (bytes, bytearray))
                    else str(raw)
                )
        except HTTPError as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            status = getattr(exc, "code", 0)
            raise ProviderError(
                code=ProviderErrorCode.ENDPOINT_ERROR,
                provider_id=self.provider_id,
                message=f"Local Ollama request failed (HTTP {status}).",
                remediation=f"Verify model '{model_name}' is installed (`ollama list`) and Ollama is healthy.",
                elapsed_ms=elapsed_ms,
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            raise ProviderError(
                code=ProviderErrorCode.TIMEOUT,
                provider_id=self.provider_id,
                message=f"Local Ollama request timed out after {self._config.timeout_seconds:.1f}s.",
                remediation="Use a smaller/faster local model or increase timeout_seconds.",
                elapsed_ms=elapsed_ms,
            ) from exc
        except URLError as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderError(
                    code=ProviderErrorCode.TIMEOUT,
                    provider_id=self.provider_id,
                    message=f"Local Ollama request timed out after {self._config.timeout_seconds:.1f}s.",
                    remediation="Use a smaller/faster local model or increase timeout_seconds.",
                    elapsed_ms=elapsed_ms,
                ) from exc
            raise ProviderError(
                code=ProviderErrorCode.UNAVAILABLE,
                provider_id=self.provider_id,
                message=f"Local Ollama daemon is unreachable at {self._base_url}.",
                remediation="Start Ollama locally (`ollama serve`) and retry.",
                elapsed_ms=elapsed_ms,
            ) from exc

        elapsed_ms = int((time.monotonic() - started) * 1000)
        try:
            envelope = json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_OUTPUT,
                provider_id=self.provider_id,
                message=f"Ollama returned non-JSON response envelope: {exc.msg}.",
                remediation="Check your local Ollama version and retry.",
                elapsed_ms=elapsed_ms,
            ) from exc

        message = envelope.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError(
                code=ProviderErrorCode.INVALID_OUTPUT,
                provider_id=self.provider_id,
                message="Ollama chat response did not contain message.content.",
                remediation="Retry generation or try a different local Ollama model.",
                elapsed_ms=elapsed_ms,
            )

        draft = validate_synthesis_output(content, self.provider_id, elapsed_ms=elapsed_ms)
        return SynthesisResponse.build(
            draft=draft,
            provider_id=self.provider_id,
            model=model_name,
            elapsed_ms=elapsed_ms,
            residual_secrets_masked=prepared.residual_secrets_masked,
        )
