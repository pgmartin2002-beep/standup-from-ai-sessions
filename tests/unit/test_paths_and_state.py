from datetime import datetime, timezone
from pathlib import Path

from standup_ai.ingestion.paths import normalize_workspace_path, resolve_default_paths
from standup_ai.models import WarningCode
from standup_ai.state import _default_state_path, load_last_generated_at, save_last_generated_at


def test_path_resolution_honors_userprofile_copilot_home_and_overrides():
    paths = resolve_default_paths(env={"USERPROFILE": r"C:\Users\Example", "COPILOT_HOME": r"D:\Copilot"})
    assert str(paths.claude_projects_dir).endswith(r"C:\Users\Example\.claude\projects")
    assert str(paths.copilot_home_dir).endswith(r"D:\Copilot")
    custom = resolve_default_paths(r"%USERPROFILE%\sessions", r"%USERPROFILE%\custom", {"USERPROFILE": r"C:\Users\Example"})
    assert str(custom.claude_projects_dir).endswith(r"C:\Users\Example\sessions")
    assert str(custom.copilot_home_dir).endswith(r"C:\Users\Example\custom")


def test_workspace_normalization_handles_windows_separators_and_drive_case():
    assert normalize_workspace_path(r"c:/work\project") == r"C:\work\project"


def test_state_round_trip_stores_only_utc_timestamp(tmp_path):
    state_file = tmp_path / "state.json"
    timestamp = datetime(2026, 12, 22, 10, 30, tzinfo=timezone.utc)
    assert save_last_generated_at(timestamp, state_file) == state_file
    assert state_file.read_text(encoding="utf-8") == '{"last_generated_at": "2026-12-22T10:30:00+00:00"}'
    assert load_last_generated_at(state_file) == (timestamp, None)


def test_state_missing_and_corrupt_files_are_nonfatal(tmp_path):
    missing = tmp_path / "missing.json"
    assert load_last_generated_at(missing) == (None, None)
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("not json", encoding="utf-8")
    timestamp, warning = load_last_generated_at(corrupt)
    assert timestamp is None
    assert warning is not None and warning.code is WarningCode.INVALID_STATE_FILE


def test_state_rejects_naive_timestamp(tmp_path):
    import pytest

    with pytest.raises(ValueError, match="timezone-aware"):
        save_last_generated_at(datetime(2026, 12, 22), tmp_path / "state.json")


def test_default_state_paths_use_appdata_and_xdg_config(tmp_path):
    windows_path = _default_state_path("nt", {"APPDATA": r"C:\Users\Example\AppData\Roaming"}, tmp_path)
    assert str(windows_path).replace("/", "\\").endswith(
        r"C:\Users\Example\AppData\Roaming\standup-from-ai-sessions\state.json"
    )
    posix_path = _default_state_path("posix", {"XDG_CONFIG_HOME": "/tmp/user-config"}, tmp_path)
    assert posix_path == Path("/tmp/user-config/standup-from-ai-sessions/state.json")
    fallback = _default_state_path("posix", {}, tmp_path)
    assert fallback == tmp_path / ".config" / "standup-from-ai-sessions" / "state.json"
