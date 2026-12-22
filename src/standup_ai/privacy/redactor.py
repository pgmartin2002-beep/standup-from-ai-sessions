"""Deterministic local secret detection and redaction."""

import re
from collections import defaultdict

from standup_ai.privacy.models import SecretCategory


_RULES = (
    (
        SecretCategory.PRIVATE_KEY,
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        lambda match: "[REDACTED:PRIVATE_KEY]",
    ),
    (
        SecretCategory.CONNECTION_STRING,
        re.compile(r"([a-z][a-z0-9+.-]*://[^/\s:@]+:)([^/\s@]+)(@)", re.IGNORECASE),
        lambda match: f"{match.group(1)}[REDACTED:CONNECTION_STRING]{match.group(3)}",
    ),
    (
        SecretCategory.BEARER_TOKEN,
        re.compile(r"(?i)\b(Bearer|Basic)\s+([A-Za-z0-9._~+/-]+=*)"),
        lambda match: f"{match.group(1)} [REDACTED:BEARER_TOKEN]",
    ),
    (
        SecretCategory.JWT,
        re.compile(r"\b(eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b"),
        lambda match: "[REDACTED:JWT]",
    ),
    (
        SecretCategory.API_KEY,
        re.compile(
            r"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
            r"sk-ant-[A-Za-z0-9_-]{16,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|"
            r"(?:AKIA|ASIA)[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|"
            r"AIza[0-9A-Za-z_-]{35})(?![A-Za-z0-9])"
        ),
        lambda match: "[REDACTED:API_KEY]",
    ),
    (
        SecretCategory.PASSWORD,
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|"
            r"auth[_-]?token|client[_-]?secret|private[_-]?key)\s*([:=])\s*"
            r"(?!\[REDACTED:)([\"']?)([^\s\"';,}]{6,})"
        ),
        lambda match: (
            f"{match.group(1)}{match.group(2)}"
            f"{match.group(3)}[REDACTED:"
            f"{'API_KEY' if re.sub(r'[_-]', '', match.group(1).casefold()) in {'apikey', 'accesstoken'} else 'PASSWORD'}]"
        ),
    ),
)


def redact_text(text: str) -> tuple[str, dict[SecretCategory, int]]:
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    counts: dict[SecretCategory, int] = defaultdict(int)
    redacted = text
    for category, pattern, replacement in _RULES:
        redacted, count = pattern.subn(replacement, redacted)
        counts[category] += count
    return redacted, {category: counts[category] for category in SecretCategory}


def contains_secret(text: str) -> bool:
    redacted, counts = redact_text(text)
    return redacted != text and any(counts.values())
