"""Unit tests for OS keyring credential storage and fail-closed behavior."""

from typing import Any
import pytest

from standup_ai.providers.credentials import (
    InMemoryCredentialStore,
    OsKeyringCredentialStore,
)
from standup_ai.providers.models import (
    CredentialReference,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
)


class _FakeKeyringModule:
    def __init__(self, backend: Any | None = None, *, fail_ops: bool = False) -> None:
        self._data: dict[tuple[str, str], str] = {}
        self._backend = backend if backend is not None else type("WinVaultKeyring", (), {})()
        self._fail_ops = fail_ops

    def get_keyring(self) -> Any:
        return self._backend

    def get_password(self, service: str, account: str) -> str | None:
        if self._fail_ops:
            raise RuntimeError("vault locked")
        return self._data.get((service, account))

    def set_password(self, service: str, account: str, password: str) -> None:
        if self._fail_ops:
            raise RuntimeError("vault locked")
        self._data[(service, account)] = password

    def delete_password(self, service: str, account: str) -> None:
        self._data.pop((service, account), None)


def test_os_keyring_store_roundtrip() -> None:
    fake = _FakeKeyringModule()
    store = OsKeyringCredentialStore(keyring_module=fake)
    ref = CredentialReference.for_provider(ProviderId.OPENAI)

    assert store.get_secret(ref) is None
    store.set_secret(ref, "sk-synthetic-test-value-0001")
    assert store.get_secret(ref) == "sk-synthetic-test-value-0001"
    store.delete_secret(ref)
    assert store.get_secret(ref) is None


def test_os_keyring_rejects_fail_backend_without_plaintext_fallback() -> None:
    fail_backend = type("FailKeyring", (), {"__module__": "keyring.backends.fail"})()
    store = OsKeyringCredentialStore(keyring_module=_FakeKeyringModule(backend=fail_backend))
    ref = CredentialReference.for_provider(ProviderId.OPENAI)

    with pytest.raises(ProviderError) as exc_info:
        store.set_secret(ref, "sk-synthetic-test-value-0002")
    assert exc_info.value.code is ProviderErrorCode.CREDENTIAL_STORE_ERROR


def test_os_keyring_handles_locked_vault_cleanly() -> None:
    store = OsKeyringCredentialStore(keyring_module=_FakeKeyringModule(fail_ops=True))
    ref = CredentialReference.for_provider(ProviderId.ANTHROPIC)

    with pytest.raises(ProviderError) as exc_info:
        store.get_secret(ref)
    assert exc_info.value.code is ProviderErrorCode.CREDENTIAL_STORE_ERROR


def test_in_memory_credential_store_crud() -> None:
    store = InMemoryCredentialStore()
    ref = CredentialReference.for_provider(ProviderId.GITHUB_MODELS)
    assert store.get_secret(ref) is None
    store.set_secret(ref, "ghp_synthetic_token_value")
    assert store.get_secret(ref) == "ghp_synthetic_token_value"
    store.delete_secret(ref)
    assert store.get_secret(ref) is None
