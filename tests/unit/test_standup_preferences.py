"""Unit tests for Spec 005 StandupPreferences persistence and secret rejection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from standup_ai.config import (
    StandupPreferences,
    load_standup_preferences,
    save_standup_preferences,
)
from standup_ai.draft.models import BlockKey, OutputFormat, StandupTemplate
from standup_ai.models import WarningCode


def test_standup_preferences_roundtrip_and_reset_to_default(tmp_path: Path) -> None:
    cfg_path = tmp_path / "standup_preferences.json"

    # Defaults when file does not exist
    loaded, warnings = load_standup_preferences(cfg_path)
    assert warnings == ()
    assert loaded.language == "en"
    assert loaded.output_format == OutputFormat.TEAMS
    assert loaded.custom_template is None

    # Save custom preferences + custom template
    custom_tpl = StandupTemplate(
        headings={
            BlockKey.COMPLETED_YESTERDAY: "Hecho ayer",
            BlockKey.PLANNED_TODAY: "Plan hoy",
            BlockKey.BLOCKERS: "Bloqueos",
            BlockKey.AI_NOTE: "Notas IA",
        },
        header="Daily",
    )
    prefs = StandupPreferences(
        language="es",
        output_format=OutputFormat.SLACK,
        custom_template=custom_tpl,
    )
    save_standup_preferences(prefs, cfg_path)

    reloaded, warnings2 = load_standup_preferences(cfg_path)
    assert warnings2 == ()
    assert reloaded == prefs

    # Reset to default template
    reset_prefs = StandupPreferences(language="es", output_format=OutputFormat.SLACK, custom_template=None)
    save_standup_preferences(reset_prefs, cfg_path)
    reloaded_reset, warnings3 = load_standup_preferences(cfg_path)
    assert warnings3 == ()
    assert reloaded_reset.custom_template is None


def test_standup_preferences_rejects_secrets_and_invalid_files(tmp_path: Path) -> None:
    cfg_path = tmp_path / "standup_preferences.json"

    # Secret value embedded in template header must be rejected on save
    secret_tpl = StandupTemplate(
        headings={
            BlockKey.COMPLETED_YESTERDAY: "Done",
            BlockKey.PLANNED_TODAY: "Today",
            BlockKey.BLOCKERS: "Blockers",
            BlockKey.AI_NOTE: "AI",
        },
        header="token ghp_123456789012345678901234567890123456",
    )
    with pytest.raises(ValueError, match="secret"):
        save_standup_preferences(StandupPreferences(custom_template=secret_tpl), cfg_path)

    # Secret key on disk produces SECRET_REJECTED_IN_CONFIG warning and safe defaults
    cfg_path.write_text(
        json.dumps({"language": "en", "api_key": "sk-secret-value"}),
        encoding="utf-8",
    )
    loaded, warnings = load_standup_preferences(cfg_path)
    assert loaded == StandupPreferences()
    assert warnings[0].code == WarningCode.SECRET_REJECTED_IN_CONFIG

    # Invalid template on disk produces INVALID_CONFIG_FILE warning and safe defaults
    cfg_path.write_text(
        json.dumps({"language": "en", "custom_template": {"headings": {"blockers": ""}}}),
        encoding="utf-8",
    )
    loaded2, warnings2 = load_standup_preferences(cfg_path)
    assert loaded2 == StandupPreferences()
    assert warnings2[0].code == WarningCode.INVALID_CONFIG_FILE
