"""Immutable domain models for standup draft generation and formatting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from types import MappingProxyType
from typing import Mapping
from urllib.parse import urlparse

from standup_ai.providers.constants import VALID_EVIDENCE_CATEGORIES
from standup_ai.providers.models import ProviderId

MAX_LINES_PER_BLOCK = 6


class TemplateValidationError(ValueError):
    """Raised when a custom StandupTemplate violates required structure or headings."""


class BlockKey(str, Enum):
    COMPLETED_YESTERDAY = "completed_yesterday"
    PLANNED_TODAY = "planned_today"
    BLOCKERS = "blockers"
    AI_NOTE = "ai_note"


ALL_BLOCK_KEYS: tuple[BlockKey, ...] = (
    BlockKey.COMPLETED_YESTERDAY,
    BlockKey.PLANNED_TODAY,
    BlockKey.BLOCKERS,
    BlockKey.AI_NOTE,
)


class OutputFormat(str, Enum):
    SLACK = "slack"
    TEAMS = "teams"


def validate_http_url(url: str | None) -> str | None:
    """Return a trimmed http/https URL if valid, otherwise None."""
    if not url or not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    if any(ch.isspace() for ch in cleaned):
        return None
    return cleaned


@dataclass(frozen=True)
class DraftLink:
    label: str
    url: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("DraftLink.label must be a non-empty string")
        object.__setattr__(self, "label", self.label.strip())
        object.__setattr__(self, "url", validate_http_url(self.url))


@dataclass(frozen=True)
class FormattedDraftItem:
    text: str
    ticket_key: str | None = None
    links: tuple[DraftLink, ...] = ()
    evidence_category: str | None = None
    inferred: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("FormattedDraftItem.text must be a non-empty string")
        cleaned_text = self.text.strip()
        if cleaned_text.startswith("- "):
            cleaned_text = cleaned_text[2:].strip()
        if not cleaned_text:
            raise ValueError("FormattedDraftItem.text must be a non-empty string")
        object.__setattr__(self, "text", cleaned_text)

        if self.ticket_key is not None:
            tk = self.ticket_key.strip()
            object.__setattr__(self, "ticket_key", tk if tk else None)

        if self.evidence_category is not None:
            if self.evidence_category not in VALID_EVIDENCE_CATEGORIES:
                raise ValueError(
                    f"evidence_category must be one of {sorted(VALID_EVIDENCE_CATEGORIES)}"
                )
            if self.evidence_category == "prose_only" and not self.inferred:
                object.__setattr__(self, "inferred", True)

        if not isinstance(self.links, tuple):
            object.__setattr__(self, "links", tuple(self.links))


@dataclass(frozen=True)
class DraftBlock:
    key: BlockKey
    heading: str
    items: tuple[FormattedDraftItem, ...] = ()
    empty_question: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.key, BlockKey):
            raise ValueError("DraftBlock.key must be a BlockKey")
        if not isinstance(self.heading, str) or not self.heading.strip():
            raise ValueError("DraftBlock.heading must be a non-empty string")
        object.__setattr__(self, "heading", self.heading.strip())

        if not isinstance(self.items, tuple):
            object.__setattr__(self, "items", tuple(self.items))
        if len(self.items) > MAX_LINES_PER_BLOCK:
            raise ValueError(
                f"DraftBlock '{self.key.value}' cannot exceed {MAX_LINES_PER_BLOCK} items"
            )
        if self.key == BlockKey.AI_NOTE:
            for item in self.items:
                if item.evidence_category is None:
                    raise ValueError(
                        "Items in the ai_note block must specify an evidence_category"
                    )
        if len(self.items) == 0:
            if not isinstance(self.empty_question, str) or not self.empty_question.strip():
                raise ValueError(
                    f"Empty DraftBlock '{self.key.value}' must include a non-empty empty_question"
                )
            object.__setattr__(self, "empty_question", self.empty_question.strip())
        elif self.empty_question is not None:
            eq = self.empty_question.strip()
            object.__setattr__(self, "empty_question", eq if eq else None)


@dataclass(frozen=True)
class StandupTemplate:
    headings: Mapping[BlockKey, str]
    block_order: tuple[BlockKey, ...] = ALL_BLOCK_KEYS
    header: str | None = None
    footer: str | None = None

    def __post_init__(self) -> None:
        order = tuple(
            k if isinstance(k, BlockKey) else BlockKey(k) for k in self.block_order
        )
        if len(order) != len(ALL_BLOCK_KEYS) or set(order) != set(ALL_BLOCK_KEYS):
            missing = [k.value for k in ALL_BLOCK_KEYS if k not in order]
            raise TemplateValidationError(
                f"Template block_order must include all four required blocks exactly once"
                + (f" (missing: {', '.join(missing)})" if missing else "")
            )
        object.__setattr__(self, "block_order", order)

        if not isinstance(self.headings, Mapping):
            raise TemplateValidationError("Template headings must be a mapping of BlockKey to non-empty strings")

        normalized_headings: dict[BlockKey, str] = {}
        for raw_key, raw_heading in self.headings.items():
            try:
                key = raw_key if isinstance(raw_key, BlockKey) else BlockKey(raw_key)
            except ValueError as exc:
                raise TemplateValidationError(f"Unknown template block key: {raw_key!r}") from exc
            if not isinstance(raw_heading, str) or not raw_heading.strip():
                raise TemplateValidationError(
                    f"Template heading for block '{key.value}' must be a non-empty string"
                )
            normalized_headings[key] = raw_heading.strip()

        missing_headings = [k.value for k in ALL_BLOCK_KEYS if k not in normalized_headings]
        if missing_headings:
            raise TemplateValidationError(
                f"Template headings missing required blocks: {', '.join(missing_headings)}"
            )
        object.__setattr__(self, "headings", MappingProxyType(normalized_headings))

        if self.header is not None:
            h = self.header.strip()
            object.__setattr__(self, "header", h if h else None)
        if self.footer is not None:
            f = self.footer.strip()
            object.__setattr__(self, "footer", f if f else None)

    def to_dict(self) -> dict[str, object]:
        return {
            "headings": {k.value: self.headings[k] for k in ALL_BLOCK_KEYS},
            "block_order": [k.value for k in self.block_order],
            "header": self.header,
            "footer": self.footer,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "StandupTemplate":
        if not isinstance(data, Mapping):
            raise TemplateValidationError("Template payload must be a JSON object")
        raw_headings = data.get("headings")
        if not isinstance(raw_headings, Mapping):
            raise TemplateValidationError("Template 'headings' must be an object mapping block keys to titles")
        raw_order = data.get("block_order", [k.value for k in ALL_BLOCK_KEYS])
        if not isinstance(raw_order, (list, tuple)):
            raise TemplateValidationError("Template 'block_order' must be a list of block keys")
        try:
            order = tuple(BlockKey(item) for item in raw_order)
        except ValueError as exc:
            raise TemplateValidationError(f"Invalid block key in block_order: {exc}") from exc
        header = data.get("header")
        footer = data.get("footer")
        if header is not None and not isinstance(header, str):
            raise TemplateValidationError("Template 'header' must be a string or null")
        if footer is not None and not isinstance(footer, str):
            raise TemplateValidationError("Template 'footer' must be a string or null")
        return cls(headings=raw_headings, block_order=order, header=header, footer=footer)


def validate_template(template: StandupTemplate) -> StandupTemplate:
    """Validate and return a StandupTemplate, raising TemplateValidationError if invalid."""
    if not isinstance(template, StandupTemplate):
        raise TemplateValidationError("Expected a StandupTemplate instance")
    return StandupTemplate(
        headings=dict(template.headings),
        block_order=template.block_order,
        header=template.header,
        footer=template.footer,
    )


@dataclass(frozen=True)
class GenerationOptions:
    language: str = "en"
    output_format: OutputFormat = OutputFormat.TEAMS
    template: StandupTemplate | None = None
    max_lines_per_block: int = MAX_LINES_PER_BLOCK
    only_local_sessions: bool = True
    record_timestamp: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.language, str) or not self.language.strip():
            raise ValueError("GenerationOptions.language must be a non-empty string")
        object.__setattr__(self, "language", self.language.strip())

        if not isinstance(self.output_format, OutputFormat):
            object.__setattr__(self, "output_format", OutputFormat(self.output_format))

        if (
            isinstance(self.max_lines_per_block, bool)
            or not isinstance(self.max_lines_per_block, int)
            or self.max_lines_per_block < 1
            or self.max_lines_per_block > MAX_LINES_PER_BLOCK
        ):
            raise ValueError(
                f"GenerationOptions.max_lines_per_block must be an integer between 1 and {MAX_LINES_PER_BLOCK}"
            )

        if self.template is not None:
            validate_template(self.template)


@dataclass(frozen=True)
class StandupDraft:
    blocks: tuple[DraftBlock, ...]
    language: str
    output_format: OutputFormat
    template: StandupTemplate
    editable_text: str
    generated_at: datetime
    provider_id: ProviderId
    model: str | None = None
    elapsed_ms: int = 0
    within_budget: bool = True
    residual_secrets_masked: int = 0
    _blocks_by_key: Mapping[BlockKey, DraftBlock] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        blocks_tuple = tuple(self.blocks)
        keys = [b.key for b in blocks_tuple]
        if len(blocks_tuple) != len(ALL_BLOCK_KEYS) or set(keys) != set(ALL_BLOCK_KEYS):
            raise ValueError("StandupDraft.blocks must contain all four required blocks exactly once")
        object.__setattr__(self, "blocks", blocks_tuple)
        object.__setattr__(
            self, "_blocks_by_key", MappingProxyType({b.key: b for b in blocks_tuple})
        )
        if self.generated_at.tzinfo is None or self.generated_at.utcoffset() is None:
            raise ValueError("StandupDraft.generated_at must be timezone-aware")
        object.__setattr__(self, "generated_at", self.generated_at.astimezone(timezone.utc))

    def get_block(self, key: BlockKey) -> DraftBlock:
        return self._blocks_by_key[key]

    def render(
        self,
        output_format: OutputFormat,
        template: StandupTemplate | None = None,
    ) -> str:
        """Deterministically re-render this draft into Slack or Teams format without calling any LLM."""
        from standup_ai.draft.formatter import render_standup

        return render_standup(self, output_format=output_format, template=template)
