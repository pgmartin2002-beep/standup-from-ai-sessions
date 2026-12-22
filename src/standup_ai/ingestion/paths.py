"""Windows-first session directory discovery and workspace normalization."""

import os
import re
import ntpath
import posixpath
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class SessionSourcePaths:
    claude_projects_dir: Path
    copilot_home_dir: Path


def _expand_path(value: str | Path, env: Mapping[str, str]) -> str:
    raw = str(value).replace("~", env.get("USERPROFILE", str(Path.home())), 1) if str(value).startswith("~") else str(value)
    raw = re.sub(
        r"%([^%]+)%",
        lambda match: env.get(match.group(1), match.group(0)),
        raw,
    )
    raw = re.sub(
        r"\$([A-Za-z_][A-Za-z0-9_]*)",
        lambda match: env.get(match.group(1), match.group(0)),
        raw,
    )
    return os.path.expanduser(raw)


def resolve_default_paths(
    claude_override: str | Path | None = None,
    copilot_override: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> SessionSourcePaths:
    values = dict(os.environ if env is None else env)
    home = values.get("USERPROFILE") or values.get("HOME") or str(Path.home())
    claude_default = str(Path(home) / ".claude" / "projects")
    copilot_default = values.get("COPILOT_HOME") or str(Path(home) / ".copilot")
    return SessionSourcePaths(
        claude_projects_dir=Path(_expand_path(claude_override or claude_default, values)),
        copilot_home_dir=Path(_expand_path(copilot_override or copilot_default, values)),
    )


def normalize_workspace_path(value: str | Path) -> str:
    raw = str(value).strip()
    if not raw:
        return raw
    if re.match(r"^[A-Za-z]:[\\/]", raw) or raw.startswith("\\\\"):
        normalized = ntpath.normpath(raw.replace("/", "\\"))
        drive, tail = ntpath.splitdrive(normalized)
        return drive.upper() + tail
    return posixpath.normpath(raw.replace("\\", "/"))
