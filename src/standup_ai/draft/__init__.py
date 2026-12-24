"""Standup draft generation, deterministic honesty post-processing, and Slack/Teams formatting."""

from standup_ai.draft.formatter import format_link, render_block, render_standup
from standup_ai.draft.generator import generate_standup_draft
from standup_ai.draft.localization import (
    default_headings,
    default_template,
    empty_block_question,
    evidence_label,
    normalize_language_code,
)
from standup_ai.draft.models import (
    ALL_BLOCK_KEYS,
    MAX_LINES_PER_BLOCK,
    BlockKey,
    DraftBlock,
    DraftLink,
    FormattedDraftItem,
    GenerationOptions,
    OutputFormat,
    StandupDraft,
    StandupTemplate,
    TemplateValidationError,
    validate_http_url,
    validate_template,
)
from standup_ai.draft.postprocess import CERTAINTY_RANK, postprocess_synthesis_draft
from standup_ai.draft.prompt_builder import (
    build_redacted_payload_from_work_items,
    build_standup_instructions,
    build_synthesis_request,
    normalize_evidence_category,
)

__all__ = [
    "ALL_BLOCK_KEYS",
    "CERTAINTY_RANK",
    "MAX_LINES_PER_BLOCK",
    "BlockKey",
    "DraftBlock",
    "DraftLink",
    "FormattedDraftItem",
    "GenerationOptions",
    "OutputFormat",
    "StandupDraft",
    "StandupTemplate",
    "TemplateValidationError",
    "build_redacted_payload_from_work_items",
    "build_standup_instructions",
    "build_synthesis_request",
    "default_headings",
    "default_template",
    "empty_block_question",
    "evidence_label",
    "format_link",
    "generate_standup_draft",
    "normalize_evidence_category",
    "normalize_language_code",
    "postprocess_synthesis_draft",
    "render_block",
    "render_standup",
    "validate_http_url",
    "validate_template",
]
