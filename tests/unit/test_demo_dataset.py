"""Unit tests for the bundled Spec 007 synthetic demo dataset."""

from __future__ import annotations

import json

from standup_ai.config import PrivacySettings
from standup_ai.demo import load_demo_dataset
from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.models import TimeWindow, TimeWindowMode
from standup_ai.privacy.pipeline import run_privacy_pipeline
from standup_ai.signals.models import EvidenceCategory
from standup_ai.signals.pipeline import enrich_sessions


def test_load_demo_dataset_has_bundled_paths_and_metadata() -> None:
    dataset = load_demo_dataset()
    assert dataset.claude_projects_dir.is_dir()
    assert dataset.copilot_home_dir.is_dir()
    assert dataset.default_allowlist == (
        r"C:\demo-workspace\acme-payments",
        r"C:\demo-workspace\acme-analytics",
        r"C:\demo-workspace\acme-platform",
        r"C:\demo-workspace\acme-ops",
    )
    assert dataset.default_denylist == (
        r"C:\demo-workspace\acme-payments\scratch-experiments",
    )
    assert len(dataset.git_snapshots) == 2
    assert len(dataset.optional_context.github_items) >= 2
    assert len(dataset.optional_context.jira_items) >= 2
    assert len(dataset.optional_context.calendar_items) >= 1


def test_demo_dataset_runs_privacy_pipeline_and_enrichment() -> None:
    dataset = load_demo_dataset()
    paths = SessionSourcePaths(
        claude_projects_dir=dataset.claude_projects_dir,
        copilot_home_dir=dataset.copilot_home_dir,
    )
    window = TimeWindow(
        start=dataset.reference_now.replace(day=18, hour=0, minute=0, second=0, microsecond=0),
        end=dataset.reference_now.replace(day=18, hour=23, minute=59, second=59, microsecond=0),
        mode=TimeWindowMode.PREVIOUS_WORKING_DAY,
        timezone="UTC",
    )
    privacy = PrivacySettings(
        workspace_allowlist=dataset.default_allowlist,
        workspace_denylist=dataset.default_denylist,
    )

    result = run_privacy_pipeline(
        time_window=window,
        settings=privacy,
        paths=paths,
    )
    assert all(w.code.value != "malformed_line" for w in result.warnings)
    agents = {str(s.agent.value if hasattr(s.agent, "value") else s.agent) for s in result.sessions}
    assert "claude_code" in agents
    assert "copilot_cli" in agents

    included_ids = {s.session_id for s in result.sessions}
    assert {
        "demo-claude-auth-412",
        "demo-copilot-auth-412",
        "demo-claude-data-108",
        "demo-copilot-plat-205",
        "demo-copilot-ops-99",
    } <= included_ids
    assert "demo-claude-scratch" not in included_ids
    assert "demo-claude-personal" not in included_ids
    assert result.omissions.total_omitted == 2

    # Synthetic secret is detected and redacted
    assert result.redactions.total_redactions >= 1
    all_text = "\n".join(
        ev.text for sess in result.sessions for ev in sess.events
    )
    assert "ghp_DemoFakeToken0123456789abcdefghijklm" not in all_text

    # All 4 evidence categories are represented
    enrichment = enrich_sessions(
        result,
        enable_local_git=True,
        external_merge_signals=dataset.external_merge_signals,
        git_snapshots_override=dataset.git_snapshots,
    )
    categories = {item.primary_category for item in enrichment.work_items}
    assert EvidenceCategory.APPLIED_VALIDATED in categories
    assert EvidenceCategory.APPLIED_PENDING_REVIEW in categories
    assert EvidenceCategory.PROPOSED_RESEARCH in categories
    assert EvidenceCategory.PROSE_INFERRED in categories
