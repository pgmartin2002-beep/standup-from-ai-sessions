from __future__ import annotations

import re
from collections.abc import Iterable

from standup_ai.signals.models import GitCommitInfo

DEFAULT_TICKET_PATTERN = r"\b([A-Z][A-Z0-9]{1,9}-\d+)\b"
_NON_TICKETS = {"AES-256", "HTTP-2", "ISO-8601", "SHA-256", "TLS-1", "UTF-8"}


def extract_ticket_keys(text: str, pattern: str = DEFAULT_TICKET_PATTERN) -> tuple[str, ...]:
    matches = re.findall(pattern, text)
    keys: list[str] = []
    for match in matches:
        key = match[0] if isinstance(match, tuple) else match
        normalized = key.upper()
        if normalized not in _NON_TICKETS and normalized not in keys:
            keys.append(normalized)
    return tuple(keys)


def match_session_ticket(
    branch_name: str | None,
    prompt_text: str,
    commits: Iterable[GitCommitInfo],
    pattern: str = DEFAULT_TICKET_PATTERN,
) -> tuple[str | None, tuple[str, ...]]:
    branch_keys = extract_ticket_keys(branch_name or "", pattern)
    prompt_keys = extract_ticket_keys(prompt_text, pattern)
    commit_keys = tuple(
        key
        for commit in commits
        for key in (*commit.ticket_keys, *extract_ticket_keys(commit.subject, pattern))
    )
    primary = next(
        iter(branch_keys or prompt_keys or tuple(dict.fromkeys(commit_keys))),
        None,
    )
    related = tuple(
        key
        for key in dict.fromkeys((*branch_keys, *prompt_keys, *commit_keys))
        if key != primary
    )
    return primary, related

