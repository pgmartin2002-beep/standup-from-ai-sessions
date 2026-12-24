# Data Model: Standup Draft Generation and Formatting

**Feature**: `005-standup-draft-and-formatting`
**Date**: 2026-12-24

## Enumerations

### `BlockKey(str, Enum)`
The four mandatory standup blocks:
- `COMPLETED_YESTERDAY = "completed_yesterday"`
- `PLANNED_TODAY = "planned_today"`
- `BLOCKERS = "blockers"`
- `AI_NOTE = "ai_note"`

### `OutputFormat(str, Enum)`
Copy-ready target rendering formats:
- `SLACK = "slack"` (Slack `mrkdwn`: `*bold*`, `<url|label>`)
- `TEAMS = "teams"` (Microsoft Teams Markdown: `**bold**`, `[label](url)`)

## Domain Entities

### `DraftLink` (frozen dataclass)
A validated link attached to a draft item.
- `label: str` — non-empty display text.
- `url: str | None` — validated `http://` or `https://` URL, or `None` if missing/invalid.
- **Validation**: Strips whitespace; if `url` is missing, empty, or does not parse as a valid `http`/`https` URL with a network location, `url` is normalized to `None` so formatters render `label` as plain text (FR-018).

### `FormattedDraftItem` (frozen dataclass)
A single scannable bullet item inside a `DraftBlock`.
- `text: str` — non-empty concise summary text (without leading bullet `- `).
- `ticket_key: str | None = None` — optional normalized ticket identifier (e.g., `"PROJ-123"`).
- `links: tuple[DraftLink, ...] = ()` — optional structured links.
- `evidence_category: str | None = None` — deterministic evidence category (`applied_validated`, `applied_pending_review`, `proposed_research`, `prose_only`); required on items in `BlockKey.AI_NOTE`.
- `inferred: bool = False` — `True` when deduced only from prose (always `True` when `evidence_category == "prose_only"`).

### `DraftBlock` (frozen dataclass)
One of the four logical blocks in a `StandupDraft`.
- `key: BlockKey`
- `heading: str` — non-empty display heading (from template or localized default).
- `items: tuple[FormattedDraftItem, ...] = ()` — 0 to 6 items (`len(items) <= 6`).
- `empty_question: str | None = None` — short guiding question shown when `items` is empty.
- **Validation**: `len(items) <= 6`; if `len(items) == 0`, `empty_question` MUST be a non-empty string.

### `StandupTemplate` (frozen dataclass)
User-customizable standup layout configuration.
- `headings: dict[BlockKey, str]` (stored as immutable mapping/tuple or validated dict) — custom display heading for each of the four `BlockKey`s.
- `block_order: tuple[BlockKey, ...] = (COMPLETED_YESTERDAY, PLANNED_TODAY, BLOCKERS, AI_NOTE)`
- `header: str | None = None` — optional single/multi-line text rendered before the first block.
- `footer: str | None = None` — optional single/multi-line text rendered after the last block.
- **Validation** (FR-013, FR-014):
  - `block_order` MUST contain all 4 `BlockKey` values exactly once (no missing blocks, no duplicates).
  - `headings` MUST provide a non-empty, non-whitespace string for every `BlockKey`.
  - Raises `TemplateValidationError(ValueError)` with an actionable message on violation.

### `GenerationOptions` (frozen dataclass)
Parameters controlling a standup generation run.
- `language: str = "en"` — non-empty language code or name (e.g., `"en"`, `"es"`, `"fr"`, `"Spanish"`).
- `output_format: OutputFormat = OutputFormat.TEAMS`
- `template: StandupTemplate | None = None` — when `None`, uses the localized default template for `language`.
- `max_lines_per_block: int = 6` — integer in `[1, 6]` (hard ceiling 6 per FR-004).
- `only_local_sessions: bool = True` — enables sparse-source rules (FR-007: Planned today from unchecked plan items & unfinished branches; Blockers only from explicit statements marked `[inferred]`).
- `record_timestamp: bool = True` — updates `state.json` `last_generated_at` on success (never persists draft text).

### `StandupDraft` (frozen dataclass)
Complete editable output of a generation run.
- `blocks: tuple[DraftBlock, ...]` — exactly 4 blocks covering all `BlockKey`s.
- `language: str`
- `output_format: OutputFormat`
- `template: StandupTemplate`
- `editable_text: str` — copy-ready rendered text in `output_format` (user may edit freely).
- `generated_at: datetime` — timezone-aware UTC timestamp.
- `provider_id: ProviderId`
- `model: str | None`
- `elapsed_ms: int`
- `within_budget: bool`
- `residual_secrets_masked: int = 0`
- **Helper**: `render(output_format: OutputFormat, template: StandupTemplate | None = None) -> str` delegates to `formatter.render_standup()` without calling any LLM.

### `StandupPreferences` (frozen dataclass in `standup_ai.config`)
Persisted non-secret user preferences for standup generation.
- `language: str = "en"`
- `output_format: OutputFormat = OutputFormat.TEAMS`
- `custom_template: StandupTemplate | None = None`
- Stored in `standup_preferences.json`; validated on load/save; rejects any embedded secrets.
