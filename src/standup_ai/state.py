"""Persistence for the last-generated timestamp only."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from standup_ai.models import IngestionWarning, WarningCode


def _default_state_path(
    platform_name: str | None = None,
    env: dict[str, str] | None = None,
    home: Path | None = None,
) -> Path:
    platform_name = platform_name or os.name
    values = os.environ if env is None else env
    user_home = home or Path.home()
    if platform_name == "nt":
        appdata = values.get("APPDATA")
        root = Path(appdata) if appdata else user_home / "AppData" / "Roaming"
    else:
        root = Path(values.get("XDG_CONFIG_HOME", user_home / ".config"))
    return root / "standup-from-ai-sessions" / "state.json"


def load_last_generated_at(
    state_path: Path | None = None,
) -> tuple[datetime | None, IngestionWarning | None]:
    path = state_path or _default_state_path()
    if not path.exists():
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_timestamp = data["last_generated_at"]
        if not isinstance(raw_timestamp, str):
            raise ValueError("last_generated_at must be a string")
        timestamp = datetime.fromisoformat(raw_timestamp.replace("Z", "+00:00"))
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("last_generated_at must include a timezone")
        return timestamp.astimezone(timezone.utc), None
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return None, IngestionWarning(
            code=WarningCode.INVALID_STATE_FILE,
            message=f"Could not read a valid last-generated timestamp from {path}: {exc}",
            source_path=str(path),
        )


def save_last_generated_at(timestamp: datetime, state_path: Path | None = None) -> Path:
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    path = state_path or _default_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"last_generated_at": timestamp.astimezone(timezone.utc).isoformat()}
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path
