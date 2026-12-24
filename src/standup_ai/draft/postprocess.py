"""Deterministic post-processing and honesty guardrails for synthesized standup drafts."""

from __future__ import annotations

import re
from typing import Iterable

from standup_ai.draft.localization import (
    default_headings,
    empty_block_question,
    overflow_summary_text,
)
from standup_ai.draft.models import (
    BlockKey,
    DraftBlock,
    FormattedDraftItem,
    GenerationOptions,
    StandupTemplate,
)
from standup_ai.providers.models import (
    AiNoteItem,
    DraftItem,
    RedactedPayload,
    StandupSynthesisDraft,
)

CERTAINTY_RANK: dict[str, int] = {
    "prose_only": 0,
    "proposed_research": 1,
    "applied_pending_review": 2,
    "applied_validated": 3,
}

_RANK_TO_CATEGORY: dict[int, str] = {rank: cat for cat, rank in CERTAINTY_RANK.items()}

_PLACEHOLDER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^[-–—•*\s]*$"),
    re.compile(
        r"^(none|n/a|na|nothing|no\s+items?|no\s+blockers?(\s+reported|\s+identified|\s+found)?|"
        r"no\s+updates?|nothing\s+to\s+report|ninguno|ninguna|nada|"
        r"sin\s+bloqueos?(\s+reportados|\s+identificados)?|sin\s+novedades?|"
        r"no\s+hay\s+bloqueos?)\.?$",
        re.IGNORECASE,
    ),
)

_INFERRED_TAG_RE = re.compile(r"\s*\[inferred\]\s*", re.IGNORECASE)


def _is_placeholder_text(text: str) -> bool:
    cleaned = _INFERRED_TAG_RE.sub("", text).strip()
    if not cleaned:
        return True
    return any(pattern.match(cleaned) for pattern in _PLACEHOLDER_PATTERNS)


def _strip_inferred_marker(text: str) -> tuple[str, bool]:
    if _INFERRED_TAG_RE.search(text):
        cleaned = _INFERRED_TAG_RE.sub(" ", text).strip()
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        return cleaned, True
    return text.strip(), False


def _payload_certainty_ceilings(
    payload: RedactedPayload,
) -> tuple[dict[str, int], int | None]:
    """Compute max deterministic certainty rank per ticket_key and for ticketless items."""
    per_ticket: dict[str, int] = {}
    ticketless_max: int | None = None
    for item in payload.items:
        cat = item.evidence_category
        if cat is None or cat not in CERTAINTY_RANK:
            continue
        rank = CERTAINTY_RANK[cat]
        if item.ticket_key:
            key = item.ticket_key.strip().upper()
            per_ticket[key] = max(per_ticket.get(key, -1), rank)
        else:
            ticketless_max = rank if ticketless_max is None else max(ticketless_max, rank)
    return per_ticket, ticketless_max


def _enforce_evidence_ceiling(
    item: AiNoteItem,
    per_ticket_max: dict[str, int],
    ticketless_max: int | None,
) -> tuple[str, bool]:
    """Prevent LLM output from upgrading deterministic evidence certainty."""
    proposed_rank = CERTAINTY_RANK.get(item.evidence_category, 0)
    if item.ticket_key:
        key = item.ticket_key.strip().upper()
        if key in per_ticket_max:
            allowed_rank = per_ticket_max[key]
        else:
            # Ticket not backed by deterministic evidence in payload -> prose_only
            allowed_rank = 0
    else:
        allowed_rank = ticketless_max if ticketless_max is not None else 0

    final_rank = min(proposed_rank, allowed_rank)
    final_category = _RANK_TO_CATEGORY[final_rank]
    final_inferred = item.inferred or (final_category == "prose_only")
    return final_category, final_inferred


def _group_by_ticket(items: list[FormattedDraftItem]) -> list[FormattedDraftItem]:
    """Merge duplicate items sharing the same ticket_key within a block."""
    grouped: list[FormattedDraftItem] = []
    index_by_ticket: dict[str, int] = {}

    for item in items:
        if not item.ticket_key:
            grouped.append(item)
            continue

        norm_key = item.ticket_key.upper()
        if norm_key not in index_by_ticket:
            index_by_ticket[norm_key] = len(grouped)
            grouped.append(item)
            continue

        idx = index_by_ticket[norm_key]
        existing = grouped[idx]

        # Combine concise text without duplicating identical phrases
        if item.text.lower() in existing.text.lower():
            merged_text = existing.text
        elif existing.text.lower() in item.text.lower():
            merged_text = item.text
        else:
            base = existing.text.rstrip(". ")
            merged_text = f"{base}; {item.text}"

        # Combine links preserving order and deduplicating
        merged_links = tuple(dict.fromkeys((*existing.links, *item.links)))

        # Keep conservative certainty category when merging ai_note items
        merged_category = existing.evidence_category
        if existing.evidence_category and item.evidence_category:
            min_rank = min(
                CERTAINTY_RANK[existing.evidence_category],
                CERTAINTY_RANK[item.evidence_category],
            )
            merged_category = _RANK_TO_CATEGORY[min_rank]
        elif item.evidence_category:
            merged_category = item.evidence_category

        merged_inferred = existing.inferred or item.inferred or (merged_category == "prose_only")
        grouped[idx] = FormattedDraftItem(
            text=merged_text,
            ticket_key=existing.ticket_key,
            links=merged_links,
            evidence_category=merged_category,
            inferred=merged_inferred,
        )

    return grouped


def _cap_block_items(
    items: list[FormattedDraftItem],
    *,
    max_lines: int,
    language: str,
    is_ai_note: bool = False,
) -> tuple[FormattedDraftItem, ...]:
    """Enforce hard max_lines ceiling (<= 6) with concise overflow consolidation."""
    if len(items) <= max_lines:
        return tuple(items)
    if max_lines == 1:
        return (items[0],)

    kept = items[: max_lines - 1]
    omitted = items[max_lines - 1 :]
    summary = overflow_summary_text(len(omitted), language)
    if is_ai_note:
        min_rank = min(
            CERTAINTY_RANK.get(i.evidence_category or "prose_only", 0) for i in omitted
        )
        cat = _RANK_TO_CATEGORY[min_rank]
        overflow_item = FormattedDraftItem(
            text=summary,
            evidence_category=cat,
            inferred=(cat == "prose_only") or any(i.inferred for i in omitted),
        )
    else:
        overflow_item = FormattedDraftItem(text=summary, inferred=False)
    return tuple([*kept, overflow_item])


def _process_standard_items(
    raw_items: Iterable[DraftItem],
    *,
    force_inferred: bool = False,
) -> list[FormattedDraftItem]:
    processed: list[FormattedDraftItem] = []
    for raw in raw_items:
        if _is_placeholder_text(raw.text):
            continue
        cleaned_text, had_tag = _strip_inferred_marker(raw.text)
        if not cleaned_text:
            continue
        processed.append(
            FormattedDraftItem(
                text=cleaned_text,
                ticket_key=raw.ticket_key,
                inferred=raw.inferred or had_tag or force_inferred,
            )
        )
    return _group_by_ticket(processed)


def _process_ai_note_items(
    raw_items: Iterable[AiNoteItem],
    payload: RedactedPayload,
) -> list[FormattedDraftItem]:
    per_ticket_max, ticketless_max = _payload_certainty_ceilings(payload)
    processed: list[FormattedDraftItem] = []
    for raw in raw_items:
        if _is_placeholder_text(raw.text):
            continue
        cleaned_text, had_tag = _strip_inferred_marker(raw.text)
        if not cleaned_text:
            continue
        category, inferred = _enforce_evidence_ceiling(raw, per_ticket_max, ticketless_max)
        processed.append(
            FormattedDraftItem(
                text=cleaned_text,
                ticket_key=raw.ticket_key,
                evidence_category=category,
                inferred=inferred or had_tag,
            )
        )
    return _group_by_ticket(processed)


def postprocess_synthesis_draft(
    synthesis: StandupSynthesisDraft,
    payload: RedactedPayload,
    options: GenerationOptions,
    template: StandupTemplate | None = None,
) -> tuple[DraftBlock, ...]:
    """Convert raw LLM synthesis into 4 honesty-verified DraftBlocks."""
    headings = (
        dict(template.headings)
        if template is not None
        else default_headings(options.language)
    )
    max_lines = options.max_lines_per_block

    completed_items = _cap_block_items(
        _process_standard_items(synthesis.completed_yesterday),
        max_lines=max_lines,
        language=options.language,
    )
    planned_items = _cap_block_items(
        _process_standard_items(synthesis.planned_today),
        max_lines=max_lines,
        language=options.language,
    )
    blocker_items = _cap_block_items(
        _process_standard_items(
            synthesis.blockers_approvals_decisions,
            force_inferred=options.only_local_sessions,
        ),
        max_lines=max_lines,
        language=options.language,
    )
    ai_items = _cap_block_items(
        _process_ai_note_items(synthesis.ai_specific_notes, payload),
        max_lines=max_lines,
        language=options.language,
        is_ai_note=True,
    )

    block_map: dict[BlockKey, tuple[FormattedDraftItem, ...]] = {
        BlockKey.COMPLETED_YESTERDAY: completed_items,
        BlockKey.PLANNED_TODAY: planned_items,
        BlockKey.BLOCKERS: blocker_items,
        BlockKey.AI_NOTE: ai_items,
    }

    order = template.block_order if template is not None else tuple(block_map.keys())
    blocks: list[DraftBlock] = []
    for key in order:
        items = block_map[key]
        blocks.append(
            DraftBlock(
                key=key,
                heading=headings[key],
                items=items,
                empty_question=empty_block_question(key, options.language) if not items else None,
            )
        )
    return tuple(blocks)
