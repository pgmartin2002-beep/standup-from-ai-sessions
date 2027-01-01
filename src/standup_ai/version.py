"""Canonical package version and changelog release-notes helpers."""

from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path

PACKAGE_NAME = "standup-from-ai-sessions"
FALLBACK_VERSION = "0.1.0"
MIN_PYTHON_VERSION = (3, 11)

_RELEASE_HEADING_RE = re.compile(
    r"^##\s+\[(?P<version>[^\]]+)\](?:\s*-\s*(?P<date>\d{4}-\d{2}-\d{2}))?\s*$"
)


def get_version() -> str:
    """Return the installed distribution version, falling back to source metadata."""
    try:
        return metadata.version(PACKAGE_NAME)
    except metadata.PackageNotFoundError:
        return FALLBACK_VERSION


def extract_release_notes(changelog_text: str, version: str) -> str:
    """Extract the concise release notes body for ``version`` from Keep a Changelog text.

    Raises ``ValueError`` if no ``## [<version>]`` section exists or if its body is empty.
    """
    normalized = version.lstrip("v").strip()
    lines = changelog_text.splitlines()
    collecting = False
    collected: list[str] = []

    for line in lines:
        match = _RELEASE_HEADING_RE.match(line.strip())
        if match:
            if collecting:
                break
            if match.group("version").strip() == normalized:
                collecting = True
            continue
        if collecting:
            collected.append(line)

    if not collecting:
        raise ValueError(f"Release section '## [{normalized}]' not found in CHANGELOG.md")

    body = "\n".join(collected).strip()
    if not body:
        raise ValueError(f"Release section '## [{normalized}]' in CHANGELOG.md is empty")
    return body


def extract_release_notes_from_file(changelog_path: Path, version: str) -> str:
    """Read ``changelog_path`` and extract the release notes for ``version``."""
    return extract_release_notes(changelog_path.read_text(encoding="utf-8"), version)
