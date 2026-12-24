"""Unit tests for Spec 005 draft models, link validation, and StandupTemplate validation."""

from __future__ import annotations

import pytest

from standup_ai.draft.localization import default_template
from standup_ai.draft.models import (
    ALL_BLOCK_KEYS,
    BlockKey,
    DraftBlock,
    DraftLink,
    FormattedDraftItem,
    GenerationOptions,
    OutputFormat,
    StandupTemplate,
    TemplateValidationError,
    validate_http_url,
    validate_template,
)


def test_validate_http_url_accepts_valid_and_rejects_malformed() -> None:
    assert validate_http_url("https://github.com/org/repo/pull/45") == "https://github.com/org/repo/pull/45"
    assert validate_http_url("  http://example.com/issue/1  ") == "http://example.com/issue/1"
    assert validate_http_url("") is None
    assert validate_http_url("   ") is None
    assert validate_http_url("javascript:alert(1)") is None
    assert validate_http_url("ftp://files.example.com/a") is None
    assert validate_http_url("not-a-url") is None
    assert validate_http_url("https://example.com/has space") is None


def test_draft_link_degrades_invalid_url_to_none() -> None:
    link = DraftLink(label="PR #45", url="not-a-valid-url")
    assert link.label == "PR #45"
    assert link.url is None

    with pytest.raises(ValueError, match="non-empty"):
        DraftLink(label="   ", url="https://example.com")


def test_formatted_draft_item_enforces_prose_only_inferred() -> None:
    item = FormattedDraftItem(
        text="- Proposed rotating refresh tokens",
        evidence_category="prose_only",
        inferred=False,
    )
    assert item.text == "Proposed rotating refresh tokens"
    assert item.inferred is True


def test_draft_block_enforces_max_6_lines_and_empty_question() -> None:
    too_many = tuple(FormattedDraftItem(text=f"Item {i}") for i in range(7))
    with pytest.raises(ValueError, match="cannot exceed 6"):
        DraftBlock(key=BlockKey.COMPLETED_YESTERDAY, heading="Done", items=too_many)

    with pytest.raises(ValueError, match="empty_question"):
        DraftBlock(key=BlockKey.BLOCKERS, heading="Blockers", items=(), empty_question="")

    with pytest.raises(ValueError, match="evidence_category"):
        DraftBlock(
            key=BlockKey.AI_NOTE,
            heading="AI",
            items=(FormattedDraftItem(text="Missing category"),),
        )


def test_standup_template_validation_and_roundtrip() -> None:
    custom = StandupTemplate(
        headings={
            BlockKey.COMPLETED_YESTERDAY: "Yesterday",
            BlockKey.PLANNED_TODAY: "Today",
            BlockKey.BLOCKERS: "Needs Help",
            BlockKey.AI_NOTE: "AI Summary",
        },
        block_order=(
            BlockKey.AI_NOTE,
            BlockKey.COMPLETED_YESTERDAY,
            BlockKey.PLANNED_TODAY,
            BlockKey.BLOCKERS,
        ),
        header="Daily Standup",
        footer="Edited by dev",
    )
    validated = validate_template(custom)
    restored = StandupTemplate.from_dict(validated.to_dict())
    assert restored == validated
    assert restored.block_order[0] == BlockKey.AI_NOTE


def test_standup_template_rejects_missing_blocks_or_empty_headings() -> None:
    with pytest.raises(TemplateValidationError, match="all four required blocks"):
        StandupTemplate(
            headings=default_template("en").headings,
            block_order=(BlockKey.COMPLETED_YESTERDAY, BlockKey.PLANNED_TODAY, BlockKey.BLOCKERS),
        )

    bad_headings = dict(default_template("en").headings)
    bad_headings[BlockKey.BLOCKERS] = "   "
    with pytest.raises(TemplateValidationError, match="non-empty string"):
        StandupTemplate(headings=bad_headings, block_order=ALL_BLOCK_KEYS)

    partial_headings = {BlockKey.COMPLETED_YESTERDAY: "Done"}
    with pytest.raises(TemplateValidationError, match="missing required blocks"):
        StandupTemplate(headings=partial_headings, block_order=ALL_BLOCK_KEYS)


def test_generation_options_validation() -> None:
    opts = GenerationOptions()
    assert opts.language == "en"
    assert opts.output_format == OutputFormat.TEAMS
    assert opts.max_lines_per_block == 6
    assert opts.only_local_sessions is True

    with pytest.raises(ValueError, match="between 1 and 6"):
        GenerationOptions(max_lines_per_block=7)

    with pytest.raises(ValueError, match="non-empty"):
        GenerationOptions(language="   ")
