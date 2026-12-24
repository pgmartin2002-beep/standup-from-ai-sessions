---

description: "Task list for Spec 005: Standup Draft Generation and Formatting"
---

# Tasks: Standup Draft Generation and Formatting

**Input**: Design documents from `specs/005-standup-draft-and-formatting/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/draft-contract.md`, `quickstart.md`

**Tests**: Required by Constitution Principle VII (automated tests in `tests/` using anonymized synthetic data only).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`, `US5`)
- Exact file paths are included in every task description.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize the `standup_ai.draft` subpackage structure.

- [x] T001 Create package scaffold `src/standup_ai/draft/__init__.py` exporting the public API defined in `contracts/draft-contract.md`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core immutable models, exceptions, and localization tables shared across all user stories.

- [x] T002 Implement core enums, exceptions (`TemplateValidationError`), and immutable dataclasses (`BlockKey`, `OutputFormat`, `DraftLink`, `FormattedDraftItem`, `DraftBlock`, `StandupTemplate`, `GenerationOptions`, `StandupDraft`) in `src/standup_ai/draft/models.py` enforcing all field constraints defined in `data-model.md` (`DraftLink.label`, `DraftLink.url`, `FormattedDraftItem.text`, `FormattedDraftItem.evidence_category`, `FormattedDraftItem.inferred`, `DraftBlock.items`, `DraftBlock.empty_question`, `StandupTemplate.headings`, `StandupTemplate.block_order`, `GenerationOptions.language`, `GenerationOptions.max_lines_per_block`, `StandupDraft.blocks`)
- [x] T003 [P] Implement localized default headings, empty-block guiding questions, overflow summary templates, and evidence category display labels (`en`, `es`, and graceful custom language fallback) in `src/standup_ai/draft/localization.py`
- [x] T004 [P] Add unit tests for core draft models, link validation, template validation rules, and localization lookups in `tests/unit/test_draft_models_and_template.py` and `tests/unit/test_draft_localization.py`

**Checkpoint**: Foundation ready — user story implementation can proceed.

---

## Phase 3: User Story 1 - Generate Evidence-Backed Four-Block Standup Draft (Priority: P1) 🎯 MVP

**Goal**: Generate a concise, scannable, editable four-block standup draft grouped by ticket, capped at 6 lines per block, preserving deterministic evidence classifications, flagging prose-only deductions with `[inferred]`, and never auto-posting.

**Independent Test**: Provide a synthetic redacted payload with mixed ticketed work, ticketless research sessions, discarded options, deterministic evidence classifications, and prose-only recommendations; run generation with a stubbed `LLMProvider` and verify all four blocks, ticket grouping, 6-line ceiling, deterministic evidence preservation, `[inferred]` tagging, and timestamp-only persistence.

### Implementation for User Story 1

- [x] T005 [P] [US1] Implement strict prompt builder (`build_synthesis_request`) and Spec 003 `WorkItem`-to-`RedactedPayload` bridge (`build_redacted_payload_from_work_items`, normalizing `prose_inferred` to `prose_only`) in `src/standup_ai/draft/prompt_builder.py`
- [x] T006 [US1] Implement deterministic post-processing (`postprocess_synthesis_draft`) in `src/standup_ai/draft/postprocess.py` enforcing deterministic evidence certainty ceilings, mandatory `inferred=True` for `prose_only` items, ticket-based grouping/merging within blocks, and hard `max_lines_per_block` (<= 6) capping with overflow consolidation
- [x] T007 [US1] Implement end-to-end orchestrator (`generate_standup_draft`) in `src/standup_ai/draft/generator.py` integrating `prompt_builder`, `LLMProvider.generate_standup`, `postprocess`, `formatter`, and `state.save_last_generated_at` (never writing draft text to disk and never calling external posting APIs)
- [x] T008 [P] [US1] Add unit tests for ticket grouping, 6-line cap, deterministic certainty ceiling enforcement, and `WorkItem` conversion in `tests/unit/test_draft_postprocess.py`

**Checkpoint**: User Story 1 delivers an independently testable, evidence-backed 4-block draft generator.

---

## Phase 4: User Story 2 - Honest Handling of Sparse Sources and Empty Blocks (Priority: P1)

**Goal**: Ensure local-sessions-only runs propose "Planned today" only from unchecked plan items and unfinished branches, propose "Blockers" only from explicit statements marked `[inferred]`, strip hallucinated placeholder lines ("None"/"N/A"), and display short guiding questions in empty blocks.

**Independent Test**: Run generation on a local-sessions-only synthetic payload with unchecked plan items, an unfinished branch, and zero blocker evidence (plus a variant where the stubbed LLM emits `"None"` or tries to emit an un-inferred blocker); verify Planned today, `[inferred]` Blockers, and empty-block guiding questions.

### Implementation for User Story 2

- [x] T009 [US2] Add sparse-source (`only_local_sessions=True`) prompt rules in `src/standup_ai/draft/prompt_builder.py` instructing the model to derive "Planned today" only from unchecked plan items and unfinished branches and "Blockers" only from explicit session statements marked `[inferred]`
- [x] T010 [US2] Add empty-placeholder stripping ("None", "N/A", "No blockers", "Ninguno", "Sin bloqueos", etc.), mandatory `[inferred]` enforcement on local-session-only blockers, and localized `empty_question` population in `src/standup_ai/draft/postprocess.py`
- [x] T011 [P] [US2] Add unit tests covering sparse-source rules, placeholder stripping, empty-block guiding questions, and all-empty payloads in `tests/unit/test_draft_postprocess.py`

**Checkpoint**: User Stories 1 and 2 guarantee honest output across rich and sparse local-only workloads.

---

## Phase 5: User Story 3 - Copy-Ready Formatting for Slack and Microsoft Teams (Priority: P2)

**Goal**: Render any `StandupDraft` deterministically into Slack `mrkdwn` (`*bold*`, `<url|label>`) or Microsoft Teams Markdown (`**bold**`, `[label](url)`) in under 50 ms without re-invoking any LLM, safely degrading malformed/missing URLs to plain labels.

**Independent Test**: Render a structured draft containing links, malformed URLs, evidence labels, `[inferred]` markers, and empty-block questions in both Slack and Teams formats; verify platform syntax, safe link fallback, and instantaneous switching with zero provider calls.

### Implementation for User Story 3

- [x] T012 [US3] Implement deterministic Slack `mrkdwn` and Microsoft Teams Markdown formatter (`render_standup`, inline link extraction/normalization, safe URL validation, Slack label escaping, `[inferred]` non-duplication, and empty-block question rendering) in `src/standup_ai/draft/formatter.py`
- [x] T013 [US3] Wire `StandupDraft.render(output_format, template=None)` in `src/standup_ai/draft/models.py` to delegate directly to `formatter.render_standup` without calling any LLM provider
- [x] T014 [P] [US3] Add unit tests for Slack `mrkdwn`, Teams Markdown, malformed/missing URL fallback, special character escaping, and < 50 ms zero-LLM format switching in `tests/unit/test_draft_formatter.py`

**Checkpoint**: User Story 3 enables instantaneous Slack ↔ Teams copy-ready rendering.

---

## Phase 6: User Story 4 - Configurable Output Language Independent of Session Language (Priority: P2)

**Goal**: Support configurable output languages (`en`, `es`, or any custom language) independent of session input language, localizing default headings, summaries, evidence labels, and empty-block guiding questions while preserving ticket keys, code identifiers, URLs, and literal `[inferred]`.

**Independent Test**: Run generation with Spanish sessions → English output and English sessions → Spanish output; verify headings, guiding questions, and evidence labels match the target language while ticket keys and `[inferred]` remain intact.

### Implementation for User Story 4

- [x] T015 [US4] Ensure `build_synthesis_request` in `src/standup_ai/draft/prompt_builder.py` explicitly instructs output-language independence (preserving ticket keys, branch/code identifiers, URLs, and literal `[inferred]`) and `formatter.py` / `postprocess.py` apply localized default headings, evidence labels, and guiding questions for `options.language`
- [x] T016 [P] [US4] Add unit and integration tests for `en` ↔ `es`, default English fallback, and custom language handling in `tests/unit/test_draft_localization.py` and `tests/integration/test_standup_draft_generation.py`

**Checkpoint**: User Story 4 decouples output language from AI session language.

---

## Phase 7: User Story 5 - Customizable Block Template (Priority: P3)

**Goal**: Allow users to customize block headings, block order, and optional header/footer text, validate templates strictly, persist non-secret preferences (`language`, `output_format`, `custom_template`), and reset to defaults cleanly.

**Independent Test**: Save a custom `StandupTemplate` via `save_standup_preferences`, reload it, render a draft in both Slack and Teams formats verifying custom headings/order/header/footer, attempt to save an invalid template (missing block or empty heading) verifying rejection, and reset to defaults.

### Implementation for User Story 5

- [x] T017 [US5] Add `StandupPreferences` (`language`, `output_format`, `custom_template`) and `load_standup_preferences` / `save_standup_preferences` to `src/standup_ai/config.py` using atomic writes and existing secret-key/value rejection, enforcing `data-model.md` (`StandupPreferences.language`, `StandupPreferences.output_format`, `StandupPreferences.custom_template`)
- [x] T018 [P] [US5] Add unit tests for `StandupPreferences` persistence, secret rejection, invalid template rejection, and reset-to-default in `tests/unit/test_standup_preferences.py`

**Checkpoint**: User Story 5 completes customizable templates and non-secret preference persistence.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: End-to-end integration verification, full test suite regression check, and logbook/roadmap hygiene.

- [x] T019 Implement comprehensive end-to-end integration tests in `tests/integration/test_standup_draft_generation.py` covering US1–US5, Spec 003 `WorkItem` → Spec 004 `LLMProvider` → Spec 005 `StandupDraft` flow, malformed provider output error propagation, manual edit preservation, timestamp-only persistence (`state.json` written, zero draft text files created), and zero external posting calls
- [x] T020 Run full `pytest` regression suite across Specs 001–005 and validate all scenarios in `specs/005-standup-draft-and-formatting/quickstart.md`
- [x] T021 Update `src/standup_ai/draft/__init__.py` exports and append milestone entry to `docs/logbook.md`

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → blocks all user stories.
- **US1 (P1)** and **US2 (P1)** form the core MVP and build sequentially on `prompt_builder.py` and `postprocess.py`.
- **US3 (P2)** (`formatter.py`) can be implemented in parallel with US1/US2 once Phase 2 models exist, and integrates with `generator.py`.
- **US4 (P2)** builds on `localization.py`, `prompt_builder.py`, `postprocess.py`, and `formatter.py`.
- **US5 (P3)** extends `config.py` once `StandupTemplate` exists in Phase 2.
- **Phase 8 (Polish)** runs after US1–US5 are complete.

## Parallel Opportunities

- T003 (`localization.py`) and T004 (model/localization tests) can run in parallel once T002 (`models.py`) is in place.
- T005 (`prompt_builder.py`), T012 (`formatter.py`), and T017 (`config.py` preferences) touch separate files and can be implemented in parallel after Phase 2.
- All unit test files (`test_draft_models_and_template.py`, `test_draft_localization.py`, `test_draft_postprocess.py`, `test_draft_formatter.py`, `test_standup_preferences.py`) are independent and can be authored/run in parallel.

## Implementation Strategy

1. **MVP First**: Complete Phases 1–4 (US1 + US2) + Phase 5 (US3) so `generate_standup_draft()` produces honest, formatted Slack/Teams drafts end-to-end.
2. **Incremental Delivery**: Complete Phase 6 (US4 language independence) and Phase 7 (US5 customizable templates & preferences).
3. **Final Verification**: Run Phase 8 integration tests, full `pytest` regression suite, and `/speckit-converge`.
