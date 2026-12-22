"""Discovery, workspace filtering, parser dispatch, and event attribution."""

from pathlib import Path
from collections.abc import Callable, Collection
from dataclasses import replace

from standup_ai.ingestion.parsers import default_parser_registry
from standup_ai.ingestion.parsers.base import ParseContext
from standup_ai.ingestion.parsers.copilot_v1 import copilot_workspace_path
from standup_ai.ingestion.paths import SessionSourcePaths, normalize_workspace_path, resolve_default_paths
from standup_ai.models import (
    AgentType,
    IngestionWarning,
    SessionScanResult,
    TimeWindow,
    WarningCode,
)


def _claude_workspace(source: Path) -> str | None:
    try:
        with source.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if '"cwd"' not in line:
                    continue
                import json

                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                cwd = value.get("cwd")
                if isinstance(cwd, str):
                    return normalize_workspace_path(cwd)
    except (OSError, UnicodeError):
        return None
    return None


def scan_sessions(
    time_window: TimeWindow,
    paths: SessionSourcePaths | None = None,
    *,
    agents: Collection[AgentType] | None = None,
    workspace_filter: Callable[[str | None], bool] | None = None,
) -> SessionScanResult:
    paths = paths or resolve_default_paths()
    selected = set(agents) if agents is not None else set(AgentType)
    roots: list[tuple[AgentType, Path]] = []
    if AgentType.CLAUDE_CODE in selected:
        roots.append((AgentType.CLAUDE_CODE, paths.claude_projects_dir))
    if AgentType.COPILOT_CLI in selected:
        roots.append((AgentType.COPILOT_CLI, paths.copilot_home_dir / "session-state"))

    warnings: list[IngestionWarning] = []
    sessions = []
    registry = default_parser_registry()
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
            parser_source = source if agent is AgentType.CLAUDE_CODE else source
            session_id = source.stem if agent is AgentType.CLAUDE_CODE else source.name

            if workspace_filter is not None:
                if agent is AgentType.CLAUDE_CODE:
                    workspace = _claude_workspace(source)
                else:
                    workspace = copilot_workspace_path(source, paths.copilot_home_dir)
                if workspace is None:
                    allowed = workspace_filter(None)
                    if not allowed:
                        warnings.append(
                            IngestionWarning(
                                WarningCode.MISSING_WORKSPACE_PATH,
                                "Workspace path could not be determined before filtering.",
                                agent,
                                str(source),
                            )
                        )
                        continue
                elif not workspace_filter(workspace):
                    continue

            parser = registry.parser_for(agent, parser_source)
            if parser is None:
                warnings.append(
                    IngestionWarning(
                        WarningCode.UNKNOWN_FORMAT_VERSION,
                        "No registered parser recognizes this session format.",
                        agent,
                        str(source),
                    )
                )
                continue
            result = parser.parse(
                parser_source,
                ParseContext(
                    source_path=(
                        source
                        if agent is AgentType.CLAUDE_CODE
                        else source / "events.jsonl"
                    ),
                    session_id=session_id,
                ),
            )
            warnings.extend(result.warnings)
            if result.session is None:
                continue
            selected_events = tuple(
                event
                for event in result.session.events
                if time_window.start <= event.timestamp <= time_window.end
            )
            if selected_events:
                sessions.append(replace(result.session, events=selected_events))
    return SessionScanResult(
        time_window=time_window,
        searched_paths=tuple(str(root) for _, root in roots),
        sessions=tuple(sessions),
        warnings=tuple(warnings),
    )
