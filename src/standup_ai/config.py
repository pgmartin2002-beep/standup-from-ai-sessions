"""Local application configuration and privacy settings persistence."""

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from standup_ai.ingestion.paths import normalize_workspace_path
from standup_ai.models import IngestionWarning, WarningCode


def default_config_dir(
    platform_name: str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
) -> Path:
    platform_name = platform_name or os.name
    values = os.environ if env is None else env
    user_home = home or Path.home()
    if platform_name == "nt":
        root = Path(values.get("APPDATA") or user_home / "AppData" / "Roaming")
    else:
        root = Path(values.get("XDG_CONFIG_HOME") or user_home / ".config")
    return root / "standup-from-ai-sessions"


def _normalize_paths(paths: tuple[str, ...]) -> tuple[str, ...]:
    if isinstance(paths, str):
        raise ValueError("workspace paths must be a sequence of strings")
    normalized: list[str] = []
    seen: set[str] = set()
    for path in paths:
        if not isinstance(path, str):
            raise ValueError("workspace paths must be strings")
        value = normalize_workspace_path(path)
        if not value:
            continue
        key = value.casefold() if _is_windows_path(value) else value
        if key not in seen:
            seen.add(key)
            normalized.append(value)
    return tuple(normalized)


def _is_windows_path(value: str) -> bool:
    return (len(value) >= 3 and value[1] == ":" and value[2] == "\\") or value.startswith("\\\\")


@dataclass(frozen=True)
class PrivacySettings:
    workspace_allowlist: tuple[str, ...] = ()
    workspace_denylist: tuple[str, ...] = ()
    max_tool_output_chars: int = 300
    max_message_chars: int = 2000
    max_session_chars: int = 12000

    def __post_init__(self) -> None:
        object.__setattr__(self, "workspace_allowlist", _normalize_paths(self.workspace_allowlist))
        object.__setattr__(self, "workspace_denylist", _normalize_paths(self.workspace_denylist))
        limits = (
            ("max_tool_output_chars", self.max_tool_output_chars, 50),
            ("max_message_chars", self.max_message_chars, 100),
            ("max_session_chars", self.max_session_chars, 500),
        )
        for name, value, minimum in limits:
            if type(value) is not int or value < minimum:
                raise ValueError(f"{name} must be an integer of at least {minimum}")


_SECRET_KEY_PARTS = (
    "apikey",
    "token",
    "password",
    "passwd",
    "secret",
    "credential",
    "privatekey",
)


def _contains_secret_key(value: object) -> bool:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = "".join(char for char in str(key).casefold() if char.isalnum())
            if any(part in normalized for part in _SECRET_KEY_PARTS) or normalized.endswith("pat"):
                return True
            if _contains_secret_key(nested):
                return True
    elif isinstance(value, list):
        return any(_contains_secret_key(item) for item in value)
    return False


def _contains_secret_value(value: object) -> bool:
    if isinstance(value, str):
        from standup_ai.privacy.redactor import contains_secret

        return contains_secret(value)
    if isinstance(value, dict):
        return any(_contains_secret_value(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_secret_value(item) for item in value)
    return False


def _config_path(config_path: Path | None) -> Path:
    return config_path or default_config_dir() / "config.json"


def _warning(code: WarningCode, path: Path) -> IngestionWarning:
    if code is WarningCode.SECRET_REJECTED_IN_CONFIG:
        message = "Privacy settings contain a secret field or value and were rejected."
    else:
        message = "Privacy settings could not be read; fail-closed defaults were applied."
    return IngestionWarning(code=code, message=message, source_path=str(path))


def load_privacy_settings(
    config_path: Path | None = None,
) -> tuple[PrivacySettings, tuple[IngestionWarning, ...]]:
    path = _config_path(config_path)
    if not path.exists():
        return PrivacySettings(), ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return PrivacySettings(), (_warning(WarningCode.INVALID_CONFIG_FILE, path),)
    if _contains_secret_key(data) or _contains_secret_value(data):
        return PrivacySettings(), (_warning(WarningCode.SECRET_REJECTED_IN_CONFIG, path),)
    try:
        if not isinstance(data, dict):
            raise ValueError("configuration root must be an object")
        allowed = {
            "workspace_allowlist",
            "workspace_denylist",
            "max_tool_output_chars",
            "max_message_chars",
            "max_session_chars",
        }
        if set(data) - allowed:
            raise ValueError("configuration contains unsupported fields")
        allowlist = data.get("workspace_allowlist", [])
        denylist = data.get("workspace_denylist", [])
        if not isinstance(allowlist, list) or not isinstance(denylist, list):
            raise ValueError("workspace lists must be arrays")
        if any(not isinstance(item, str) for item in (*allowlist, *denylist)):
            raise ValueError("workspace paths must be strings")
        return (
            PrivacySettings(
                workspace_allowlist=tuple(allowlist),
                workspace_denylist=tuple(denylist),
                max_tool_output_chars=data.get("max_tool_output_chars", 300),
                max_message_chars=data.get("max_message_chars", 2000),
                max_session_chars=data.get("max_session_chars", 12000),
            ),
            (),
        )
    except (TypeError, ValueError):
        return PrivacySettings(), (_warning(WarningCode.INVALID_CONFIG_FILE, path),)


def save_privacy_settings(settings: PrivacySettings, config_path: Path | None = None) -> Path:
    from standup_ai.privacy.redactor import contains_secret

    path = _config_path(config_path)
    payload = {
        "workspace_allowlist": list(settings.workspace_allowlist),
        "workspace_denylist": list(settings.workspace_denylist),
        "max_tool_output_chars": settings.max_tool_output_chars,
        "max_message_chars": settings.max_message_chars,
        "max_session_chars": settings.max_session_chars,
    }
    if _contains_secret_key(payload) or _contains_secret_value(payload) or any(
        contains_secret(value) for values in (settings.workspace_allowlist, settings.workspace_denylist) for value in values
    ):
        raise ValueError("privacy settings cannot contain secret fields or values")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = handle.name
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass
    return path


def _provider_config_path(config_path: Path | None) -> Path:
    return config_path or default_config_dir() / "provider.json"


def load_provider_config(
    config_path: Path | None = None,
) -> tuple[object | None, tuple[IngestionWarning, ...]]:
    """Load non-secret ProviderConfig from disk, rejecting any secret key or value."""
    from standup_ai.providers.models import (
        CredentialReference,
        ProviderConfig,
        ProviderError,
        ProviderId,
    )

    path = _provider_config_path(config_path)
    if not path.exists():
        return None, ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None, (_warning(WarningCode.INVALID_CONFIG_FILE, path),)
    if _contains_secret_key(data) or _contains_secret_value(data):
        return None, (_warning(WarningCode.SECRET_REJECTED_IN_CONFIG, path),)
    try:
        if not isinstance(data, dict):
            raise ValueError("provider configuration root must be an object")
        allowed = {
            "provider_id",
            "model",
            "base_url",
            "timeout_seconds",
            "keyring_service",
            "keyring_account",
            "executable_path",
        }
        if set(data) - allowed:
            raise ValueError("provider configuration contains unsupported fields")
        provider_id = ProviderId(data["provider_id"])
        cred_ref = None
        if "keyring_service" in data or "keyring_account" in data:
            cred_ref = CredentialReference(
                service=data["keyring_service"],
                account=data["keyring_account"],
            )
        return (
            ProviderConfig(
                provider_id=provider_id,
                model=data.get("model"),
                base_url=data.get("base_url"),
                timeout_seconds=float(data.get("timeout_seconds", 30.0)),
                credential_ref=cred_ref,
                executable_path=data.get("executable_path"),
            ),
            (),
        )
    except (KeyError, TypeError, ValueError, ProviderError):
        return None, (_warning(WarningCode.INVALID_CONFIG_FILE, path),)


def save_provider_config(config: object, config_path: Path | None = None) -> Path:
    """Persist non-secret ProviderConfig atomically, refusing any embedded secret values."""
    from standup_ai.providers.models import ProviderConfig

    if not isinstance(config, ProviderConfig):
        raise TypeError("config must be a ProviderConfig instance")
    path = _provider_config_path(config_path)
    payload: dict[str, object] = {
        "provider_id": config.provider_id.value,
        "model": config.model,
        "base_url": config.base_url,
        "timeout_seconds": config.timeout_seconds,
        "executable_path": config.executable_path,
    }
    if config.credential_ref is not None:
        payload["keyring_service"] = config.credential_ref.service
        payload["keyring_account"] = config.credential_ref.account

    if _contains_secret_key(payload) or _contains_secret_value(payload):
        raise ValueError("provider configuration cannot contain secret fields or values")

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = handle.name
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass
    return path
