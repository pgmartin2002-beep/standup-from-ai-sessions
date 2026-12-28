"""Credential storage for direct-API provider secrets.

Secrets live only in the OS credential store (Windows Credential Manager,
macOS Keychain, Linux SecretService) via ``keyring``. There is deliberately no
plain-text fallback: if the OS store is unavailable or locked, a
``ProviderError(CREDENTIAL_STORE_ERROR)`` is raised instead.
"""

from __future__ import annotations

from typing import Any

from standup_ai.providers.constants import KEYRING_ACCOUNT_PREFIX
from standup_ai.providers.models import (
    CredentialReference,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
)

_INSECURE_BACKEND_MODULES = ("keyring.backends.fail", "keyring.backends.null")
_REMEDIATION = (
    "Make sure the OS credential store is available and unlocked "
    "(Windows Credential Manager, macOS Keychain or Linux SecretService), then retry. "
    "API keys are never stored in plain text."
)


def _provider_id_for(ref: CredentialReference) -> ProviderId:
    if ref.account.startswith(KEYRING_ACCOUNT_PREFIX):
        try:
            return ProviderId(ref.account[len(KEYRING_ACCOUNT_PREFIX) :])
        except ValueError:
            pass
    return ProviderId.OPENAI_COMPATIBLE


def _store_error(ref: CredentialReference, message: str) -> ProviderError:
    return ProviderError(
        code=ProviderErrorCode.CREDENTIAL_STORE_ERROR,
        provider_id=_provider_id_for(ref),
        message=message,
        remediation=_REMEDIATION,
    )


class OsKeyringCredentialStore:
    """CredentialStore backed by the OS keyring, failing closed."""

    def __init__(self, *, keyring_module: Any | None = None) -> None:
        self._keyring_module = keyring_module

    def _keyring(self, ref: CredentialReference) -> Any:
        module = self._keyring_module
        if module is None:
            try:
                import keyring as module  # noqa: PLC0415 - lazy: optional OS integration
            except Exception as exc:  # pragma: no cover - keyring is a declared dependency
                raise _store_error(ref, "The OS credential store library is not available.") from exc
            self._keyring_module = module
        try:
            backend = module.get_keyring()
        except Exception as exc:
            raise _store_error(ref, "The OS credential store could not be opened.") from exc
        backend_module = type(backend).__module__ or ""
        if backend_module.startswith(_INSECURE_BACKEND_MODULES):
            raise _store_error(ref, "No secure OS credential store is available on this system.")
        return module

    def get_secret(self, ref: CredentialReference) -> str | None:
        module = self._keyring(ref)
        try:
            return module.get_password(ref.service, ref.account)
        except Exception as exc:
            raise _store_error(ref, "The OS credential store could not be read (it may be locked).") from exc

    def set_secret(self, ref: CredentialReference, value: str) -> None:
        if not isinstance(value, str) or not value:
            raise ValueError("secret value must be a non-empty string")
        module = self._keyring(ref)
        try:
            module.set_password(ref.service, ref.account, value)
        except Exception as exc:
            raise _store_error(ref, "The OS credential store could not be written (it may be locked).") from exc

    def delete_secret(self, ref: CredentialReference) -> None:
        module = self._keyring(ref)
        try:
            module.delete_password(ref.service, ref.account)
        except Exception as exc:
            # Deleting a secret that does not exist is a no-op.
            if type(exc).__name__ == "PasswordDeleteError":
                return
            raise _store_error(ref, "The OS credential store could not be updated (it may be locked).") from exc


class InMemoryCredentialStore:
    """Ephemeral CredentialStore for tests and demo mode; never touches the OS."""

    def __init__(self) -> None:
        self._secrets: dict[tuple[str, str], str] = {}

    def get_secret(self, ref: CredentialReference) -> str | None:
        return self._secrets.get((ref.service, ref.account))

    def set_secret(self, ref: CredentialReference, value: str) -> None:
        self._secrets[(ref.service, ref.account)] = value

    def delete_secret(self, ref: CredentialReference) -> None:
        self._secrets.pop((ref.service, ref.account), None)
