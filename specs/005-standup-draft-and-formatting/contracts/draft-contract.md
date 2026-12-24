# Public Contract: `standup_ai.draft`

**Feature**: `005-standup-draft-and-formatting`
**Date**: 2026-12-24

## Core Entry Points

### 1. Generate Standup Draft
```python
def generate_standup_draft(
    payload: RedactedPayload,
    provider: LLMProvider,
    options: GenerationOptions | None = None,
    *,
    state_path: Path | None = None,
    now: datetime | None = None,
) -> StandupDraft:
    ...
```
- Validates `payload` is a `RedactedPayload` with `redacted=True` (also enforced by `provider`).
- Builds a `SynthesisRequest` with strict honesty, grouping, line-cap, sparse-source, and output-language instructions.
- Calls `provider.generate_standup(request)` once (never auto-posts anywhere).
- Runs deterministic post-processing:
  - Enforces deterministic evidence certainty ceilings from `payload`.
  - Forces `inferred=True` on `prose_only` items and on `blockers` when `options.only_local_sessions=True`.
  - Groups/merges duplicate items sharing the same `ticket_key` within a block.
  - Caps each block to `<= options.max_lines_per_block` (hard max 6).
  - Strips hallucinated "None"/"N/A" placeholder items and sets localized `empty_question` on empty blocks.
- Renders `editable_text` in `options.output_format` using `options.template` (or localized default).
- If `options.record_timestamp` is `True`, persists ONLY `generated_at` via `save_last_generated_at()`. Never writes draft content to disk.

### 2. Render / Format Standup Draft (Zero-LLM Format Switching)
```python
def render_standup(
    draft: StandupDraft,
    output_format: OutputFormat,
    template: StandupTemplate | None = None,
) -> str:
    ...
```
- Pure, deterministic, instantaneous (< 50 ms) rendering.
- **Slack `mrkdwn`**:
  - Block heading: `*{heading}*`
  - Bullet item: `- {formatted_item}`
  - Link: `<{url}|{escaped_label}>` (or plain `{label}` if `url` is `None`/invalid)
  - Inferred marker: `[inferred]` appended when `item.inferred` is `True` (without duplicating if already present)
  - Evidence label on `ai_note` items: localized label reflecting deterministic `evidence_category`
  - Empty block: `_{empty_question}_`
- **Microsoft Teams Markdown**:
  - Block heading: `**{heading}**`
  - Bullet item: `- {formatted_item}`
  - Link: `[{escaped_label}]({url})` (or plain `{label}` if `url` is `None`/invalid)
  - Inferred marker: `[inferred]` appended when `item.inferred` is `True` (without duplicating if already present)
  - Evidence label on `ai_note` items: localized label reflecting deterministic `evidence_category`
  - Empty block: `_{empty_question}_`

### 3. Template Management & Preferences
```python
def default_template(language: str = "en") -> StandupTemplate: ...
def validate_template(template: StandupTemplate) -> StandupTemplate: ...
def load_standup_preferences(config_dir: Path | None = None) -> tuple[StandupPreferences, list[IngestionWarning]]: ...
def save_standup_preferences(prefs: StandupPreferences, config_dir: Path | None = None) -> Path: ...
```

### 4. Bridge from Spec 003 `WorkItem`s to Spec 004 `RedactedPayload`
```python
def build_redacted_payload_from_work_items(
    work_items: Sequence[WorkItem],
    *,
    window_start_iso: str,
    window_end_iso: str,
    source_session_count: int = 0,
    omitted_session_count: int = 0,
) -> RedactedPayload:
    ...
```
- Normalizes `EvidenceCategory.PROSE_INFERRED` (`"prose_inferred"`) to `"prose_only"` for Spec 004 compatibility and preserves all deterministic signals (unchecked plan items, unfinished branches, edited files, PR refs).
