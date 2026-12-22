"""Local transcript compaction and full-field secret redaction."""

from collections import Counter

from standup_ai.config import PrivacySettings
from standup_ai.models import EventKind, NormalizedSession, PlanItem
from standup_ai.privacy.models import (
    CompactedEvent,
    CompactedSession,
    CompactionStats,
    SecretCategory,
)
from standup_ai.privacy.redactor import redact_text


_TRUNCATION = "… [truncated]"


def _bounded(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    if limit <= len(_TRUNCATION):
        return _TRUNCATION[:limit], True
    return text[: limit - len(_TRUNCATION)] + _TRUNCATION, True


def _is_editing_call(event) -> bool:
    if event.kind is not EventKind.TOOL_CALL:
        return False
    name = (event.tool_name or "").casefold()
    return bool(event.target_paths) or any(
        verb in name for verb in ("write", "edit", "create", "delete", "patch", "rename")
    )


def _add_counts(target: Counter, source: dict[SecretCategory, int]) -> None:
    target.update({category: count for category, count in source.items() if count})


def compact_session(
    session: NormalizedSession,
    settings: PrivacySettings | None = None,
) -> CompactedSession:
    settings = settings or PrivacySettings()
    redaction_counts: Counter = Counter()
    truncated = False

    def redact(value: str) -> str:
        result, counts = redact_text(value)
        _add_counts(redaction_counts, counts)
        return result

    summary = redact(session.summary) if session.summary is not None else None
    plans = tuple(PlanItem(redact(item.text), item.completed) for item in session.plan_items)

    candidates: list[tuple[object, str, tuple[str, ...], str | None, bool]] = []
    original_chars = len(session.summary or "") + sum(len(item.text) for item in session.plan_items)
    for event in session.events:
        original_chars += len(event.text) + sum(len(path) for path in event.target_paths)
        if event.kind is EventKind.OTHER:
            continue
        text = redact(event.text)
        paths = tuple(redact(path) for path in event.target_paths)
        tool_name = redact(event.tool_name) if event.tool_name else None
        limit = (
            settings.max_tool_output_chars
            if event.kind is EventKind.TOOL_RESULT
            else settings.max_message_chars
            if event.kind in (EventKind.USER_MESSAGE, EventKind.ASSISTANT_MESSAGE)
            else len(text)
        )
        text, item_truncated = _bounded(text, limit)
        truncated |= item_truncated
        candidates.append((event, text, paths, tool_name, item_truncated))

    mandatory = [
        item
        for item in candidates
        if item[0].kind is EventKind.USER_MESSAGE or _is_editing_call(item[0])
    ]
    optional = [item for item in candidates if item not in mandatory]
    mandatory_chars = sum(len(item[1]) for item in mandatory)
    remaining = max(0, settings.max_session_chars - mandatory_chars)
    optional.sort(
        key=lambda item: (
            0 if item[0].kind is EventKind.ASSISTANT_MESSAGE else 1,
            -item[0].timestamp.timestamp(),
        )
    )
    retained = list(mandatory)
    for item in optional:
        if len(item[1]) <= remaining:
            retained.append(item)
            remaining -= len(item[1])
        elif remaining > 0:
            shortened, did_truncate = _bounded(item[1], remaining)
            if shortened:
                retained.append((item[0], shortened, item[2], item[3], item[4] or did_truncate))
                remaining = 0
                truncated = True
        else:
            truncated = True
    retained.sort(key=lambda item: item[0].timestamp)

    compacted_events = tuple(
        CompactedEvent(
            event_id=event.event_id,
            timestamp=event.timestamp,
            kind=event.kind,
            text=text,
            tool_name=tool_name,
            target_paths=paths,
            was_truncated=item_truncated,
        )
        for event, text, paths, tool_name, item_truncated in retained
    )
    edited_files = tuple(
        sorted(
            {path for event in compacted_events for path in event.target_paths},
            key=str.casefold,
        )
    )
    compacted_workspace = redact(session.workspace_path or "")
    compacted_source = redact(session.source_path)
    compacted_chars = (
        len(summary or "")
        + sum(len(item.text) for item in plans)
        + sum(
            len(event.text)
            + sum(len(path) for path in event.target_paths)
            + len(event.tool_name or "")
            for event in compacted_events
        )
        + sum(len(path) for path in edited_files)
    )
    all_categories = {category: int(redaction_counts[category]) for category in SecretCategory}
    return CompactedSession(
        session_id=session.session_id,
        agent=session.agent,
        workspace_path=compacted_workspace,
        source_path=compacted_source,
        summary=summary,
        plan_items=plans,
        events=compacted_events,
        edited_files=edited_files,
        compaction=CompactionStats(
            original_events=len(session.events),
            retained_events=len(compacted_events),
            dropped_events=len(session.events) - len(compacted_events),
            original_chars=original_chars,
            compacted_chars=compacted_chars,
            truncated=truncated,
        ),
        redaction_count=sum(all_categories.values()),
        redaction_counts_by_category=all_categories,
    )
