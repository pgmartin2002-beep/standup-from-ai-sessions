from __future__ import annotations

import os
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace

from standup_ai.signals.models import EvidenceCategory, WorkItem

_CATEGORY_PRECEDENCE = {
    EvidenceCategory.APPLIED_VALIDATED: 0,
    EvidenceCategory.APPLIED_PENDING_REVIEW: 1,
    EvidenceCategory.PROPOSED_RESEARCH: 2,
    EvidenceCategory.PROSE_INFERRED: 3,
}


def _unique(values: Iterable[object]) -> tuple:
    return tuple(dict.fromkeys(values))


def _group_key(item: WorkItem) -> tuple[str, ...]:
    if item.ticket_key:
        return ("ticket", item.ticket_key.upper())
    workspace = item.workspace_paths[0] if item.workspace_paths else ""
    branch = item.branch_names[0] if item.branch_names else ""
    if workspace or branch:
        normalized = os.path.normcase(os.path.normpath(workspace)).casefold()
        return ("ticketless", normalized, branch.casefold())
    return ("id", item.work_item_id)


def _work_item_id(key: tuple[str, ...], item: WorkItem) -> str:
    if key[0] == "ticket":
        return f"ticket:{key[1]}"
    if key[0] == "id":
        return item.work_item_id
    workspace = re.sub(r"[^a-zA-Z0-9]+", "-", key[1]).strip("-").lower() or "workspace"
    branch = re.sub(r"[^a-zA-Z0-9]+", "-", key[2]).strip("-").lower() or "default"
    return f"ticketless:{workspace}:{branch}"


def deduplicate_work_items(items: Iterable[WorkItem]) -> tuple[WorkItem, ...]:
    grouped: dict[tuple[str, ...], list[WorkItem]] = defaultdict(list)
    for item in items:
        grouped[_group_key(item)].append(item)

    merged: list[WorkItem] = []
    for key, group in grouped.items():
        primary = min(
            (item.primary_category for item in group),
            key=_CATEGORY_PRECEDENCE.__getitem__,
        )
        starts = [item.first_activity_at for item in group if item.first_activity_at]
        ends = [item.last_activity_at for item in group if item.last_activity_at]
        first = min(starts) if starts else None
        last = max(ends) if ends else None
        ticket = group[0].ticket_key
        related = _unique(
            key
            for item in group
            for key in item.related_tickets
            if key != ticket
        )
        merged.append(
            replace(
                group[0],
                work_item_id=_work_item_id(key, group[0]),
                ticket_key=ticket,
                related_tickets=related,
                workspace_paths=_unique(path for item in group for path in item.workspace_paths),
                branch_names=_unique(branch for item in group for branch in item.branch_names),
                agents=_unique(agent for item in group for agent in item.agents),
                session_ids=_unique(session for item in group for session in item.session_ids),
                commits=_unique(commit for item in group for commit in item.commits),
                edited_files=_unique(path for item in group for path in item.edited_files),
                primary_category=primary,
                evidence=_unique(evidence for item in group for evidence in item.evidence),
                first_activity_at=first,
                last_activity_at=last,
            )
        )
    return tuple(sorted(merged, key=lambda item: item.work_item_id.casefold()))

