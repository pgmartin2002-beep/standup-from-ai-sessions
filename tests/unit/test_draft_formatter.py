"""Unit tests for Spec 005 Slack mrkdwn and Microsoft Teams Markdown formatting."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from standup_ai.draft.formatter import format_link, render_standup
from standup_ai.draft.localization import default_template
from standup_ai.draft.models import (
    BlockKey,
    DraftBlock,
    DraftLink,
    FormattedDraftItem,
    OutputFormat,
    StandupDraft,
    StandupTemplate,
)
from standup_ai.providers.models import ProviderId


def _build_sample_draft(language: str = "en") -> StandupDraft:
    tpl = default_template(language)
    blocks = (
        DraftBlock(
            key=BlockKey.COMPLETED_YESTERDAY,
            heading=tpl.headings[BlockKey.COMPLETED_YESTERDAY],
            items=(
                FormattedDraftItem(
                    text="Login migration: [PR #45](https://github.com/org/repo/pull/45) merged.",
                    ticket_key="PROJ-123",
                ),
                FormattedDraftItem(
                    text="Checked [broken link](not-a-url) and [empty]() safely.",
                    ticket_key="PROJ-130",
                    links=(DraftLink(label="Ticket", url="https://jira.example.com/browse/PROJ-130"),),
                ),
            ),
        ),
        DraftBlock(
            key=BlockKey.PLANNED_TODAY,
            heading=tpl.headings[BlockKey.PLANNED_TODAY],
            items=(
                FormattedDraftItem(
                    text="Reporting endpoint (in progress).",
                    ticket_key="PROJ-134",
                ),
            ),
        ),
        DraftBlock(
            key=BlockKey.BLOCKERS,
            heading=tpl.headings[BlockKey.BLOCKERS],
            items=(),
            empty_question="Any blockers, approvals, or decisions needed from engineering mgmt?",
        ),
        DraftBlock(
            key=BlockKey.AI_NOTE,
            heading=tpl.headings[BlockKey.AI_NOTE],
            items=(
                FormattedDraftItem(
                    text="Agent refactored auth module",
                    ticket_key="PROJ-123",
                    evidence_category="applied_validated",
                    inferred=False,
                ),
                FormattedDraftItem(
                    text="Proposed rotating refresh tokens",
                    evidence_category="prose_only",
                    inferred=True,
                ),
            ),
        ),
    )
    return StandupDraft(
        blocks=blocks,
        language=language,
        output_format=OutputFormat.TEAMS,
        template=tpl,
        editable_text="",
        generated_at=datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc),
        provider_id=ProviderId.COPILOT_CLI,
        model="gpt-5",
    )


def test_format_link_handles_slack_teams_special_chars_and_invalid_urls() -> None:
    assert (
        format_link("PR <45> & fix", "https://github.com/org/repo/pull/45", OutputFormat.SLACK)
        == "<https://github.com/org/repo/pull/45|PR &lt;45&gt; &amp; fix>"
    )
    assert (
        format_link("PR [45]", "https://github.com/org/repo/pull/45", OutputFormat.TEAMS)
        == r"[PR \[45\]](https://github.com/org/repo/pull/45)"
    )
    assert format_link("Broken", "javascript:alert(1)", OutputFormat.SLACK) == "Broken"
    assert format_link("Missing", None, OutputFormat.TEAMS) == "Missing"


def test_render_slack_and_teams_and_instant_switching() -> None:
    draft = _build_sample_draft("en")

    t0 = time.perf_counter()
    slack = draft.render(OutputFormat.SLACK)
    teams = draft.render(OutputFormat.TEAMS)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    # Instantaneous format switching (< 50 ms) with zero LLM calls
    assert elapsed_ms < 50.0

    # Slack mrkdwn checks
    assert "*Completed yesterday*" in slack
    assert "**Completed yesterday**" not in slack
    assert "<https://github.com/org/repo/pull/45|PR #45>" in slack
    assert "<https://jira.example.com/browse/PROJ-130|Ticket>" in slack
    assert "broken link" in slack and "not-a-url" not in slack
    assert "_Any blockers, approvals, or decisions needed from engineering mgmt?_" in slack
    assert "(applied & validated)" in slack
    assert "(prose-only, [inferred])" in slack

    # Teams Markdown checks
    assert "**Completed yesterday**" in teams
    assert "[PR #45](https://github.com/org/repo/pull/45)" in teams
    assert "[Ticket](https://jira.example.com/browse/PROJ-130)" in teams
    assert "broken link" in teams and "not-a-url" not in teams
    assert "_Any blockers, approvals, or decisions needed from engineering mgmt?_" in teams


def test_custom_template_applies_order_headings_header_and_footer() -> None:
    draft = _build_sample_draft("en")
    custom = StandupTemplate(
        headings={
            BlockKey.COMPLETED_YESTERDAY: "Done",
            BlockKey.PLANNED_TODAY: "Next",
            BlockKey.BLOCKERS: "Impediments",
            BlockKey.AI_NOTE: "Agent Notes",
        },
        block_order=(
            BlockKey.AI_NOTE,
            BlockKey.COMPLETED_YESTERDAY,
            BlockKey.PLANNED_TODAY,
            BlockKey.BLOCKERS,
        ),
        header="Morning update",
        footer="-- reviewed",
    )

    rendered = render_standup(draft, OutputFormat.SLACK, template=custom)
    assert rendered.startswith("Morning update\n\n*Agent Notes*")
    assert rendered.endswith("-- reviewed")
    assert rendered.index("*Agent Notes*") < rendered.index("*Done*") < rendered.index("*Next*") < rendered.index("*Impediments*")
