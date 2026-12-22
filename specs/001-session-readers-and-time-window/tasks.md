---

description: "Actionable, dependency-ordered task list for Session Readers and Time Window (001)"
---

# Tasks: Session Readers and Time Window

**Input**: Design documents from `specs/001-session-readers-and-time-window/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/ingestion-api.md`, `quickstart.md`

**Tests**: Required by Constitution Principle VII and `FR-011` — every user story includes automated tests in `tests/` backed exclusively by anonymized synthetic fixtures in `tests/fixtures/`.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each story can be implemented and validated independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`) — used only in User Story phases
- Exact file paths are included in every task

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize Python package structure, dependencies, and test layout per `plan.md`

- [X] T001 Create `pyproject.toml` configured for Python `>=3.11`, `src/` package layout (`standup_ai`), runtime dependencies (`PyYAML>=6.0`, `tzdata>=2024.1`, `tzlocal>=5.0`), and dev dependency (`pytest>=8.0`) in `pyproject.toml`
- [X] T002 Create package and test directory scaffolding (`src/standup_ai/__init__.py`, `src/standup_ai/ingestion/__init__.py`, `src/standup_ai/ingestion/parsers/__init__.py`, `tests/unit/__init__.py`, `tests/integration/__init__.py`)
- [X] T003 [P] Remove placeholder `src/.gitkeep` once package files exist in `src/standup_ai/` (leave `tests/fixtures/.gitkeep` cleanup for `T008` once synthetic fixtures are added)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core domain models, path normalization, and parser registry required by all user stories

**⚠️ CRITICAL**: Complete this phase before starting any user story phase.

- [X] T004 Implement core enumerations (`AgentType`, `TimeWindowMode`, `EventKind`, `WarningCode`) and frozen dataclass entities in `src/standup_ai/models.py` conforming to `data-model.md` for `WorkingSchedule.working_days`, `WorkingSchedule.timezone`, `WorkingSchedule.holidays`, `TimeWindow.start`, `TimeWindow.end`, `TimeWindow.mode`, `TimeWindow.timezone`, `TimeWindow.fallback_used`, `PlanItem.text`, `PlanItem.completed`, `SessionEvent.event_id`, `SessionEvent.timestamp`, `SessionEvent.kind`, `SessionEvent.text`, `SessionEvent.tool_name`, `SessionEvent.target_paths`, `NormalizedSession.agent`, `NormalizedSession.format_version`, `NormalizedSession.session_id`, `NormalizedSession.workspace_path`, `NormalizedSession.repository`, `NormalizedSession.branch`, `NormalizedSession.summary`, `NormalizedSession.plan_items`, `NormalizedSession.source_path`, `NormalizedSession.events`, `IngestionWarning.code`, `IngestionWarning.message`, `IngestionWarning.agent`, `IngestionWarning.source_path`, `IngestionWarning.line_number`, `SessionScanResult.time_window`, `SessionScanResult.searched_paths`, `SessionScanResult.sessions`, and `SessionScanResult.warnings`
- [X] T005 [P] Implement Windows-first cross-platform path resolution (`SessionSourcePaths`, `resolve_default_paths`, `normalize_workspace_path`, respecting `%USERPROFILE%`, `COPILOT_HOME`, custom overrides, and drive-letter/separator normalization) in `src/standup_ai/ingestion/paths.py` per `contracts/ingestion-api.md`
- [X] T006 [P] Implement `SessionParser` protocol, `ParseContext`, `ParseResult`, ISO-8601 UTC timestamp parser, and safe line-by-line JSONL reader helpers in `src/standup_ai/ingestion/parsers/base.py` per `contracts/ingestion-api.md`
- [X] T007 Implement `ParserRegistry` supporting ordered per-agent versioned parser lookup in `src/standup_ai/ingestion/parsers/__init__.py` (depends on T004, T006)

**Checkpoint**: Core models, path utilities, and parser registry are ready; user stories can now proceed.

---

## Phase 3: User Story 1 - Read and Normalize Local AI Coding Sessions (Priority: P1) 🎯 MVP

**Goal**: Discover and normalize local Claude Code and GitHub Copilot CLI transcripts into `NormalizedSession` / `SessionEvent` records on Windows and POSIX paths.

**Independent Test**: Run unit tests against anonymized synthetic Claude Code `v1` and Copilot CLI `v1` fixtures verifying normalized agent, session ID, workspace path, messages, tool calls, file targets, plan items, and custom/`COPILOT_HOME` path overrides.

### Tests & Synthetic Fixtures for User Story 1

- [X] T008 [P] [US1] Create anonymized synthetic Claude Code v1 JSONL fixture (user prompt, assistant response, `tool_use` file edit, `tool_result`, Windows `cwd`) in `tests/fixtures/claude_code/v1/session_basic.jsonl` and remove `tests/fixtures/.gitkeep`
- [X] T009 [P] [US1] Create anonymized synthetic Copilot CLI v1 session fixtures (`events.jsonl`, `workspace.yaml`, `plan.md`) in `tests/fixtures/copilot_cli/v1/session_basic/events.jsonl`, `tests/fixtures/copilot_cli/v1/session_basic/workspace.yaml`, and `tests/fixtures/copilot_cli/v1/session_basic/plan.md`
- [X] T010 [P] [US1] Write unit tests for path resolution (`%USERPROFILE%`, `COPILOT_HOME`, custom overrides, Windows drive-letter normalization) in `tests/unit/test_paths_and_state.py`
- [X] T011 [P] [US1] Write unit tests for Claude Code v1 normalization (messages, `tool_use` target paths, `cwd`, timestamps) in `tests/unit/test_claude_v1_parser.py`
- [X] T012 [P] [US1] Create synthetic SQLite fixture generator helper (`tests/fixtures/copilot_cli/v1/make_session_store.py`) and write unit tests for Copilot CLI v1 normalization (`events.jsonl` primary, `workspace.yaml`, `plan.md` checklist items, read-only `session-store.db` metadata enrichment and fallback when `events.jsonl` is absent) in `tests/unit/test_copilot_v1_parser.py`

### Implementation for User Story 1

- [X] T013 [P] [US1] Implement `ClaudeCodeV1Parser` (`can_parse`, `parse` extracting `NormalizedSession` and `SessionEvent` fields per `data-model.md`) in `src/standup_ai/ingestion/parsers/claude_v1.py`
- [X] T014 [P] [US1] Implement `CopilotCliV1Parser` (`events.jsonl` primary, `workspace.yaml` via `PyYAML`, `plan.md` checklist extraction, read-only `sqlite3` URI `session-store.db` metadata enrichment and fallback) in `src/standup_ai/ingestion/parsers/copilot_v1.py`
- [X] T015 [US1] Register `ClaudeCodeV1Parser` and `CopilotCliV1Parser` in the default `ParserRegistry` in `src/standup_ai/ingestion/parsers/__init__.py` (depends on T013, T014)

**Checkpoint**: Both agent parsers independently normalize synthetic v1 fixtures and pass `tests/unit/test_claude_v1_parser.py`, `tests/unit/test_copilot_v1_parser.py`, and path tests in `tests/unit/test_paths_and_state.py`.

---

## Phase 4: User Story 2 - Compute Standup Time Window with Working-Day Defaults and Overrides (Priority: P1)

**Goal**: Compute deterministic standup time windows defaulting to `00:00:00` of the previous working day through `23:59:59.999999` of the day before today (handling weekends, custom working days, timezone/DST, and holidays) plus `last_24h`, `last_48h`, `last_72h`, and `since_last_generated` overrides.

**Independent Test**: Run `tests/unit/test_time_window.py` and state tests in `tests/unit/test_paths_and_state.py` covering weekdays, Mondays, holidays, 4-day weeks, DST spring-forward/fall-back, all overrides, and missing/corrupted `state.json` fallback.

### Tests for User Story 2

- [X] T016 [P] [US2] Write unit tests for `compute_time_window` covering weekday mornings, Monday→Friday, Friday holiday→Thursday, Mon–Thu 4-day schedule, DST 23h/25h transitions, invalid empty `working_days`, 365-day holiday lookback cap (`HOLIDAY_LOOKBACK_EXCEEDED` + previous-calendar-day fallback), `last_24h`/`last_48h`/`last_72h`, and `since_last_generated` (valid + fallback) in `tests/unit/test_time_window.py`
- [X] T017 [P] [US2] Add unit tests for `load_last_generated_at` and `save_last_generated_at` (Windows `%APPDATA%` / POSIX XDG path resolution, valid UTC ISO-8601 round-trip, missing `state.json` returning `(None, None)`, corrupted `state.json` emitting `INVALID_STATE_FILE`) in `tests/unit/test_paths_and_state.py`

### Implementation for User Story 2

- [X] T018 [P] [US2] Implement `load_last_generated_at` and `save_last_generated_at` storing only `{"last_generated_at": "<ISO-8601-UTC>"}` and emitting `WarningCode.INVALID_STATE_FILE` on corrupted `state.json` in `src/standup_ai/state.py` per `contracts/ingestion-api.md` and `data-model.md`
- [X] T019 [US2] Implement `compute_time_window` enforcing `WorkingSchedule.working_days`, `WorkingSchedule.timezone`, `WorkingSchedule.holidays`, 365-day `HOLIDAY_LOOKBACK_EXCEEDED` cap with previous-calendar-day fallback, `TimeWindow.start`, `TimeWindow.end` (`23:59:59.999999` of the day before today), `TimeWindow.mode`, `TimeWindow.timezone`, and `TimeWindow.fallback_used` constraints from `data-model.md` in `src/standup_ai/time_window.py`

**Checkpoint**: Time-window calculation and local timestamp persistence pass all unit tests deterministically.

---

## Phase 5: User Story 3 - Attribute Work by Individual Event Timestamp (Priority: P1)

**Goal**: Scan across configured agent directories, filter activity strictly by each individual `SessionEvent.timestamp` against `TimeWindow`, retain session metadata for sessions with `>= 1` in-window event, and exclude sessions with zero in-window events.

**Independent Test**: Run `tests/integration/test_session_scanner.py` against multi-day and midnight-spanning synthetic sessions for both agents and verify 100% of in-window events are included and 0% of out-of-window events leak.

### Tests & Synthetic Fixtures for User Story 3

- [X] T020 [P] [US3] Create multi-day and midnight-spanning synthetic fixtures for Claude Code (`tests/fixtures/claude_code/v1/session_multiday_midnight.jsonl`) and Copilot CLI (`tests/fixtures/copilot_cli/v1/session_multiday/events.jsonl`, `tests/fixtures/copilot_cli/v1/session_multiday/workspace.yaml`)
- [X] T021 [US3] Write integration tests in `tests/integration/test_session_scanner.py` verifying cross-agent scanning, strict per-event timestamp attribution across midnight/multi-day sessions, exclusion of zero-in-window sessions, optional `workspace_filter` hook, and diagnostic `searched_paths` on empty/missing directories

### Implementation for User Story 3

- [X] T022 [US3] Implement `scan_sessions` in `src/standup_ai/ingestion/scanner.py` orchestrating agent directory discovery, optional `workspace_filter` pre-read short-circuiting (via `workspace.yaml`/`session-store.db` for Copilot CLI, earliest `cwd` header line for Claude Code, and `workspace_filter(None)` with `MISSING_WORKSPACE_PATH` when undeterminable), versioned parser dispatch, strict `time_window.start <= event.timestamp <= time_window.end` filtering (enforcing `SessionScanResult` and `NormalizedSession.events` invariants from `data-model.md`), and diagnostic `searched_paths` reporting per `contracts/ingestion-api.md`

**Checkpoint**: End-to-end scanning across both agents accurately attributes events by timestamp and passes integration tests.

---

## Phase 6: User Story 4 - Versioned Parsers with Graceful Degradation and Synthetic Fixtures (Priority: P2)

**Goal**: Ensure unknown format versions, malformed/truncated JSONL lines, missing companion files, missing timestamps, and undeterminable workspace paths emit structured `IngestionWarning` items without crashing or losing valid sessions.

**Independent Test**: Run resilience tests in `tests/unit/test_claude_v1_parser.py`, `tests/unit/test_copilot_v1_parser.py`, and `tests/integration/test_session_scanner.py` against mixed valid + corrupted + unknown-version fixtures and verify 100% of valid sessions load and every degraded artifact emits the expected `WarningCode`.

### Tests & Synthetic Fixtures for User Story 4

- [X] T023 [P] [US4] Create synthetic edge-case fixtures: unknown format versions (`tests/fixtures/claude_code/unknown_version/session_v99.jsonl`, `tests/fixtures/copilot_cli/unknown_version/session_v99/events.jsonl`), malformed JSONL + missing timestamp + missing `cwd` (`tests/fixtures/claude_code/v1/session_malformed_and_no_cwd.jsonl`), and Copilot session missing optional companions (`tests/fixtures/copilot_cli/v1/session_no_companions/events.jsonl`)
- [X] T024 [P] [US4] Add unit tests covering `UNKNOWN_FORMAT_VERSION`, `MALFORMED_LINE`, `MISSING_TIMESTAMP`, `MISSING_WORKSPACE_PATH`, `MISSING_COMPANION_FILE`, `SQLITE_READ_ERROR`, and unrecognized extra fields in `tests/unit/test_claude_v1_parser.py` and `tests/unit/test_copilot_v1_parser.py`
- [X] T025 [US4] Add mixed-directory resilience integration test (valid + unknown-version + corrupted + missing-companion sessions in one scan) in `tests/integration/test_session_scanner.py`

### Implementation for User Story 4

- [X] T026 [US4] Harden `ClaudeCodeV1Parser`, `CopilotCliV1Parser`, and `scan_sessions` to emit exact `IngestionWarning` codes (`UNKNOWN_FORMAT_VERSION`, `MALFORMED_LINE`, `MISSING_TIMESTAMP`, `MISSING_COMPANION_FILE`, `MISSING_WORKSPACE_PATH`, `SQLITE_READ_ERROR`) with `source_path` and `line_number` per `data-model.md` in `src/standup_ai/ingestion/parsers/claude_v1.py`, `src/standup_ai/ingestion/parsers/copilot_v1.py`, and `src/standup_ai/ingestion/scanner.py`

**Checkpoint**: All 4 user stories are complete, resilient, and independently tested.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Public package exports, performance verification (`SC-005`), quickstart validation, and logbook update

- [X] T027 [P] Export public Spec 001 symbols (`compute_time_window`, `WorkingSchedule`, `TimeWindowMode`, `scan_sessions`, `resolve_default_paths`, `load_last_generated_at`, `save_last_generated_at`, core models) in `src/standup_ai/__init__.py` and `src/standup_ai/ingestion/__init__.py`
- [X] T028 [P] Add 100-session synthetic benchmark test verifying scan + normalization completes in `< 3 seconds` (`SC-005`) in `tests/integration/test_session_scanner.py`
- [X] T029 Run full validation from `specs/001-session-readers-and-time-window/quickstart.md` (`python -m pip install -e ".[dev]"` and `pytest tests/ -v`) and verify zero warnings/failures
- [X] T030 Update `docs/specs-roadmap.md` status for Spec 001 and append completion milestone to `docs/logbook.md`

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: Starts immediately (`T001`–`T003`).
- **Phase 2 (Foundational)**: Depends on Phase 1; BLOCKS all user stories (`T004`–`T007`).
- **Phase 3 (US1)** and **Phase 4 (US2)**: Both depend only on Phase 2 and can run in parallel.
- **Phase 5 (US3)**: Depends on Phase 2, US1 (`T015`), and US2 (`T019`) to scan across both agents with computed `TimeWindow`.
- **Phase 6 (US4)**: Depends on US1 (`T013`–`T015`) and US3 (`T022`).
- **Phase 7 (Polish)**: Depends on all desired user stories (`US1`–`US4`).

### Parallel Opportunities
- **Phase 2**: `T005` (`paths.py`) and `T006` (`parsers/base.py`) can run in parallel once `T004` (`models.py`) is in place.
- **Phase 3 (US1)**: All synthetic fixtures (`T008`, `T009`), unit test files (`T010`, `T011`, `T012`), and both parsers (`T013`, `T014`) touch separate files and can be authored in parallel.
- **Phase 4 (US2)**: `T016`, `T017`, and `T018` can run in parallel before finalizing `T019`.
- **Phase 6 (US4)**: `T023` and `T024` can run in parallel.

### Parallel Example: User Story 1
```text
# Parallel fixture + parser implementation:
T008: tests/fixtures/claude_code/v1/session_basic.jsonl
T009: tests/fixtures/copilot_cli/v1/session_basic/{events.jsonl,workspace.yaml,plan.md}
T013: src/standup_ai/ingestion/parsers/claude_v1.py
T014: src/standup_ai/ingestion/parsers/copilot_v1.py
```

---

## Implementation Strategy

### MVP First (US1 + US2 + US3)
1. Complete Phase 1 (Setup) + Phase 2 (Foundational).
2. Complete Phase 3 (US1: Claude Code & Copilot CLI v1 parsers) and Phase 4 (US2: Time Window & `state.json`).
3. Complete Phase 5 (US3: Cross-agent `scan_sessions` with strict per-event timestamp filtering).
4. **STOP & VALIDATE**: Run `pytest tests/ -v` to confirm the P1 MVP core works end-to-end.

### Full Spec 001 Delivery
5. Complete Phase 6 (US4: Versioned parser resilience & unknown/malformed fixtures).
6. Complete Phase 7 (Polish: exports, 100-file `< 3s` benchmark, `quickstart.md` validation, logbook).
