---

description: "Task list for 002-workspace-privacy-and-redaction implementation"
---

# Tasks: Workspace Privacy, Local Compaction, and Secret Redaction

**Input**: Design documents from `/specs/002-workspace-privacy-and-redaction/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/privacy-api.md`, `quickstart.md`

**Tests**: Required per Constitution Principle VII ("Every implemented spec MUST include automated tests in `tests/` covering its acceptance criteria and edge cases" and synthetic secret-leak fixtures in `tests/fixtures/`).

**Organization**: Tasks are grouped by user story so each story can be implemented, tested, and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`)
- Exact file paths are included in every task description.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create the `privacy` subpackage and synthetic privacy fixture directories per `plan.md`.

- [X] T001 Create `src/standup_ai/privacy/__init__.py` package initializer for Spec 002 exports
- [X] T002 [P] Create synthetic privacy fixtures package marker `tests/fixtures/privacy/__init__.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared warning codes, config directory helper, and immutable privacy data models required by all user stories.

**⚠️ CRITICAL**: Complete Phase 2 before starting User Stories 1–4.

- [X] T003 Add `WarningCode.INVALID_CONFIG_FILE` and `WarningCode.SECRET_REJECTED_IN_CONFIG` to `src/standup_ai/models.py` (per `data-model.md#WarningCode additions`)
- [X] T004 [P] Implement all immutable privacy enums and dataclasses (`OmissionReason`, `WorkspaceStatus`, `SecretCategory`, `DiscoveredWorkspace`, `WorkspaceDiscoveryResult`, `OmissionSummary`, `CompactedEvent` with UTC `CompactedEvent.timestamp` validation, `CompactionStats`, `RedactionSummary`, `CompactedSession` with non-empty `CompactedSession.workspace_path` validation, `PrivacyPipelineResult`) in `src/standup_ai/privacy/models.py` (per `data-model.md`)
- [X] T005 [P] Implement `default_config_dir()` and `PrivacySettings` dataclass (normalizing/deduplicating `PrivacySettings.workspace_allowlist` and `PrivacySettings.workspace_denylist`, validating minimums `PrivacySettings.max_tool_output_chars >= 50`, `PrivacySettings.max_message_chars >= 100`, `PrivacySettings.max_session_chars >= 500` per `data-model.md#PrivacySettings`) in `src/standup_ai/config.py`
- [X] T006 Update `src/standup_ai/state.py` to reuse `default_config_dir()` from `src/standup_ai/config.py` while preserving existing `load_last_generated_at` / `save_last_generated_at` behavior

**Checkpoint**: Foundation ready — User Stories 1–3 can now be implemented in parallel.

---

## Phase 3: User Story 1 - Workspace Discovery and Allowlist/Denylist Filtering (Priority: P1) 🎯 MVP

**Goal**: Discover distinct workspace paths from local session metadata and enforce fail-closed allowlist + higher-precedence subfolder denylist matching before full transcript parsing.

**Independent Test**: Run `pytest tests/unit/test_workspace_privacy.py -v` against synthetic directories containing work folders, personal folders, a denied subfolder inside an allowed root, sibling-prefix paths, and missing-workspace sessions.

### Implementation for User Story 1

- [X] T007 [US1] Implement `path_is_within(candidate, root)` (segment-boundary matching, Windows case-insensitive drive/UNC normalization, POSIX case-sensitive normalization, `..`/`.`/separator normalization) in `src/standup_ai/privacy/workspace.py` (per `contracts/privacy-api.md#2`)
- [X] T008 [US1] Implement `evaluate_workspace(workspace_path, settings)` enforcing missing-workspace exclusion, denylist precedence over allowlist, and fail-closed empty allowlist in `src/standup_ai/privacy/workspace.py`
- [X] T009 [US1] Implement `discover_workspaces(paths, settings, agents)` reading only lightweight session workspace metadata (`_claude_workspace` / `copilot_workspace_path`) without opening full transcripts in `src/standup_ai/privacy/workspace.py`

### Tests for User Story 1

- [X] T010 [P] [US1] Add unit tests covering Windows/POSIX normalization, sibling-prefix collision (`C:\work\app` vs `C:\work\app-private`), denylist precedence, empty allowlist fail-closed discovery, missing workspace paths, and zero full-transcript reads in `tests/unit/test_workspace_privacy.py`

**Checkpoint**: User Story 1 is independently functional and testable.

---

## Phase 4: User Story 2 - Local Application Settings Persistence (Priority: P1)

**Goal**: Persist `PrivacySettings` atomically in `%APPDATA%\standup-from-ai-sessions\config.json` (Windows) or XDG config (POSIX), recover fail-closed with a warning on corruption, and reject secret fields/values in plain-text config.

**Independent Test**: Run `pytest tests/unit/test_config.py -v` using temporary config paths and simulated Windows/POSIX environments.

### Implementation for User Story 2

- [X] T011 [US2] Implement secret-key and secret-value validation helper (rejecting disallowed secret keys like `api_key`/`token`/`password`/`secret`/`pat`/`credentials` and values matching `contains_secret` from `src/standup_ai/privacy/redactor.py`; depends on T016) in `src/standup_ai/config.py`
- [X] T012 [US2] Implement `load_privacy_settings(config_path)` (fail-closed defaults when missing; fail-closed + `WarningCode.INVALID_CONFIG_FILE` on invalid JSON/types/unreadable file; warning `WarningCode.SECRET_REJECTED_IN_CONFIG` if secret fields exist) and `save_privacy_settings(settings, config_path)` (anti-secret rejection raising `ValueError`, atomic temp-file + `os.replace`) in `src/standup_ai/config.py` (per `contracts/privacy-api.md#1`)

### Tests for User Story 2

- [X] T013 [P] [US2] Add unit tests covering Windows `%APPDATA%` and POSIX XDG resolution, save/reload roundtrip, missing file defaults, corrupted JSON fail-closed recovery with warning, and secret rejection on save/load in `tests/unit/test_config.py`

**Checkpoint**: User Story 2 is independently functional and testable.

---

## Phase 5: User Story 3 - Local Secret Detection and Redaction (Priority: P1)

**Goal**: Deterministically detect and redact all 6 secret categories locally across all retained fields with typed `[REDACTED:<CATEGORY>]` placeholders, 0% false positives on standard engineering text, and zero raw secret exposure in reports.

**Independent Test**: Run `pytest tests/unit/test_redactor.py -v` against synthetic secret-leak and clean-engineering fixtures.

### Fixtures for User Story 3

- [X] T014 [P] [US3] Create synthetic secret-leak Claude Code fixture containing all 6 secret categories (PEM private key, DB connection string, Bearer/Basic headers, JWT, GitHub/OpenAI/Anthropic/AWS/Slack/Google API keys, key=value passwords/tokens) in `tests/fixtures/privacy/secret_leaks_claude.jsonl`
- [X] T015 [P] [US3] Create synthetic clean-engineering Claude Code fixture containing Windows/POSIX paths, 40-char git commit SHAs, Jira ticket keys (`PROJ-123`), public HTTPS URLs, and standup prose in `tests/fixtures/privacy/clean_engineering_claude.jsonl`

### Implementation for User Story 3

- [X] T016 [US3] Implement ordered compiled regex rules (`PRIVATE_KEY`, `CONNECTION_STRING`, `BEARER_TOKEN`, `JWT`, `API_KEY`, `PASSWORD`), `redact_text(text)`, and `contains_secret(text)` in `src/standup_ai/privacy/redactor.py` (per `research.md#Decision 4` and `contracts/privacy-api.md#3`)

### Tests for User Story 3

- [X] T017 [P] [US3] Add unit tests verifying 100% redaction across all 6 `SecretCategory` types (including multi-line PEM blocks and embedded URI credentials), typed placeholders, zero raw secret leakage in outputs/summaries, and 0% false positives on non-secret engineering text in `tests/unit/test_redactor.py`

**Checkpoint**: User Story 3 is independently functional and testable.

---

## Phase 6: User Story 4 - Local Transcript Pre-Filtering, Compaction, and End-to-End Pipeline (Priority: P2)

**Goal**: Strip low-signal noise (`EventKind.OTHER`), bound bulky tool outputs and per-session character budgets while retaining user prompts, assistant decisions, edited file paths, and UTC timestamps, and wire pre-parse filtering + compaction + full-field redaction into `run_privacy_pipeline`.

**Independent Test**: Run `pytest tests/unit/test_compactor.py tests/integration/test_privacy_pipeline.py -v` including 50 KB+ tool-output reduction (`>= 70%`) and 100-session performance (`< 2.0s`).

### Fixtures for User Story 4

- [X] T018 [P] [US4] Create synthetic bulky-transcript Claude Code fixture with 50 KB+ raw tool output, `other` noise events, user prompts, assistant decisions, and file-editing tool calls in `tests/fixtures/privacy/bulky_tool_output_claude.jsonl`

### Implementation for User Story 4

- [X] T019 [US4] Implement `compact_session(session, settings)` (dropping `EventKind.OTHER`, bounding `TOOL_RESULT` to `max_tool_output_chars` and messages to `max_message_chars`, enforcing `max_session_chars` prioritizing `USER_MESSAGE`, file-editing `TOOL_CALL`, and recent `ASSISTANT_MESSAGE`, aggregating sorted `edited_files`, redacting every retained field including `summary`, `plan_items`, `events`, and `edited_files`, and returning `CompactedSession` with populated `redaction_count` and `redaction_counts_by_category` per `data-model.md#CompactedSession`) in `src/standup_ai/privacy/compactor.py` (per `contracts/privacy-api.md#4`)
- [X] T020 [US4] Implement `run_privacy_pipeline(time_window, settings, paths, agents)` integrating Spec 001's `scan_sessions(..., workspace_filter=...)` with pre-parse omission tracking (`OmissionSummary`), session compaction (`compact_session`), and aggregated `RedactionSummary` (`counts_by_category`, `counts_by_session` without raw secret values) + `CompactionStats` in `src/standup_ai/privacy/pipeline.py` (per `contracts/privacy-api.md#5`)

### Tests for User Story 4

- [X] T021 [P] [US4] Add unit tests for `compact_session` verifying `>= 70%` size reduction on 50 KB+ tool outputs (`SC-004`), 100% retention of user prompts, edited file paths, and UTC timestamps, session budget truncation prioritization, and cross-field secret redaction in `tests/unit/test_compactor.py`
- [X] T022 [P] [US4] Add integration tests for `run_privacy_pipeline` covering both Claude Code and Copilot CLI synthetic fixtures (reusing `tests/fixtures/copilot_cli/v1/` alongside `tests/fixtures/privacy/`), multi-workspace allowlist/denylist + missing-workspace omission summaries, proof that excluded transcripts are never opened for full parsing (`SC-001`), end-to-end redaction on synthetic secret-leak fixtures (`SC-002`), empty/all-excluded scans, and a 100-session `< 2.0s` performance benchmark (`SC-005`) in `tests/integration/test_privacy_pipeline.py`

**Checkpoint**: All 4 user stories are independently functional and integrated end-to-end.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Wire public package exports, validate full regression suite (Spec 001 + Spec 002), and update project docs/logbook.

- [X] T023 Wire clean public exports in `src/standup_ai/privacy/__init__.py` and `src/standup_ai/__init__.py`
- [X] T024 Run full quickstart & regression validation (`python -m pytest tests/ -v`) and verify all Spec 001 + Spec 002 tests and performance targets pass
- [X] T025 [P] Update Spec 002 status in `docs/specs-roadmap.md` and append a milestone entry to `docs/logbook.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — BLOCKS all user stories.
- **Phase 3 (US1 — Workspace Privacy)**, **Phase 4 (US2 — Config Persistence)**, **Phase 5 (US3 — Secret Redaction)**: Depend on Phase 2; note `config.py` anti-secret validation (T011) uses `contains_secret` from `redactor.py` (T016), so implement T016 before T011/T012.
- **Phase 6 (US4 — Compaction & Pipeline)**: Depends on Phase 3 (`workspace.py`), Phase 4 (`config.py`), and Phase 5 (`redactor.py`).
- **Phase 7 (Polish)**: Depends on Phases 3–6.

### Parallel Opportunities

- Phase 2: T003, T004, T005 can run in parallel.
- Phase 5 fixtures: T014 and T015 can run in parallel.
- Tests: T010, T013, T017, T021, T022 can each be written in parallel with independent modules.

### Implementation Strategy

1. Complete Phases 1–2 (foundation models + config dir).
2. Implement US3 (`redactor.py`) and US1 (`workspace.py`) in parallel, then US2 (`config.py` persistence with anti-secret validation).
3. Implement US4 (`compactor.py` + `pipeline.py`) and integration/performance tests.
4. Wire exports, run full regression suite (`pytest tests/ -v`), and update roadmap + logbook.
