"""Workspace path evaluation and lightweight session discovery."""

import ntpath
import posixpath
import re
from collections import defaultdict
from pathlib import Path
from typing import Collection

from standup_ai.config import PrivacySettings
from standup_ai.ingestion.parsers.copilot_v1 import copilot_workspace_path
from standup_ai.ingestion.paths import (
    SessionSourcePaths,
    normalize_workspace_path,
    resolve_default_paths,
)
from standup_ai.ingestion.scanner import _claude_workspace
from standup_ai.models import AgentType
from standup_ai.privacy.models import (
    DiscoveredWorkspace,
    OmissionReason,
    WorkspaceDiscoveryResult,
    WorkspaceStatus,
)


_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


def _is_windows_path(path: str) -> bool:
    return bool(_WINDOWS_DRIVE.match(path) or path.startswith("\\\\"))


def path_is_within(candidate: str | Path, root: str | Path) -> bool:
    candidate_path = normalize_workspace_path(candidate)
    root_path = normalize_workspace_path(root)
    if not candidate_path or not root_path:
        return False
    windows = _is_windows_path(candidate_path) or _is_windows_path(root_path)
    if windows:
        candidate_value = ntpath.normpath(candidate_path.replace("/", "\\")).casefold()
        root_value = ntpath.normpath(root_path.replace("/", "\\")).casefold()
        separator = "\\"
    else:
        candidate_value = posixpath.normpath(candidate_path.replace("\\", "/"))
        root_value = posixpath.normpath(root_path.replace("\\", "/"))
        separator = "/"
    if candidate_value == root_value:
        return True
    prefix = root_value if root_value.endswith(separator) else root_value + separator
    return candidate_value.startswith(prefix)


def evaluate_workspace(
    workspace_path: str | None,
    settings: PrivacySettings,
) -> tuple[bool, OmissionReason | None]:
    if workspace_path is None or not workspace_path.strip():
        return False, OmissionReason.MISSING_WORKSPACE_PATH
    normalized = normalize_workspace_path(workspace_path)
    if any(path_is_within(normalized, denied) for denied in settings.workspace_denylist):
        return False, OmissionReason.MATCHED_DENYLIST
    if any(path_is_within(normalized, allowed) for allowed in settings.workspace_allowlist):
        return True, None
    return False, OmissionReason.OUTSIDE_ALLOWLIST


def discover_workspaces(
    paths: SessionSourcePaths | None = None,
    settings: PrivacySettings | None = None,
    *,
    agents: Collection[AgentType] | None = None,
) -> WorkspaceDiscoveryResult:
    paths = paths or resolve_default_paths()
    settings = settings or PrivacySettings()
    selected = set(agents) if agents is not None else set(AgentType)
    roots: list[tuple[AgentType, Path]] = []
    if AgentType.CLAUDE_CODE in selected:
        roots.append((AgentType.CLAUDE_CODE, paths.claude_projects_dir))
    if AgentType.COPILOT_CLI in selected:
        roots.append((AgentType.COPILOT_CLI, paths.copilot_home_dir / "session-state"))

    discovered: dict[str, tuple[str, int, set[AgentType]]] = {}
    missing = 0
    for agent, root in roots:
        if not root.is_dir():
            continue
        if agent is AgentType.CLAUDE_CODE:
            sources = sorted(root.rglob("*.jsonl"))
        else:
            sources = sorted(
                (entry for entry in root.iterdir() if entry.is_dir()),
                key=lambda entry: str(entry).casefold(),
            )
        for source in sources:
            workspace = (
                _claude_workspace(source)
                if agent is AgentType.CLAUDE_CODE
                else copilot_workspace_path(source, paths.copilot_home_dir)
            )
            if workspace is None or not workspace.strip():
                missing += 1
                continue
            normalized = normalize_workspace_path(workspace)
            key = normalized.casefold() if _is_windows_path(normalized) else normalized
            current = discovered.get(key)
            if current is None:
                discovered[key] = (normalized, 1, {agent})
            else:
                discovered[key] = (current[0], current[1] + 1, current[2] | {agent})

    workspaces: list[DiscoveredWorkspace] = []
    for workspace, count, workspace_agents in discovered.values():
        allowed, reason = evaluate_workspace(workspace, settings)
        status = (
            WorkspaceStatus.ALLOWED
            if allowed
            else WorkspaceStatus.DENIED
            if reason is OmissionReason.MATCHED_DENYLIST
            else WorkspaceStatus.UNAPPROVED
        )
        workspaces.append(
            DiscoveredWorkspace(
                workspace_path=workspace,
                session_count=count,
                agents=tuple(sorted(workspace_agents, key=lambda value: value.value)),
                status=status,
            )
        )
    workspaces.sort(key=lambda workspace: workspace.workspace_path.casefold())
    return WorkspaceDiscoveryResult(
        searched_paths=tuple(str(root) for _, root in roots),
        workspaces=tuple(workspaces),
        missing_workspace_sessions=missing,
    )
