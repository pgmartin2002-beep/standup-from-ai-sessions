# Tasks: Pluggable LLM Provider Adapters (`004-llm-provider-adapters`)

**Input**: Design documents from `/specs/004-llm-provider-adapters/`
**Prerequisites**: `plan.md` (required), `spec.md` (required for user stories), `research.md`, `data-model.md`, `contracts/llm-provider-api.md`, `quickstart.md`

**Tests**: Required by Constitution Principle VII and `AGENTS.md`. All tests use synthetic payloads, mocked subprocesses, mocked HTTP endpoints, and `InMemoryCredentialStore`.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Exact file paths included in every task description.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add the single OS-keyring runtime dependency and initialize the `standup_ai.providers` package scaffold.

- [X] T001 Add `keyring>=25.0` to project dependencies in `pyproject.toml` and verify editable install (`pip install -e ".[dev]"`)
- [X] T002 [P] Create provider package constants (`INTERNAL_SYNTHESIS_MARKER`, `INTERNAL_SYNTHESIS_CWD_NAME`, `GENERATION_BUDGET_SECONDS`, `DEFAULT_TIMEOUT_SECONDS`, `DEFAULT_OLLAMA_BASE_URL`, `KEYRING_SERVICE_NAME`) in `src/standup_ai/providers/constants.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core data models, protocols, privacy/output guardrails, and OS credential store abstraction that ALL user stories depend on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Create provider enums, dataclasses, and `ProviderError` exception in `src/standup_ai/providers/models.py`, enforcing canonical constraints from `data-model.md` for `CredentialReference.service`, `CredentialReference.account`, `ProviderConfig.provider_id`, `ProviderConfig.model`, `ProviderConfig.base_url`, `ProviderConfig.timeout_seconds`, `ProviderConfig.credential_ref`, `ProviderConfig.executable_path`, `ProviderAvailability.provider_id`, `ProviderAvailability.category`, `ProviderAvailability.state`, `ProviderAvailability.detected_models`, `ProviderDetectionReport.providers`, `ProviderDetectionReport.recommended_provider`, `ProviderDetectionReport.requires_explicit_choice`, `RedactedWorkItem.evidence_category`, `RedactedPayload.items`, `RedactedPayload.redacted`, `SynthesisRequest.payload`, `SynthesisRequest.language`, `SynthesisRequest.max_lines_per_block`, `SynthesisRequest.custom_instructions`, `DraftItem.text`, `DraftItem.inferred`, `AiNoteItem.text`, `AiNoteItem.evidence_category`, `AiNoteItem.inferred`, `StandupSynthesisDraft.completed_yesterday`, `StandupSynthesisDraft.planned_today`, `StandupSynthesisDraft.blockers_approvals_decisions`, `StandupSynthesisDraft.ai_specific_notes`, `SynthesisResponse.draft`, `SynthesisResponse.provider_id`, `SynthesisResponse.elapsed_ms`, `SynthesisResponse.within_budget`, `SynthesisResponse.residual_secrets_masked`, `ProviderError.code`, `ProviderError.provider_id`, `ProviderError.message`, and `ProviderError.remediation`
- [X] T004 [P] Define `LLMProvider` and `CredentialStore` protocols in `src/standup_ai/providers/contract.py` per `contracts/llm-provider-api.md`
- [X] T005 Implement shared privacy boundary gate (`RedactedPayload.redacted` validation per `data-model.md`), residual secret/password asterisk masking (`****` reusing `standup_ai.privacy.redactor._RULES`), untrusted-data prompt builder (`<untrusted_work_payload>` + `INTERNAL_SYNTHESIS_MARKER`), fail-fast `validate_synthesis_output` (no automatic retry), and secret-safe error sanitizer in `src/standup_ai/providers/guardrails.py`
- [X] T006 [P] Implement `OsKeyringCredentialStore` (failing with `CREDENTIAL_STORE_ERROR` if unavailable/locked, never falling back to plain text) and `InMemoryCredentialStore` in `src/standup_ai/providers/credentials.py`, plus non-secret `load_provider_config`/`save_provider_config` (rejecting raw secret keys/values) in `src/standup_ai/config.py`

**Checkpoint**: Foundation ready — all user stories can now be implemented independently.

---

## Phase 3: User Story 1 — Synthesize Using an Already-Authenticated Local Agent CLI (Priority: P1) 🎯 MVP

**Goal**: Support GitHub Copilot CLI (`copilot`) and Claude Code (`claude`) in non-interactive mode with all tools disabled, Windows-first subprocess/timeout handling, and dual-layer session self-exclusion.

**Independent Test**: Supply a synthetic redacted payload (including prompt-injection text) to `CopilotCliProvider` and `ClaudeCliProvider` via mocked subprocess execution; verify tool-disabling flags, timeout process-tree cleanup, validated `StandupSynthesisDraft` output, timing telemetry, and `scan_sessions` self-exclusion.

- [X] T007 [P] [US1] Implement Windows-first safe subprocess runner (`shutil.which` shim resolution, `shell=False`, UTF-8 `stdin`, isolated temp `cwd`, and `taskkill /F /T /PID` / process-group timeout cleanup) in `src/standup_ai/providers/subprocess_runner.py`
- [X] T008 [US1] Implement `CopilotCliProvider` (`--silent`, `--available-tools`, `--disable-builtin-mcps`, `--no-custom-instructions`, `--no-ask-user`, `--no-auto-update`, `--no-color`, `--sync-session=off`) and `ClaudeCliProvider` (`-p`, `--tools ""`, `--no-session-persistence`, `--output-format text`) with auth/availability probing, timing telemetry (`SynthesisResponse.elapsed_ms`, `SynthesisResponse.within_budget` per `data-model.md`), and dual-layer self-exclusion in `src/standup_ai/providers/agent_cli.py`
- [X] T009 [US1] Add session self-exclusion filter to `scan_sessions` in `src/standup_ai/ingestion/scanner.py` so sessions whose `cwd` matches `INTERNAL_SYNTHESIS_CWD_NAME` or whose events contain `INTERNAL_SYNTHESIS_MARKER` are skipped
- [X] T010 [P] [US1] Write unit tests covering Copilot CLI and Claude CLI flags, tool disabling against prompt-injection payloads, Windows `.cmd`/`.exe` shims and paths with spaces, unauthenticated vs missing binary errors, timeout process cleanup, and timing budget reporting in `tests/unit/test_agent_cli_providers.py`

**Checkpoint**: User Story 1 (MVP) is fully functional and independently testable.

---

## Phase 4: User Story 4 — Safe Guardrails, Failure Handling, and Swappable Provider Contract (Priority: P1)

**Goal**: Provide the unified provider factory/registry and verify all shared guardrails, fail-fast structured validation, residual `****` secret masking, and config validation across providers.

**Independent Test**: Run unit suites for `ProviderConfig`, `guardrails.py`, and `create_provider()` confirming privacy boundary enforcement, residual secret masking, fail-fast `INVALID_OUTPUT`, secret-free errors, and clean provider swapping.

- [X] T011 [US4] Implement `create_provider()` factory mapping every `ProviderId` to its concrete `LLMProvider` adapter with `ProviderConfig` validation in `src/standup_ai/providers/factory.py`
- [X] T012 [P] [US4] Write unit tests for `ProviderConfig` validation (`timeout_seconds <= 0`, Ollama loopback check, `openai_compatible` missing `base_url`), `SynthesisResponse.within_budget`, and `create_provider()` dispatch in `tests/unit/test_provider_models.py`
- [X] T013 [P] [US4] Write unit tests for `guardrails.py` covering unattested/raw transcript rejection (`PRIVACY_VIOLATION`), residual password/secret masking with `****` (`SynthesisResponse.residual_secrets_masked`), untrusted-data prompt framing, markdown-fenced JSON parsing, fail-fast `INVALID_OUTPUT` (zero retries), and error message secret sanitization in `tests/unit/test_provider_guardrails.py`

**Checkpoint**: Shared guardrails, validation, and provider factory are verified independently.

---

## Phase 5: User Story 2 — Synthesize Using a User-Supplied Direct API Key Provider (Priority: P2)

**Goal**: Support OpenAI, Anthropic, GitHub Models, and custom OpenAI-compatible endpoints using `urllib.request` with API keys stored exclusively in the OS credential store.

**Independent Test**: Inject `InMemoryCredentialStore` and mocked HTTP transport to verify valid synthesis, 401/403/429/timeout handling, missing key errors, and zero key leakage across config, logs, and `ProviderError`.

- [X] T014 [US2] Implement `OpenAiCompatibleProvider` (OpenAI, GitHub Models, custom OpenAI-compatible) and `AnthropicProvider` using `urllib.request`, `CredentialStore` lookup, timeout enforcement, structured error mapping (401/403 → `UNAUTHENTICATED`, 429 → `RATE_LIMITED`, timeout → `TIMEOUT`), and secret sanitization in `src/standup_ai/providers/direct_api.py`
- [X] T015 [P] [US2] Write unit tests for `OsKeyringCredentialStore` (mocked `keyring` + unavailable/locked keyring `CREDENTIAL_STORE_ERROR`), `InMemoryCredentialStore`, and `load_provider_config`/`save_provider_config` plain-text secret rejection in `tests/unit/test_credentials.py`
- [X] T016 [P] [US2] Write unit tests for OpenAI, Anthropic, GitHub Models, and custom OpenAI-compatible adapters covering valid JSON synthesis, missing/expired API key, 429 rate limiting, timeouts, malformed responses, and zero secret leakage in `tests/unit/test_direct_api_providers.py`

**Checkpoint**: User Story 2 is independently functional and tested.

---

## Phase 6: User Story 3 — Synthesize Offline Using a Local Model Provider (Ollama) & Auto-Detection (Priority: P3)

**Goal**: Support strict loopback-only Ollama for zero-egress offline synthesis, and implement unified first-run local provider auto-detection (`detect_local_providers`) honoring the multi-CLI explicit-choice rule.

**Independent Test**: Run mocked local Ollama tests (loopback enforcement, `/api/tags`, `/api/chat`, unreachable/missing-model errors) and detection tests covering 0, 1, and ≥2 local CLIs plus Ollama fallback.

- [X] T017 [US3] Implement `OllamaProvider` with strict loopback URL validation (`127.0.0.1`, `localhost`, `::1` per `ProviderConfig.base_url` in `data-model.md`), `/api/tags` probe and model listing, `/api/chat` JSON synthesis, and actionable unreachable/model-not-found/timeout errors in `src/standup_ai/providers/ollama.py`
- [X] T018 [US3] Implement `detect_local_providers()` in `src/standup_ai/providers/detection.py` enforcing `ProviderDetectionReport` rules from `data-model.md` (1 authenticated CLI → recommend it; ≥2 authenticated CLIs → `recommended_provider=None` and `requires_explicit_choice=True`; 0 CLIs + reachable Ollama → recommend Ollama; none → setup guidance)
- [X] T019 [P] [US3] Write unit tests for `OllamaProvider` covering strict loopback rejection of non-loopback URLs, `/api/tags` discovery, `/api/chat` synthesis, unreachable server, missing model, and timeout handling in `tests/unit/test_ollama_provider.py`
- [X] T020 [P] [US3] Write unit tests for `detect_local_providers()` covering 0/1/2+ installed/authenticated CLIs, explicit-choice rule when both Copilot CLI and Claude Code are available, Ollama fallback, and probe timeout bounds in `tests/unit/test_provider_detection.py`

**Checkpoint**: All 3 provider categories and auto-detection are independently functional and tested.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Wire public package exports, run cross-provider contract conformance and `scan_sessions` self-exclusion integration tests, verify full regression suite, and update project docs.

- [X] T021 Export public provider API from `src/standup_ai/providers/__init__.py` and re-export key symbols from `src/standup_ai/__init__.py`
- [X] T022 Write cross-provider contract conformance and end-to-end self-exclusion integration tests across all 3 provider categories (local CLI, Direct API, Ollama) verifying identical request/response shapes, privacy boundary, `****` masking, prompt-injection safety, and `scan_sessions` excluding synthesis sessions in `tests/integration/test_provider_contract_conformance.py`
- [X] T023 Run full test suite (`pytest`) to validate Spec 004 and zero regressions across Specs 001–003, and update `docs/specs-roadmap.md` and `docs/logbook.md` with Spec 004 completion status

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — starts immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — blocks all user story phases.
- **Phase 3 (US1 — Agent CLIs)**: Depends on Phase 2.
- **Phase 4 (US4 — Guardrails & Factory)**: Depends on Phase 2 (and wires concrete adapters from US1/US2/US3 as they land; `factory.py` can be completed alongside or right after US1–US3).
- **Phase 5 (US2 — Direct API Key)**: Depends on Phase 2 — independent of US1 and US3.
- **Phase 6 (US3 — Ollama & Detection)**: Depends on Phase 2 (`detection.py` also imports `CopilotCliProvider` and `ClaudeCliProvider` from US1).
- **Phase 7 (Polish & Conformance)**: Depends on Phases 3–6.

### Parallel Opportunities

- **Phase 1**: `T002` parallel with `T001`.
- **Phase 2**: `T004` and `T006` parallel after `T003` (or `T004`/`T005`/`T006` parallel once `models.py` exists).
- **Phase 3 (US1)**: `T007` and `T009` can run in parallel; `T010` after `T008`.
- **Phase 4 (US4)**: `T012` and `T013` run in parallel.
- **Phase 5 (US2)**: `T015` and `T016` run in parallel.
- **Phase 6 (US3)**: `T019` and `T020` run in parallel.
- **Cross-story**: US2 (`direct_api.py`) can be built in parallel with US1 (`agent_cli.py`) and US3 (`ollama.py`).

### Implementation Strategy

- **MVP First**: Complete Phases 1–3 (`T001–T010`) to deliver working local Agent CLI synthesis (`copilot` & `claude`) with tool disabling, Windows timeout handling, and session self-exclusion.
- **Incremental Delivery**: Add US4 (`factory.py` + guardrail tests), US2 (`direct_api.py` + OS keyring tests), US3 (`ollama.py` + `detect_local_providers`), and finish with Phase 7 contract conformance & regression validation.

---

## Phase 8: Convergence

- [X] T024 Add automated real-subprocess timeout and process-tree termination tests for `run_subprocess` in `tests/unit/test_agent_cli_providers.py` verifying simulated hangs terminate within 2 seconds of the configured timeout with no orphaned child processes per SC-006, FR-009 (partial)
- [X] T025 Expose `OpenAiCompatibleProvider` and `AnthropicProvider` from `src/standup_ai/providers/direct_api.py` and re-export them in `src/standup_ai/providers/__init__.py` to match the documented adapter names per plan: direct_api.py, contracts/llm-provider-api.md (partial)
- [X] T026 Add explicit unit tests in `tests/unit/test_agent_cli_providers.py` covering Unicode payload UTF-8 round-trip preservation and Windows executable/workspace paths containing spaces and backslashes without shell-quoting corruption per FR-011 (partial)
