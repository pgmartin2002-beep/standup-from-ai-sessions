"""Deterministic, zero-LLM copy-ready formatting for Slack mrkdwn and Microsoft Teams Markdown."""

from __future__ import annotations

import re

from standup_ai.draft.localization import evidence_label
from standup_ai.draft.models import (
    BlockKey,
    DraftBlock,
    DraftLink,
    FormattedDraftItem,
    OutputFormat,
    StandupDraft,
    StandupTemplate,
    validate_http_url,
)

_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]*)\)")
_SLACK_LINK_RE = re.compile(r"<([^<>|]*)\|([^<>]+)>")


def _escape_slack_label(label: str) -> str:
    return label.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_teams_label(label: str) -> str:
    return label.replace("[", r"\[").replace("]", r"\]")


def format_link(label: str, url: str | None, output_format: OutputFormat) -> str:
    """Format a single link safely for Slack mrkdwn or Teams Markdown, degrading invalid URLs to plain label."""
    clean_label = label.strip()
    valid_url = validate_http_url(url)
    if not valid_url:
        return clean_label
    if output_format == OutputFormat.SLACK:
        return f"<{valid_url}|{_escape_slack_label(clean_label)}>"
    return f"[{_escape_teams_label(clean_label)}]({valid_url})"


def _normalize_inline_links(text: str, output_format: OutputFormat) -> str:
    """Convert markdown or Slack inline links inside item text to the target output_format safely."""

    def _replace_md(match: re.Match[str]) -> str:
        return format_link(match.group(1), match.group(2), output_format)

    def _replace_slack(match: re.Match[str]) -> str:
        return format_link(match.group(2), match.group(1), output_format)

    result = _MARKDOWN_LINK_RE.sub(_replace_md, text)
    result = _SLACK_LINK_RE.sub(_replace_slack, result)
    return result


def _format_heading(heading: str, output_format: OutputFormat) -> str:
    if output_format == OutputFormat.SLACK:
        return f"*{heading}*"
    return f"**{heading}**"


def _format_item(
    item: FormattedDraftItem,
    *,
    block_key: BlockKey,
    language: str,
    output_format: OutputFormat,
) -> str:
    body = _normalize_inline_links(item.text, output_format)

    if item.ticket_key and item.ticket_key.lower() not in body.lower():
        body = f"{item.ticket_key} {body}"

    if item.links:
        rendered_links: list[str] = []
        for link in item.links:
            formatted = format_link(link.label, link.url, output_format)
            if formatted not in body and (link.url is None or link.url not in body):
                rendered_links.append(formatted)
        if rendered_links:
            body = f"{body} ({', '.join(rendered_links)})"

    annotations: list[str] = []
    if block_key == BlockKey.AI_NOTE and item.evidence_category:
        label = evidence_label(item.evidence_category, language)
        if label.lower() not in body.lower():
            annotations.append(label)

    if item.inferred and "[inferred]" not in body.lower():
        annotations.append("[inferred]")

    if annotations:
        body = f"{body} ({', '.join(annotations)})" if not (
            len(annotations) == 1 and annotations[0] == "[inferred]"
        ) else f"{body} [inferred]"

    return f"- {body}"


def render_block(
    block: DraftBlock,
    *,
    heading: str,
    language: str,
    output_format: OutputFormat,
) -> str:
    lines = [_format_heading(heading, output_format)]
    if not block.items:
        lines.append(f"_{block.empty_question}_")
    else:
        for item in block.items:
            lines.append(
                _format_item(
                    item,
                    block_key=block.key,
                    language=language,
                    output_format=output_format,
                )
            )
    return "\n".join(lines)


def render_standup(
    draft: StandupDraft,
    output_format: OutputFormat,
    template: StandupTemplate | None = None,
) -> str:
    """Deterministically render a StandupDraft into copy-ready Slack mrkdwn or Teams Markdown."""
    if not isinstance(output_format, OutputFormat):
        output_format = OutputFormat(output_format)

    active_template = template if template is not None else draft.template
    sections: list[str] = []

    if active_template.header:
        sections.append(active_template.header)

    for key in active_template.block_order:
        block = draft.get_block(key)
        heading = active_template.headings[key]
        sections.append(
            render_block(
                block,
                heading=heading,
                language=draft.language,
                output_format=output_format,
            )
        )

    if active_template.footer:
        sections.append(active_template.footer)

    return "\n\n".join(sections)
