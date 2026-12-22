"""Versioned parser registry and default parser registration."""

from collections import defaultdict
from pathlib import Path

from standup_ai.models import AgentType
from standup_ai.ingestion.parsers.base import ParseContext, ParseResult, SessionParser


class ParserRegistry:
    def __init__(self) -> None:
        self._parsers: dict[AgentType, list[SessionParser]] = defaultdict(list)

    def register(self, parser: SessionParser) -> None:
        parsers = self._parsers[parser.agent]
        parsers.append(parser)
        parsers.sort(key=lambda item: _version_key(item.format_version), reverse=True)

    def parser_for(self, agent: AgentType, source: Path) -> SessionParser | None:
        return next((parser for parser in self._parsers[agent] if parser.can_parse(source)), None)

    def parse(self, agent: AgentType, source: Path, context: ParseContext) -> ParseResult | None:
        parser = self.parser_for(agent, source)
        return parser.parse(source, context) if parser else None


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.lstrip("vV").split(".") if part.isdigit())


def default_parser_registry() -> ParserRegistry:
    from standup_ai.ingestion.parsers.claude_v1 import ClaudeCodeV1Parser
    from standup_ai.ingestion.parsers.copilot_v1 import CopilotCliV1Parser

    registry = ParserRegistry()
    registry.register(ClaudeCodeV1Parser())
    registry.register(CopilotCliV1Parser())
    return registry


__all__ = ["ParserRegistry", "default_parser_registry"]
