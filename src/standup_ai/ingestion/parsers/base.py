"""Shared parser protocol, JSONL reader, and timestamp helpers."""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from standup_ai.models import (
    AgentType,
    IngestionWarning,
    NormalizedSession,
    WarningCode,
)


@dataclass(frozen=True)
class ParseContext:
    source_path: Path
    session_id: str


@dataclass(frozen=True)
class ParseResult:
    session: NormalizedSession | None
    warnings: tuple[IngestionWarning, ...] = ()


class SessionParser(Protocol):
    agent: AgentType
    format_version: str

    def can_parse(self, source: Path) -> bool: ...

    def parse(self, source: Path, context: ParseContext) -> ParseResult: ...


def parse_timestamp(value: object) -> datetime | None:
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def read_jsonl(path: Path, agent: AgentType) -> tuple[list[tuple[int, dict]], list[IngestionWarning]]:
    records: list[tuple[int, dict]] = []
    warnings: list[IngestionWarning] = []
    try:
        with path.open("rb") as handle:
            for line_number, raw_line in enumerate(handle, 1):
                if not raw_line.strip():
                    continue
                try:
                    value = json.loads(raw_line.decode("utf-8"))
                except json.JSONDecodeError as exc:
                    warnings.append(
                        IngestionWarning(
                            WarningCode.MALFORMED_LINE,
                            f"Malformed JSON on line {line_number}: {exc.msg}",
                            agent,
                            str(path),
                            line_number,
                        )
                    )
                    continue
                except UnicodeDecodeError as exc:
                    warnings.append(
                        IngestionWarning(
                            WarningCode.MALFORMED_LINE,
                            f"Invalid UTF-8 on line {line_number}: {exc.reason}",
                            agent,
                            str(path),
                            line_number,
                        )
                    )
                    continue
                if isinstance(value, dict):
                    records.append((line_number, value))
                else:
                    warnings.append(
                        IngestionWarning(
                            WarningCode.MALFORMED_LINE,
                            f"JSON line {line_number} is not an object.",
                            agent,
                            str(path),
                            line_number,
                        )
                    )
    except OSError as exc:
        warnings.append(
            IngestionWarning(
                WarningCode.MALFORMED_LINE,
                f"Could not read transcript: {exc}",
                agent,
                str(path),
            )
        )
    return records, warnings
