# Research & Design Decisions: Standup Draft Generation and Formatting

**Feature**: `005-standup-draft-and-formatting`
**Date**: 2026-12-24

## Decision 1: Deterministic Post-Processing Layer on Top of Spec 004 `StandupSynthesisDraft`

- **Decision**: Keep Spec 004's `LLMProvider.generate_standup(SynthesisRequest) -> SynthesisResponse` contract unchanged and wrap it in a dedicated `standup_ai.draft` pipeline (`prompt_builder` → `provider.generate_standup` → `postprocess` → `formatter`).
- **Rationale**: Spec 004 already has 159 passing tests validating `SynthesisRequest`, `StandupSynthesisDraft`, and `validate_synthesis_output()`. Extending via `SynthesisRequest.custom_instructions` for Spec 005's strict honesty/sparse-source/language rules and applying deterministic post-processing afterward avoids breaking any Spec 004 provider adapter while guaranteeing invariants even if an LLM ignores a prompt instruction.
- **Alternatives considered**:
  - Modifying Spec 004's JSON schema to require links and localized headings from the LLM: rejected because it would couple provider adapters to formatting/template concerns and break existing provider contract tests.

## Decision 2: Deterministic Certainty Ceiling & Evidence Category Normalization

- **Decision**: Define a strict certainty order:
  `applied_validated (3) > applied_pending_review (2) > proposed_research (1) > prose_only (0)`.
  Normalize Spec 003's `"prose_inferred"` to Spec 004's `"prose_only"` when building `RedactedWorkItem`s. During post-processing, if an `AiNoteItem` references a `ticket_key` present in the input `RedactedPayload`, cap its `evidence_category` at the maximum deterministic certainty observed for that ticket in the payload; if no deterministic evidence exists for that item, cap it at `prose_only` (unless the payload has ticketless deterministic items of that category, in which case cap at the maximum ticketless deterministic category in the payload). Whenever `evidence_category == "prose_only"`, force `inferred = True`.
- **Rationale**: Directly enforces FR-005 and FR-006 deterministically in Python rather than trusting the LLM not to hallucinate "applied & validated".
- **Alternatives considered**:
  - Relying solely on prompt instructions: rejected because LLMs frequently overstate certainty in summaries.

## Decision 3: Empty-Block Detection and Guiding Questions

- **Decision**: Strip placeholder "empty" items that LLMs sometimes emit (e.g., `"None"`, `"N/A"`, `"No blockers"`, `"Ninguno"`, `"Sin bloqueos"`, `"-"`) during post-processing. Whenever a block has zero remaining items, populate `DraftBlock.empty_question` with a concise guiding question in the configured output language (built-in for `en` and `es`, with clean English fallback for other languages).
- **Rationale**: Guarantees FR-008 and SC-003 even if a model emits `"No blockers reported."` instead of an empty JSON array.
- **Alternatives considered**:
  - Trusting models to always return `[]`: rejected because models commonly return single-item `"None"` arrays.

## Decision 4: Instantaneous Slack `mrkdwn` & Microsoft Teams Markdown Rendering

- **Decision**: Represent the standup as a structured `StandupDraft` (4 `DraftBlock`s with `FormattedDraftItem`s and `DraftLink`s) and render on demand via a pure function `render_standup(draft, output_format, template=None) -> str`.
  - **Slack `mrkdwn`**: `*Heading*`, bullet `- ...`, links `<url|label>` (with `&`, `<`, `>` escaped in label and safe `http://`/`https://` URL validation).
  - **Microsoft Teams Markdown**: `**Heading**`, bullet `- ...`, links `[label](url)` (with `]` escaped in label and safe `http://`/`https://` URL validation).
  - Inline markdown links `[label](url)` or Slack links `<url|label>` present in item text are parsed into `DraftLink`s or normalized to the target format; invalid/empty URLs degrade to plain text `label`.
- **Rationale**: Switching between Slack and Teams takes < 1 ms, never calls any LLM, and guarantees valid syntax on both platforms (FR-011, FR-012, FR-018, SC-004).
- **Alternatives considered**:
  - Asking the LLM to output Slack or Teams syntax directly: rejected because switching formats would require a second LLM call and models frequently mix Slack `*bold*` and Markdown `**bold**` syntax.

## Decision 5: Ticket Grouping & 6-Line Block Cap

- **Decision**: During post-processing, merge duplicate items within the same block that share the same normalized `ticket_key` (keeping the most informative text, combining links, and taking the conservative `inferred` / evidence rule) so work is grouped by ticket rather than individual commits. Then enforce `max_lines_per_block` (default and hard ceiling `6`): if a block has more than 6 items, retain the first 5 items and consolidate the overflow into a single concise 6th summary line (or truncate cleanly if `max_lines_per_block == 1`).
- **Rationale**: Satisfies FR-003 and FR-004 deterministically without silently dropping awareness that additional items existed.
- **Alternatives considered**:
  - Hard-slicing `items[:6]`: simpler, but loses visibility when 8 tickets were touched; keeping 5 + concise overflow line (localized) preserves scannability and strictly respects the 6-line cap.

## Decision 6: Preferences Persistence (Non-Secret, No Draft Text)

- **Decision**: Add `StandupPreferences` (`language`, `output_format`, `template`) to `src/standup_ai/config.py` stored in `standup_preferences.json` using the exact same atomic-write and secret-rejection pattern as `load_provider_config`/`save_provider_config`. Reuse `standup_ai.state.save_last_generated_at()` in `generator.py` to record ONLY the UTC timestamp of the last generation.
- **Rationale**: Reuses established Windows-safe config/state mechanics (`%APPDATA%\standup-from-ai-sessions\`), obeys Constitution Principle I (no secrets in config) and Product Boundaries (no draft text persisted in v1).
