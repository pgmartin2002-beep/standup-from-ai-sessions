"""Local Agent CLI LLM provider adapters (GitHub Copilot CLI and Claude Code CLI)."""

from collections.abc import Callable
from pathlib import Path
from typing import Sequence

from standup_ai.providers.constants import DEFAULT_PROBE_TIMEOUT_SECONDS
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
)
from standup_ai.providers.subprocess_runner import (
    CommandRunner,
    SubprocessResult,
    ensure_isolated_synthesis_cwd,
    resolve_executable,
    run_subprocess,
)

_AUTH_MARKERS = (
    "not logged in",
    "not authenticated",
    "authentication required",
    "please login",
    "please log in",
    "run `copilot login`",
    "run `claude login`",
    "unauthorized",
    "invalid api key",
    "auth status",
    "token expired",
    "no active session",
)


def _looks_unauthenticated(text: str) -> bool:
    lowered = (text or "").casefold()
    return any(marker in lowered for marker in _AUTH_MARKERS)


def _default_runner(
    args: Sequence[str],
    stdin_text: str | None,
    timeout_seconds: float,
    cwd: Path | None,
) -> SubprocessResult:
    return run_subprocess(
        args,
        stdin_text=stdin_text,
        timeout_seconds=timeout_seconds,
        cwd=cwd,
    )


class _BaseAgentCliProvider:
    _binary_name: str
    _display_name: str
    _login_command: str
    _install_hint: str

    def __init__(
        self,
        config: ProviderConfig,
        *,
        runner: CommandRunner | None = None,
        resolver: Callable[[str, str | None], str | None] | None = None,
        probe_timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS,
    ) -> None:
        self._config = config
        self._runner = runner or _default_runner
        self._resolver = resolver or resolve_executable
        self._probe_timeout = probe_timeout_seconds

    @property
    def provider_id(self) -> ProviderId:
        return self._config.provider_id

    @property
    def category(self) -> ProviderCategory:
        return ProviderCategory.AGENT_CLI

    def _resolve_binary(self) -> str | None:
        return self._resolver(self._binary_name, self._config.executable_path)

    def _probe_args(self, executable: str) -> list[str]:
        raise NotImplementedError

    def _synthesis_args(self, executable: str, combined_prompt: str) -> tuple[list[str], str | None]:
        raise NotImplementedError

    def probe(self) -> ProviderAvailability:
        executable = self._resolve_binary()
        if not executable:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNAVAILABLE,
                reason=f"{self._display_name} executable ('{self._binary_name}') was not found on PATH.",
                remediation=self._install_hint,
            )

        try:
            result = self._runner(
                self._probe_args(executable),
                None,
                self._probe_timeout,
                ensure_isolated_synthesis_cwd(),
            )
        except OSError as exc:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNAVAILABLE,
                reason=f"{self._display_name} could not be executed: {sanitize_error_text(str(exc))}",
                remediation=self._install_hint,
                executable_path=executable,
            )

        combined_output = f"{result.stdout}\n{result.stderr}"
        if result.timed_out:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNREACHABLE,
                reason=f"{self._display_name} availability check timed out.",
                remediation=f"Verify `{self._binary_name}` responds in your terminal and retry.",
                executable_path=executable,
            )
        if _looks_unauthenticated(combined_output):
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNAUTHENTICATED,
                reason=f"{self._display_name} is installed but not authenticated.",
                remediation=f"Run `{self._login_command}` in your terminal to sign in, then retry.",
                executable_path=executable,
            )
        if result.returncode != 0:
            return ProviderAvailability(
                provider_id=self.provider_id,
                category=self.category,
                state=AvailabilityState.UNAUTHENTICATED,
                reason=f"{self._display_name} readiness check failed (exit {result.returncode}).",
                remediation=f"Run `{self._login_command}` or verify `{self._binary_name}` works in your terminal.",
                executable_path=executable,
            )
        return ProviderAvailability(
            provider_id=self.provider_id,
            category=self.category,
            state=AvailabilityState.AVAILABLE,
            reason=f"{self._display_name} is installed and ready.",
            executable_path=executable,
        )

    def synthesize(self, request: SynthesisRequest) -> SynthesisResponse:
        prepared = validate_and_prepare_prompt(
            request,
            self.provider_id,
            include_self_exclusion_marker=True,
        )
        executable = self._resolve_binary()
        if not executable:
            raise ProviderError(
                code=ProviderErrorCode.UNAVAILABLE,
                provider_id=self.provider_id,
                message=f"{self._display_name} executable ('{self._binary_name}') was not found on PATH.",
                remediation=self._install_hint,
            )

        combined_prompt = f"{prepared.system_prompt}\n\n{prepared.user_prompt}"
        args, stdin_text = self._synthesis_args(executable, combined_prompt)
        isolated_cwd = ensure_isolated_synthesis_cwd()

        try:
            result = self._runner(
                args,
                stdin_text,
                self._config.timeout_seconds,
                isolated_cwd,
            )
        except OSError as exc:
            raise ProviderError(
                code=ProviderErrorCode.UNAVAILABLE,
                provider_id=self.provider_id,
                message=f"Failed to launch {self._display_name}: {sanitize_error_text(str(exc))}",
                remediation=self._install_hint,
            ) from exc

        if result.timed_out:
            raise ProviderError(
                code=ProviderErrorCode.TIMEOUT,
                provider_id=self.provider_id,
                message=(
                    f"{self._display_name} timed out after {self._config.timeout_seconds:.1f}s "
                    "and the subprocess tree was terminated."
                ),
                remediation="Retry with a smaller time window or increase timeout_seconds.",
                elapsed_ms=result.elapsed_ms,
            )

        combined_err = f"{result.stderr}\n{result.stdout}"
        if result.returncode != 0:
            if _looks_unauthenticated(combined_err):
                raise ProviderError(
                    code=ProviderErrorCode.UNAUTHENTICATED,
                    provider_id=self.provider_id,
                    message=f"{self._display_name} session is not authenticated or has expired.",
                    remediation=f"Run `{self._login_command}` in your terminal to sign in, then retry.",
                    elapsed_ms=result.elapsed_ms,
                )
            detail = sanitize_error_text(result.stderr or result.stdout)[:240]
            raise ProviderError(
                code=ProviderErrorCode.ENDPOINT_ERROR,
                provider_id=self.provider_id,
                message=f"{self._display_name} exited with code {result.returncode}: {detail or 'no details'}.",
                remediation=f"Check `{self._binary_name}` status in your terminal or switch providers.",
                elapsed_ms=result.elapsed_ms,
            )

        draft = validate_synthesis_output(
            result.stdout,
            self.provider_id,
            elapsed_ms=result.elapsed_ms,
        )
        return SynthesisResponse.build(
            draft=draft,
            provider_id=self.provider_id,
            model=self._config.model,
            elapsed_ms=result.elapsed_ms,
            residual_secrets_masked=prepared.residual_secrets_masked,
        )


class CopilotCliProvider(_BaseAgentCliProvider):
    """Adapter for locally installed GitHub Copilot CLI (`copilot`)."""

    _binary_name = "copilot"
    _display_name = "GitHub Copilot CLI"
    _login_command = "copilot login"
    _install_hint = "Install GitHub Copilot CLI (`copilot`) and sign in with `copilot login`."

    def __init__(
        self,
        config: ProviderConfig | None = None,
        *,
        runner: CommandRunner | None = None,
        resolver: Callable[[str, str | None], str | None] | None = None,
        probe_timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS,
    ) -> None:
        cfg = config or ProviderConfig(provider_id=ProviderId.COPILOT_CLI)
        if cfg.provider_id is not ProviderId.COPILOT_CLI:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=cfg.provider_id,
                message="CopilotCliProvider requires provider_id=ProviderId.COPILOT_CLI.",
                remediation="Use create_provider(config) to instantiate the matching provider.",
            )
        super().__init__(
            cfg,
            runner=runner,
            resolver=resolver,
            probe_timeout_seconds=probe_timeout_seconds,
        )

    def _probe_args(self, executable: str) -> list[str]:
        return [executable, "--version"]

    def _synthesis_args(self, executable: str, combined_prompt: str) -> tuple[list[str], str | None]:
        args = [
            executable,
            "-p",
            combined_prompt,
            "--silent",
            "--available-tools",
            "--disable-builtin-mcps",
            "--no-custom-instructions",
            "--no-ask-user",
            "--no-auto-update",
            "--no-color",
            "--sync-session=off",
        ]
        if self._config.model:
            args.extend(["--model", self._config.model])
        return args, None


class ClaudeCliProvider(_BaseAgentCliProvider):
    """Adapter for locally installed Claude Code CLI (`claude`)."""

    _binary_name = "claude"
    _display_name = "Claude Code CLI"
    _login_command = "claude login"
    _install_hint = "Install Claude Code CLI (`claude`) and sign in with `claude login`."

    def __init__(
        self,
        config: ProviderConfig | None = None,
        *,
        runner: CommandRunner | None = None,
        resolver: Callable[[str, str | None], str | None] | None = None,
        probe_timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS,
    ) -> None:
        cfg = config or ProviderConfig(provider_id=ProviderId.CLAUDE_CLI)
        if cfg.provider_id is not ProviderId.CLAUDE_CLI:
            raise ProviderError(
                code=ProviderErrorCode.INVALID_CONFIG,
                provider_id=cfg.provider_id,
                message="ClaudeCliProvider requires provider_id=ProviderId.CLAUDE_CLI.",
                remediation="Use create_provider(config) to instantiate the matching provider.",
            )
        super().__init__(
            cfg,
            runner=runner,
            resolver=resolver,
            probe_timeout_seconds=probe_timeout_seconds,
        )

    def _probe_args(self, executable: str) -> list[str]:
        return [executable, "--version"]

    def _synthesis_args(self, executable: str, combined_prompt: str) -> tuple[list[str], str | None]:
        args = [
            executable,
            "-p",
            "--tools",
            "",
            "--no-session-persistence",
            "--output-format",
            "text",
        ]
        if self._config.model:
            args.extend(["--model", self._config.model])
        return args, combined_prompt
