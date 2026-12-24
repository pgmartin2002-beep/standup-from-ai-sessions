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


@dataclass(frozen=True)
class StandupPreferences:
    """Persisted non-secret user preferences for standup draft generation and formatting."""

    language: str = "en"
    output_format: str = "teams"
    custom_template: object | None = None

    def __post_init__(self) -> None:
        from standup_ai.draft.models import OutputFormat, StandupTemplate, validate_template

        if not isinstance(self.language, str) or not self.language.strip():
            raise ValueError("StandupPreferences.language must be a non-empty string")
        object.__setattr__(self, "language", self.language.strip())

        fmt = (
            self.output_format
            if isinstance(self.output_format, OutputFormat)
            else OutputFormat(str(self.output_format).strip().lower())
        )
        object.__setattr__(self, "output_format", fmt)

        if self.custom_template is not None:
            if not isinstance(self.custom_template, StandupTemplate):
                raise TypeError("StandupPreferences.custom_template must be a StandupTemplate or None")
            validate_template(self.custom_template)


def _standup_preferences_path(config_path: Path | None) -> Path:
    return config_path or default_config_dir() / "standup_preferences.json"


def load_standup_preferences(
    config_path: Path | None = None,
) -> tuple[StandupPreferences, tuple[IngestionWarning, ...]]:
    """Load non-secret StandupPreferences from disk, rejecting any secret key or value."""
    from standup_ai.draft.models import OutputFormat, StandupTemplate, TemplateValidationError

    path = _standup_preferences_path(config_path)
    if not path.exists():
        return StandupPreferences(), ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return StandupPreferences(), (_warning(WarningCode.INVALID_CONFIG_FILE, path),)
    if _contains_secret_key(data) or _contains_secret_value(data):
        return StandupPreferences(), (_warning(WarningCode.SECRET_REJECTED_IN_CONFIG, path),)
    try:
        if not isinstance(data, dict):
            raise ValueError("standup preferences root must be an object")
        allowed = {"language", "output_format", "custom_template"}
        if set(data) - allowed:
            raise ValueError("standup preferences contain unsupported fields")
        language = data.get("language", "en")
        output_format = OutputFormat(data.get("output_format", "teams"))
        raw_template = data.get("custom_template")
        custom_template = (
            StandupTemplate.from_dict(raw_template) if raw_template is not None else None
        )
        return (
            StandupPreferences(
                language=language,
                output_format=output_format,
                custom_template=custom_template,
            ),
            (),
        )
    except (KeyError, TypeError, ValueError, TemplateValidationError):
        return StandupPreferences(), (_warning(WarningCode.INVALID_CONFIG_FILE, path),)


def save_standup_preferences(
    preferences: StandupPreferences,
    config_path: Path | None = None,
) -> Path:
    """Persist non-secret StandupPreferences atomically, refusing embedded secrets or invalid templates."""
    from standup_ai.draft.models import StandupTemplate, validate_template

    if not isinstance(preferences, StandupPreferences):
        raise TypeError("preferences must be a StandupPreferences instance")

    template_dict = None
    if preferences.custom_template is not None:
        assert isinstance(preferences.custom_template, StandupTemplate)
        validate_template(preferences.custom_template)
        template_dict = preferences.custom_template.to_dict()

    payload: dict[str, object] = {
        "language": preferences.language,
        "output_format": preferences.output_format.value,
        "custom_template": template_dict,
    }
    if _contains_secret_key(payload) or _contains_secret_value(payload):
        raise ValueError("standup preferences cannot contain secret fields or values")

    path = _standup_preferences_path(config_path)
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


def _working_schedule_path(config_path: Path | None) -> Path:
    return config_path or default_config_dir() / "schedule.json"


def load_working_schedule(
    config_path: Path | None = None,
) -> tuple[WorkingSchedule, tuple[IngestionWarning, ...]]:
    """Load non-secret WorkingSchedule from disk, rejecting any secret key or value."""
    from datetime import date
    from standup_ai.models import WorkingSchedule

    path = _working_schedule_path(config_path)
    if not path.exists():
        return WorkingSchedule(), ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return WorkingSchedule(), (_warning(WarningCode.INVALID_CONFIG_FILE, path),)
    if not isinstance(data, dict) or _contains_secret_key(data) or _contains_secret_value(data):
        return WorkingSchedule(), (_warning(WarningCode.INVALID_CONFIG_FILE, path),)
    try:
        raw_days = data.get("working_days", [0, 1, 2, 3, 4])
        if not isinstance(raw_days, list) or any(
            type(day) is not int or day < 0 or day > 6 for day in raw_days
        ):
            raise ValueError("working_days must be a list of integers 0..6")
        raw_tz = data.get("timezone")
        if raw_tz is not None and not isinstance(raw_tz, str):
            raise ValueError("timezone must be a string")
        raw_holidays = data.get("holidays", [])
        if not isinstance(raw_holidays, list) or any(
            not isinstance(item, str) for item in raw_holidays
        ):
            raise ValueError("holidays must be a list of ISO date strings")
        parsed_holidays = frozenset(date.fromisoformat(item) for item in raw_holidays)
        kwargs: dict[str, object] = {
            "working_days": frozenset(raw_days),
            "holidays": parsed_holidays,
        }
        if raw_tz:
            kwargs["timezone"] = raw_tz
        return WorkingSchedule(**kwargs), ()  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return WorkingSchedule(), (_warning(WarningCode.INVALID_CONFIG_FILE, path),)


def save_working_schedule(
    schedule: WorkingSchedule,
    config_path: Path | None = None,
) -> Path:
    """Persist non-secret WorkingSchedule atomically, refusing embedded secrets."""
    from standup_ai.models import WorkingSchedule

    if not isinstance(schedule, WorkingSchedule):
        raise TypeError("schedule must be a WorkingSchedule instance")

    payload: dict[str, object] = {
        "working_days": sorted(schedule.working_days),
        "timezone": schedule.timezone,
        "holidays": sorted(day.isoformat() for day in schedule.holidays),
    }
    if _contains_secret_key(payload) or _contains_secret_value(payload):
        raise ValueError("working schedule cannot contain secret fields or values")

    path = _working_schedule_path(config_path)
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
