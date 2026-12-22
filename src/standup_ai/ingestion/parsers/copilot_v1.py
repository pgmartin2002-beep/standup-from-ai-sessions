"""GitHub Copilot CLI session-state v1 parser."""

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import yaml

from standup_ai.ingestion.parsers.base import (
    ParseContext,
    ParseResult,
    SessionParser,
    parse_timestamp,
    read_jsonl,
)
from standup_ai.ingestion.paths import normalize_workspace_path
from standup_ai.models import (
    AgentType,
    EventKind,
    IngestionWarning,
    NormalizedSession,
    PlanItem,
    SessionEvent,
    WarningCode,
)


def _nested_value(record: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in record:
            return record[name]
    for parent in ("data", "event", "message", "payload"):
        value = record.get(parent)
        if isinstance(value, dict):
            found = _nested_value(value, *names)
            if found is not None:
                return found
    return None


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (_text(item) for item in value)))
    if isinstance(value, dict):
        for key in ("text", "content", "body", "result"):
            if key in value:
                return _text(value[key])
    return ""


def _target_paths(value: Any) -> tuple[str, ...]:
    paths: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"file_path", "path", "target_path", "file"} and isinstance(child, str):
                paths.append(child)
            else:
                paths.extend(_target_paths(child))
    elif isinstance(value, list):
        for child in value:
            paths.extend(_target_paths(child))
    return tuple(dict.fromkeys(paths))


def _session_dir(source: Path) -> Path:
    return source if source.is_dir() else source.parent


def _read_workspace_metadata(
    source: Path,
) -> tuple[dict[str, Any], IngestionWarning | None]:
    workspace_file = _session_dir(source) / "workspace.yaml"
    if not workspace_file.is_file():
        return {}, IngestionWarning(
            WarningCode.MISSING_COMPANION_FILE,
            "Copilot workspace.yaml is missing; workspace metadata may be unavailable.",
            AgentType.COPILOT_CLI,
            str(workspace_file),
        )
    try:
        data = yaml.safe_load(workspace_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        return {}, IngestionWarning(
            WarningCode.MISSING_COMPANION_FILE,
            f"Could not read workspace.yaml: {exc}",
            AgentType.COPILOT_CLI,
            str(workspace_file),
        )
    if data is not None and not isinstance(data, dict):
        return {}, IngestionWarning(
            WarningCode.MISSING_COMPANION_FILE,
            "workspace.yaml must contain a mapping.",
            AgentType.COPILOT_CLI,
            str(workspace_file),
        )
    return data or {}, None


def _workspace_metadata(source: Path) -> dict[str, Any]:
    return _read_workspace_metadata(source)[0]


def _metadata_workspace(metadata: dict[str, Any]) -> str | None:
    for key in ("workspace_path", "cwd", "workspace", "working_directory"):
        value = metadata.get(key)
        if isinstance(value, str):
            return normalize_workspace_path(value)
        if isinstance(value, dict):
            for nested_key in ("path", "cwd", "root"):
                nested_value = value.get(nested_key)
                if isinstance(nested_value, str):
                    return normalize_workspace_path(nested_value)
    return None


def copilot_workspace_path(source: Path, copilot_home: Path) -> str | None:
    value = _metadata_workspace(_workspace_metadata(source))
    if value:
        return value
    database = copilot_home / "session-store.db"
    if not database.is_file():
        return None
    try:
        with sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0) as connection:
            tables = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if "sessions" not in tables:
                return None
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(sessions)")
            }
            id_column = next((name for name in ("id", "session_id") if name in columns), None)
            if id_column is None:
                return None
            row = connection.execute(
                f'SELECT * FROM sessions WHERE "{id_column}" = ? LIMIT 1',
                (_session_dir(source).name,),
            ).fetchone()
            if row is None:
                return None
            values = dict(zip(columns, row))
            for key in ("cwd", "workspace_path", "working_directory"):
                if isinstance(values.get(key), str):
                    return normalize_workspace_path(values[key])
    except sqlite3.Error:
        return None
    return None


def _database_records(database: Path, session_id: str) -> tuple[list[dict[str, Any]], dict[str, Any], str | None]:
    if not database.is_file():
        return [], {}, None
    try:
        with sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0) as connection:
            tables = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            metadata: dict[str, Any] = {}
            records: list[dict[str, Any]] = []
            if "sessions" in tables:
                cursor = connection.execute("SELECT * FROM sessions")
                columns = [item[0] for item in cursor.description or ()]
                id_column = next((name for name in ("id", "session_id") if name in columns), None)
                if id_column:
                    row = connection.execute(
                        f'SELECT * FROM sessions WHERE "{id_column}" = ? LIMIT 1',
                        (session_id,),
                    ).fetchone()
                    if row:
                        metadata = dict(zip(columns, row))
            if "turns" in tables:
                cursor = connection.execute("SELECT * FROM turns")
                columns = [item[0] for item in cursor.description or ()]
                session_column = next(
                    (name for name in ("session_id", "sessionId") if name in columns), None
                )
                if session_column:
                    rows = connection.execute(
                        f'SELECT * FROM turns WHERE "{session_column}" = ?',
                        (session_id,),
                    )
                    for row in rows:
                        turn = dict(zip(columns, row))
                        timestamp = next(
                            (
                                turn[key]
                                for key in ("timestamp", "created_at", "time")
                                if turn.get(key) is not None
                            ),
                            None,
                        )
                        user_text = next(
                            (
                                turn[key]
                                for key in ("user_message", "prompt", "user_prompt")
                                if isinstance(turn.get(key), str) and turn[key]
                            ),
                            None,
                        )
                        assistant_text = next(
                            (
                                turn[key]
                                for key in ("assistant_response", "response")
                                if isinstance(turn.get(key), str) and turn[key]
                            ),
                            None,
                        )
                        if user_text is not None or assistant_text is not None:
                            if user_text is not None:
                                records.append(
                                    {
                                        "id": f"{session_id}-turn-{len(records)}-user",
                                        "type": "user.message",
                                        "timestamp": timestamp,
                                        "data": {"content": user_text},
                                    }
                                )
                            if assistant_text is not None:
                                records.append(
                                    {
                                        "id": f"{session_id}-turn-{len(records)}-assistant",
                                        "type": "assistant.message",
                                        "timestamp": timestamp,
                                        "data": {"content": assistant_text},
                                    }
                                )
                        else:
                            records.append(turn)
            return records, metadata, None
    except sqlite3.Error as exc:
        return [], {}, str(exc)


def _event_kind(raw_type: str, tool_name: Any) -> EventKind:
    value = raw_type.lower().replace(".", "_").replace("-", "_")
    if "tool" in value and any(token in value for token in ("result", "complete", "end")):
        return EventKind.TOOL_RESULT
    if "tool" in value or tool_name:
        return EventKind.TOOL_CALL
    if "user" in value:
        return EventKind.USER_MESSAGE
    if "assistant" in value:
        return EventKind.ASSISTANT_MESSAGE
    return EventKind.OTHER


class CopilotCliV1Parser(SessionParser):
    agent = AgentType.COPILOT_CLI
    format_version = "v1"

    def can_parse(self, source: Path) -> bool:
        return source.is_dir() or source.name == "events.jsonl"

    def parse(self, source: Path, context: ParseContext) -> ParseResult:
        session_dir = _session_dir(source)
        events_file = session_dir / "events.jsonl"
        warnings: list[IngestionWarning] = []
        workspace_data, workspace_warning = _read_workspace_metadata(session_dir)
        if workspace_warning is not None:
            warnings.append(workspace_warning)
        database_root = (
            context.source_path.parents[2]
            if len(context.source_path.parents) > 2
            else context.source_path.parent
        )
        database = database_root / "session-store.db"
        db_records: list[dict[str, Any]] = []
        db_metadata: dict[str, Any] = {}
        if database.exists():
            db_records, db_metadata, db_error = _database_records(database, context.session_id)
            if db_error:
                warnings.append(
                    IngestionWarning(
                        WarningCode.SQLITE_READ_ERROR,
                        f"Could not read Copilot session store: {db_error}",
                        self.agent,
                        str(database),
                    )
                )
        else:
            warnings.append(
                IngestionWarning(
                    WarningCode.MISSING_COMPANION_FILE,
                    "Copilot session-store.db was not found; metadata enrichment is unavailable.",
                    self.agent,
                    str(database),
                )
            )

        if events_file.is_file():
            records, parse_warnings = read_jsonl(events_file, self.agent)
            warnings.extend(parse_warnings)
            for _, record in records:
                raw_version = _nested_value(record, "format_version", "version")
                if raw_version is not None:
                    version = str(raw_version)
                    if version.isdigit():
                        version = f"v{version}"
                    if version != self.format_version:
                        warnings.append(
                            IngestionWarning(
                                WarningCode.UNKNOWN_FORMAT_VERSION,
                                f"Unsupported Copilot CLI transcript version {version}.",
                                self.agent,
                                str(events_file),
                            )
                        )
                        return ParseResult(None, tuple(warnings))
                    break
        else:
            warnings.append(
                IngestionWarning(
                    WarningCode.MISSING_COMPANION_FILE,
                    "Copilot events.jsonl is missing; attempting session-store fallback.",
                    self.agent,
                    str(events_file),
                )
            )
            records = [
                (index, record) for index, record in enumerate(db_records, 1)
            ]

        workspace = _metadata_workspace(workspace_data)
        if workspace is None:
            for key in ("cwd", "workspace_path", "working_directory"):
                if isinstance(db_metadata.get(key), str):
                    workspace = normalize_workspace_path(db_metadata[key])
                    break

        plan_file = session_dir / "plan.md"
        plan_items: list[PlanItem] = []
        if plan_file.is_file():
            try:
                for line in plan_file.read_text(encoding="utf-8").splitlines():
                    match = re.match(r"^\s*[-*]\s+\[([ xX])\]\s+(.+?)\s*$", line)
                    if match:
                        plan_items.append(PlanItem(match.group(2), match.group(1).lower() == "x"))
            except (OSError, UnicodeError) as exc:
                warnings.append(
                    IngestionWarning(
                        WarningCode.MISSING_COMPANION_FILE,
                        f"Could not read plan.md: {exc}",
                        self.agent,
                        str(plan_file),
                    )
                )
        else:
            warnings.append(
                IngestionWarning(
                    WarningCode.MISSING_COMPANION_FILE,
                    "Copilot plan.md is missing; no checklist items were loaded.",
                    self.agent,
                    str(plan_file),
                )
            )

        events: list[SessionEvent] = []
        for line_number, record in records:
            timestamp = parse_timestamp(
                _nested_value(record, "timestamp", "created_at", "time", "event_timestamp")
            )
            if timestamp is None:
                warnings.append(
                    IngestionWarning(
                        WarningCode.MISSING_TIMESTAMP,
                        f"Missing or invalid event timestamp on record {line_number}.",
                        self.agent,
                        str(events_file if events_file.exists() else database),
                        line_number,
                    )
                )
                continue
            raw_type = str(_nested_value(record, "type", "kind", "event_type") or "")
            tool_name = _nested_value(record, "toolName", "tool_name", "name")
            kind = _event_kind(raw_type, tool_name)
            body = _nested_value(record, "content", "text", "body", "message", "result")
            arguments = _nested_value(record, "arguments", "input", "parameters")
            text = _text(body)
            if not text and arguments is not None:
                text = json.dumps(arguments, ensure_ascii=False, default=str)
            events.append(
                SessionEvent(
                    str(_nested_value(record, "id", "event_id", "uuid") or f"line-{line_number}"),
                    timestamp,
                    kind,
                    text,
                    str(tool_name) if tool_name else None,
                    _target_paths(arguments if arguments is not None else record),
                )
            )

        if workspace is None:
            warnings.append(
                IngestionWarning(
                    WarningCode.MISSING_WORKSPACE_PATH,
                    "Could not determine Copilot CLI session workspace path.",
                    self.agent,
                    str(session_dir),
                )
            )

        session = NormalizedSession(
            agent=self.agent,
            format_version=self.format_version,
            session_id=context.session_id,
            workspace_path=workspace,
            repository=(
                _string_value(workspace_data, "repository", "repo")
                or _string_value(db_metadata, "repository", "repo")
            ),
            branch=(
                _string_value(workspace_data, "branch", "branch_name")
                or _string_value(db_metadata, "branch", "branch_name")
            ),
            summary=(
                _string_value(workspace_data, "summary", "title")
                or _string_value(db_metadata, "summary", "title")
            ),
            plan_items=tuple(plan_items),
            source_path=str(session_dir),
            events=tuple(sorted(events, key=lambda event: event.timestamp)),
        )
        return ParseResult(session, tuple(warnings))


def _string_value(values: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = values.get(key)
        if isinstance(value, str) and value:
            return value
    return None
