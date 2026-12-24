"""Strict standup prompt construction and WorkItem-to-RedactedPayload bridging."""

from __future__ import annotations

from typing import Sequence

from standup_ai.draft.models import GenerationOptions
from standup_ai.providers.constants import VALID_EVIDENCE_CATEGORIES
from standup_ai.providers.models import RedactedPayload, RedactedWorkItem, SynthesisRequest
from standup_ai.signals.models import EvidenceCategory, WorkItem


def normalize_evidence_category(category: EvidenceCategory | str | None) -> str | None:
    """Normalize Spec 003 EvidenceCategory values to Spec 004 VALID_EVIDENCE_CATEGORIES."""
    if category is None:
        return None
    raw = category.value if isinstance(category, EvidenceCategory) else str(category).strip()
    if raw == "prose_inferred":
        return "prose_only"
    if raw not in VALID_EVIDENCE_CATEGORIES:
        raise ValueError(f"Unsupported evidence category: {category!r}")
    return raw


def build_redacted_payload_from_work_items(
    work_items: Sequence[WorkItem],
    *,
    window_start_iso: str,
    window_end_iso: str,
    source_session_count: int = 0,
    omitted_session_count: int = 0,
) -> RedactedPayload:
    """Convert Spec 003 WorkItems into a Spec 004 RedactedPayload preserving deterministic signals."""
    redacted_items: list[RedactedWorkItem] = []
    for item in work_items:
        signals: list[str] = []
        for branch in item.branch_names:
            signals.append(f"branch:{branch}")
        for edited in item.edited_files:
            signals.append(f"edited:{edited}")
        for commit in item.commits:
            if commit.pushed is False:
                signals.append(f"unpushed_commit:{commit.short_sha}")
            else:
                signals.append(f"commit:{commit.short_sha}")

        summary_parts: list[str] = []
        for ev in item.evidence:
            summary_parts.append(ev.summary)
            for plan_item in ev.unchecked_plan_items:
                signals.append(f"unchecked_plan:{plan_item}")
            for pr_ref in ev.pr_references:
                signals.append(f"pr:{pr_ref}")

        summary = "; ".join(dict.fromkeys(p.strip() for p in summary_parts if p and p.strip()))
        if not summary:
            summary = f"Work on {item.ticket_key}" if item.ticket_key else f"Work item {item.work_item_id}"

        workspace = item.workspace_paths[0] if item.workspace_paths else None
        timestamp_iso = item.last_activity_at.isoformat() if item.last_activity_at else None

        redacted_items.append(
            RedactedWorkItem(
                summary=summary,
                workspace=workspace,
                ticket_key=item.ticket_key,
                evidence_category=normalize_evidence_category(item.primary_category),
                signals=tuple(dict.fromkeys(signals)),
                timestamp_iso=timestamp_iso,
            )
        )

    return RedactedPayload(
        items=tuple(redacted_items),
        window_start_iso=window_start_iso,
        window_end_iso=window_end_iso,
        redacted=True,
        source_session_count=source_session_count,
        omitted_session_count=omitted_session_count,
    )


def build_standup_instructions(options: GenerationOptions) -> str:
    """Build strict honesty, grouping, sparse-source, and localization instructions."""
    lines = [
        "Follow these mandatory standup drafting rules:",
        f"1. Write all human-readable prose strictly in language '{options.language}', independent of the language used inside the sessions.",
        "2. Preserve exact ticket keys (e.g., PROJ-123), branch/file/code identifiers, URLs, and the literal '[inferred]' tag without translating them.",
        f"3. Target at most 5 concise bullet items per block (hard maximum: {options.max_lines_per_block}).",
        "4. Group work by ticket key rather than listing individual commits or raw sessions; merge overlapping work on the same ticket into one item.",
        "5. In 'ai_specific_notes', split what agents applied (applied_validated vs. applied_pending_review) from proposed/research work, ticketless investigations, discarded options, and prose-only suggestions.",
        "6. Preserve deterministic evidence_category values from the payload; NEVER upgrade an item to a higher certainty category than its signals support.",
        "7. Mark any prose-only deduction with inferred=true (and evidence_category='prose_only' in ai_specific_notes).",
        "8. If there is no supporting evidence for a block, return an empty JSON array [] for that block. NEVER invent items or emit placeholder text like 'None' or 'N/A'.",
    ]
    if options.only_local_sessions:
        lines.extend(
            [
                "9. Local-sessions-only mode is active (no Jira/GitHub/Calendar sources):",
                "   - Propose 'planned_today' ONLY from unchecked plan items and unfinished branches present in the payload.",
                "   - Propose 'blockers_approvals_decisions' ONLY from explicit blocker, approval, or engineering-management decision statements in the sessions, and ALWAYS set inferred=true on them.",
            ]
        )
    return "\n".join(lines)


def build_synthesis_request(
    payload: RedactedPayload,
    options: GenerationOptions,
) -> SynthesisRequest:
    """Build a Spec 004 SynthesisRequest configured with Spec 005 honesty rules."""
    return SynthesisRequest(
        payload=payload,
        language=options.language,
        max_lines_per_block=options.max_lines_per_block,
        custom_instructions=build_standup_instructions(options),
    )
