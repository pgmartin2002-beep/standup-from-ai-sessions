"""Claude Code JSONL v1 transcript parser."""

import json
import re
from pathlib import Path
from typing import Any

from standup_ai.ingestion.parsers.base import (
    ParseContext,
    ParseResult,
    SessionParser,
    parse_timestamp,
    read_jsonl,
)
from standup_ai.models import (
    AgentType,
    EventKind,
    IngestionWarning,
    NormalizedSession,
    SessionEvent,
    WarningCode,
)
from standup_ai.ingestion.paths import normalize_workspace_path


# Claude Code writes its own release (e.g. "2.0.75") in each record's "version" field.
# That is not a transcript format version, so it must not reject the session.
_CLI_RELEASE = re.compile(r"^\d+\.\d+")


def _declared_format_version(record: dict[str, Any]) -> str | None:
    value = record.get("format_version")
    if value is None:
        value = record.get("version")
        if value is None or _CLI_RELEASE.match(str(value)):
            return None
    version = str(value)
    return f"v{version}" if version.isdigit() else version


def _event_content(record: dict[str, Any]) -> Any:
    message = record.get("message")
    if isinstance(message, dict):
        return message.get("content", record.get("content", ""))
    return record.get("content", "")


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (_text(item) for item in value)))
    if isinstance(value, dict):
        if value.get("type") == "text":
            return str(value.get("text", ""))
        for key in ("content", "text", "result"):
            if key in value:
                return _text(value[key])
    return ""


def _target_paths(value: Any) -> tuple[str, ...]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"file_path", "path", "target_path"} and isinstance(child, str):
                found.append(child)
            else:
                found.extend(_target_paths(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_target_paths(child))
    return tuple(dict.fromkeys(found))


class ClaudeCodeV1Parser(SessionParser):
    agent = AgentType.CLAUDE_CODE
    format_version = "v1"

    def can_parse(self, source: Path) -> bool:
        return source.is_file() and source.suffix.lower() == ".jsonl"

    def parse(self, source: Path, context: ParseContext) -> ParseResult:
        records, warnings = read_jsonl(source, self.agent)
        version = self.format_version
        for _, record in records:
            declared = _declared_format_version(record)
            if declared is not None:
                version = declared
                break
        if version != self.format_version:
            return ParseResult(
                None,
                tuple(
                    warnings
                    + [
                        IngestionWarning(
                            WarningCode.UNKNOWN_FORMAT_VERSION,
                            f"Unsupported Claude Code transcript version {version}.",
                            self.agent,
                            str(source),
                        )
                    ]
                ),
            )

        workspace: str | None = None
        branch: str | None = None
        events: list[SessionEvent] = []
        for line_number, record in records:
            if workspace is None and isinstance(record.get("cwd"), str):
                workspace = normalize_workspace_path(record["cwd"])
            # The branch can change during a session; keep the latest named one.
            git_branch = _optional_string(record.get("gitBranch"))
            if git_branch is not None and git_branch != "HEAD":
                branch = git_branch
            event_type = str(record.get("type", "")).lower()
            if event_type not in {"user", "assistant"}:
                continue
            timestamp = parse_timestamp(record.get("timestamp"))
            if timestamp is None:
                warnings.append(
                    IngestionWarning(
                        WarningCode.MISSING_TIMESTAMP,
                        f"Missing or invalid event timestamp on line {line_number}.",
                        self.agent,
                        str(source),
                        line_number,
                    )
                )
                continue
            content = _event_content(record)
            blocks = content if isinstance(content, list) else [content]
            emitted = 0
            for block in blocks:
                if not isinstance(block, dict):
                    kind = (
                        EventKind.USER_MESSAGE
                        if event_type == "user"
                        else EventKind.ASSISTANT_MESSAGE
                    )
                    text = _text(block)
                    if text:
                        events.append(
                            SessionEvent(
                                str(record.get("uuid", f"line-{line_number}-{emitted}")),
                                timestamp,
                                kind,
                                text,
                            )
                        )
                        emitted += 1
                    continue
                block_type = str(block.get("type", "")).lower()
                if block_type == "tool_use":
                    tool_input = block.get("input", {})
                    tool_text = _text(tool_input)
                    if not tool_text and tool_input:
                        tool_text = json.dumps(tool_input, ensure_ascii=False, default=str)
                    events.append(
                        SessionEvent(
                            str(block.get("id", record.get("uuid", f"line-{line_number}-{emitted}"))),
                            timestamp,
                            EventKind.TOOL_CALL,
                            tool_text,
                            str(block.get("name", "")) or None,
                            _target_paths(tool_input),
                        )
                    )
                    emitted += 1
                elif block_type == "tool_result":
                    events.append(
                        SessionEvent(
                            str(block.get("tool_use_id", record.get("uuid", f"line-{line_number}-{emitted}"))),
                            timestamp,
                            EventKind.TOOL_RESULT,
                            _text(block.get("content", "")),
                        )
                    )
                    emitted += 1
                elif block_type == "text":
                    text = _text(block)
                    if text:
                        events.append(
                            SessionEvent(
                                str(record.get("uuid", f"line-{line_number}-{emitted}")),
                                timestamp,
                                EventKind.USER_MESSAGE
                                if event_type == "user"
                                else EventKind.ASSISTANT_MESSAGE,
                                text,
                            )
                        )
                        emitted += 1
            if not blocks:
                warnings.append(
                    IngestionWarning(
                        WarningCode.MISSING_TIMESTAMP,
                        f"No readable message content on line {line_number}.",
                        self.agent,
                        str(source),
                        line_number,
                    )
                )

        if workspace is None:
            warnings.append(
                IngestionWarning(
                    WarningCode.MISSING_WORKSPACE_PATH,
                    "Could not determine Claude Code session workspace path.",
                    self.agent,
                    str(source),
                )
            )
        metadata = records[0][1] if records else {}
        session = NormalizedSession(
            agent=self.agent,
            format_version=self.format_version,
            session_id=str(metadata.get("session_id") or context.session_id),
            workspace_path=workspace,
            repository=_optional_string(metadata.get("repository")),
            branch=branch or _optional_string(metadata.get("branch")),
            summary=_optional_string(metadata.get("summary")),
            source_path=str(source),
            events=tuple(sorted(events, key=lambda event: event.timestamp)),
        )
        return ParseResult(session, tuple(warnings))


def _optional_string(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None
