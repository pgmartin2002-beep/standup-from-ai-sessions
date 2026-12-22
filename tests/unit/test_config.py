from pathlib import Path

import pytest

from standup_ai.config import (
    PrivacySettings,
    default_config_dir,
    load_privacy_settings,
    save_privacy_settings,
)
from standup_ai.models import WarningCode


def test_default_config_dir_uses_appdata_and_xdg(tmp_path):
    assert default_config_dir("nt", {"APPDATA": r"C:\Users\Example\AppData\Roaming"}, tmp_path) == Path(
        r"C:\Users\Example\AppData\Roaming\standup-from-ai-sessions"
    )
    assert default_config_dir("posix", {"XDG_CONFIG_HOME": "/tmp/config"}, tmp_path) == Path(
        "/tmp/config/standup-from-ai-sessions"
    )
    assert default_config_dir("posix", {}, tmp_path) == tmp_path / ".config" / "standup-from-ai-sessions"


def test_privacy_settings_round_trip_and_normalize_paths(tmp_path):
    config = tmp_path / "config.json"
    settings = PrivacySettings(
        workspace_allowlist=("C:\\work\\app\\", r"C:\work\app"),
        workspace_denylist=(r"C:\work\private",),
        max_tool_output_chars=500,
    )
    assert settings.workspace_allowlist == (r"C:\work\app",)
    assert load_privacy_settings(config)[0] == PrivacySettings()
    assert save_privacy_settings(settings, config) == config
    assert load_privacy_settings(config) == (settings, ())


@pytest.mark.parametrize(
    "contents, expected",
    [
        ("{", WarningCode.INVALID_CONFIG_FILE),
        ('{"max_session_chars":"large"}', WarningCode.INVALID_CONFIG_FILE),
        ('{"api_key":"synthetic"}', WarningCode.SECRET_REJECTED_IN_CONFIG),
        ('{"access_token":"synthetic"}', WarningCode.SECRET_REJECTED_IN_CONFIG),
        ('{"workspace_allowlist":["C:\\\\work\\\\app\\\\password=synthetic"]}', WarningCode.SECRET_REJECTED_IN_CONFIG),
    ],
)
def test_invalid_or_secret_config_fails_closed(tmp_path, contents, expected):
    config = tmp_path / "config.json"
    config.write_text(contents, encoding="utf-8")
    settings, warnings = load_privacy_settings(config)
    assert settings == PrivacySettings()
    assert len(warnings) == 1
    assert warnings[0].code is expected
    assert "synthetic" not in warnings[0].message


def test_save_rejects_secret_values_and_invalid_limits(tmp_path):
    with pytest.raises(ValueError):
        PrivacySettings(max_tool_output_chars=49)
    with pytest.raises(ValueError):
        save_privacy_settings(PrivacySettings(workspace_allowlist=("C:\\work\\api_key=synthetic",)), tmp_path / "config.json")
    assert not (tmp_path / "config.json").exists()
