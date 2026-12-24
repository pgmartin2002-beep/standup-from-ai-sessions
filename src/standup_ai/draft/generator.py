"""End-to-end standup draft generator orchestrator (human-in-the-loop, never auto-posts)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from standup_ai.draft.localization import default_template
from standup_ai.draft.models import GenerationOptions, StandupDraft
from standup_ai.draft.postprocess import postprocess_synthesis_draft
from standup_ai.draft.prompt_builder import build_synthesis_request
from standup_ai.providers.contract import LLMProvider
from standup_ai.providers.models import RedactedPayload
from standup_ai.state import save_last_generated_at


def generate_standup_draft(
    payload: RedactedPayload,
    provider: LLMProvider,
    options: GenerationOptions | None = None,
    *,
    state_path: Path | None = None,
    now: datetime | None = None,
) -> StandupDraft:
    """Generate an honest, formatted, editable four-block standup draft.

    Never auto-posts to Slack, Teams, or any external channel.
    Persists only the UTC timestamp of generation when options.record_timestamp is True.
    """
    opts = options if options is not None else GenerationOptions()
    active_template = (
        opts.template if opts.template is not None else default_template(opts.language)
    )

    request = build_synthesis_request(payload, opts)
    response = provider.generate_standup(request)

    blocks = postprocess_synthesis_draft(
        synthesis=response.draft,
        payload=payload,
        options=opts,
        template=active_template,
    )

    generated_at = (
        now.astimezone(timezone.utc)
        if now is not None
        else datetime.now(timezone.utc)
    )

    preliminary_draft = StandupDraft(
        blocks=blocks,
        language=opts.language,
        output_format=opts.output_format,
        template=active_template,
        editable_text="",
        generated_at=generated_at,
        provider_id=response.provider_id,
        model=response.model,
        elapsed_ms=response.elapsed_ms,
        within_budget=response.within_budget,
        residual_secrets_masked=response.residual_secrets_masked,
    )
    rendered = preliminary_draft.render(opts.output_format, template=active_template)

    draft = StandupDraft(
        blocks=blocks,
        language=opts.language,
        output_format=opts.output_format,
        template=active_template,
        editable_text=rendered,
        generated_at=generated_at,
        provider_id=response.provider_id,
        model=response.model,
        elapsed_ms=response.elapsed_ms,
        within_budget=response.within_budget,
        residual_secrets_masked=response.residual_secrets_masked,
    )

    if opts.record_timestamp:
        save_last_generated_at(generated_at, state_path=state_path)

    return draft
