---

description: "Actionable, dependency-ordered task list for Spec 003: Local Git Inspection and Deterministic Signals"
---

# Tasks: Local Git Inspection and Deterministic Signals

**Input**: Design documents from `/specs/003-local-git-and-deterministic-signals/`

**Prerequisites**: `plan.md` (required), `spec.md` (required for user stories), `research.md`, `data-model.md`, `contracts/signals-and-sources-api.md`, `quickstart.md`

**Tests**: Included per repository `AGENTS.md` and `plan.md` / `quickstart.md` requirements (using anonymized synthetic sessions and ephemeral `tmp_path` Git repositories only).

**Organization**: Tasks are grouped by user story (US1 → US2 → US3) so each increment can be implemented and validated independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths are included in every task description

## Path Conventions

- Single Python package layout: `src/standup_ai/` and `tests/` at repository root.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize the new `sources/` and `signals/` subpackages inside `src/standup_ai/`.

- [X] T001 Create package scaffolding files `src/standup_ai/sources/__init__.py` and `src/standup_ai/signals/__init__.py` per `plan.md`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Define the shared optional-source contract and immutable domain models required by all three user stories.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T002 [P] Implement `SourceStatus`, `OptionalSourceResult`, and `OptionalSource` protocol in `src/standup_ai/sources/contract.py` (enforcing `OptionalSourceResult.source_id`, `OptionalSourceResult.status`, and `OptionalSourceResult.skip_reason` constraints per `data-model.md`) and re-export them in `src/standup_ai/sources/__init__.py`
- [X] T003 [P] Implement immutable signal domain models (`EvidenceCategory`, `GitCommitInfo`, `LocalGitWorkspaceSnapshot`, `ExternalMergeSignal`, `EvidenceItem`, `WorkItem`, `EnrichmentReport`) in `src/standup_ai/signals/models.py` (enforcing `EvidenceCategory`, `GitCommitInfo.timestamp`, `GitCommitInfo.subject`, `LocalGitWorkspaceSnapshot.active_branch`, `LocalGitWorkspaceSnapshot.remote_default_branch`, `EvidenceItem.category`, `EvidenceItem.inferred`, `WorkItem.work_item_id`, `WorkItem.primary_category`, `WorkItem.first_activity_at`, and `WorkItem.last_activity_at` per `data-model.md`)
- [X] T004 [P] Write unit tests for `SourceStatus` and `OptionalSourceResult` validation rules (`source_id` non-empty, `skip_reason` required when `status != SourceStatus.OK`) in `tests/unit/test_source_contract.py`

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Classify Agent Activity from Deterministic Signals and Local Git (Priority: P1) 🎯 MVP

**Goal**: Inspect allowed session workspaces via zero-auth, zero-network local Git and classify every compacted session into the four deterministic evidence categories (`applied_validated`, `applied_pending_review`, `proposed_research`, `prose_inferred` with `inferred=True`), with Windows path normalization and optional external merge-signal support.

**Independent Test**: Feed synthetic compacted sessions (file edits, read-only research, unchecked plans, prose-only) alongside ephemeral local Git repositories (merged on `origin/main`, dirty working tree, unpushed commits, pushed unmerged branch) and verify each session receives the exact deterministic classification and evidence summary.

### Tests for User Story 1

> **NOTE: Write these tests FIRST and verify they FAIL before implementation.**

- [X] T005 [P] [US1] Write unit tests for local Git workspace inspection (HEAD active branch, dirty/uncommitted file paths, `--all` in-window commits, repo `user.email`/`user.name` author filtering with warning fallback, unpushed commit detection, remote default branch merge verification, `redact_text()` scrubbing on commit subjects and branch names, workspace path deduplication, and Windows path normalization) in `tests/unit/test_local_git.py`
- [X] T006 [P] [US1] Write unit tests for deterministic 4-category classification (`applied_validated`, `applied_pending_review`, `proposed_research`, `prose_inferred` with `inferred=True`, mixed edits + unchecked plan preservation, reverted/discarded edits warning, `ExternalMergeSignal` merge upgrade, and strict time-window event filtering) in `tests/unit/test_classifier.py`

### Implementation for User Story 1

- [X] T007 [US1] Implement zero-auth, zero-network local Git inspector `inspect_local_git_workspaces()` in `src/standup_ai/signals/local_git.py` using stdlib `subprocess.run(..., shell=False)` with `GIT_OPTIONAL_LOCKS=0`, `GIT_TERMINAL_PROMPT=0`, normalized Windows path matching, workspace deduplication, `origin/HEAD` → `origin/main` → `origin/master` resolution, author-filtered `--all` in-window commit scanning, unpushed/merged detection, and `redact_text()` scrubbing for `GitCommitInfo.subject` and `LocalGitWorkspaceSnapshot.active_branch` per `data-model.md`
- [X] T008 [US1] Implement deterministic 4-category evidence classifier `classify_session_evidence()` in `src/standup_ai/signals/classifier.py` enforcing `EvidenceItem.category` and `EvidenceItem.inferred` per `data-model.md`, canonical editing-tool detection, strict time-window event attribution, mixed-session unchecked plan preservation, reverted-edit warnings, and `ExternalMergeSignal` merge verification

**Checkpoint**: User Story 1 is independently functional and testable (MVP).

---

## Phase 4: User Story 2 - Match Work to Tickets and De-duplicate Across Sessions and Agents (Priority: P2)

**Goal**: Extract configurable ticket keys from branch names, session prompts/titles, and local Git commits, and merge overlapping multi-session, multi-agent (Claude Code + Copilot CLI), and commit activity into unified `WorkItem` records while preserving ticketless work and strict time-window boundaries.

**Independent Test**: Supply multiple synthetic sessions across Claude Code and Copilot CLI plus local commits mentioning `PROJ-123`, a ticketless investigation session, and a multi-day session spanning midnight; verify unified ticket-grouped `WorkItem` collapsing, `related_tickets`, ticketless workspace/branch grouping, and strict in-window timestamp attribution.

### Tests for User Story 2

- [X] T009 [P] [US2] Write unit tests for ticket key extraction (default uppercase regex, false-positive exclusions such as `UTF-8`/`SHA-256`/`ISO-8601`, configurable custom pattern, branch > prompt > commit primary-ticket precedence, `related_tickets`) and multi-agent/commit de-duplication (Claude Code + Copilot CLI collapse, ticketless `(workspace, branch)` grouping, `WorkItem.primary_category` precedence, strict time-window bounds) in `tests/unit/test_tickets_and_dedup.py`

### Implementation for User Story 2

- [X] T010 [P] [US2] Implement configurable ticket key extraction (`DEFAULT_TICKET_PATTERN`, technical-token false-positive exclusion, and branch > prompt > commit primary-ticket precedence returning primary + related tickets) in `src/standup_ai/signals/tickets.py`
- [X] T011 [US2] Implement multi-session, multi-agent, and local Git commit de-duplication `deduplicate_work_items()` in `src/standup_ai/signals/deduplicator.py` enforcing `WorkItem.work_item_id`, `WorkItem.primary_category`, `WorkItem.first_activity_at`, and `WorkItem.last_activity_at` per `data-model.md`, preserving ticketless work items grouped by normalized workspace and branch (depends on T008, T010)

**Checkpoint**: User Stories 1 and 2 both work independently and together.

---

## Phase 5: User Story 3 - Shared Optional-Source Contract and Graceful Degradation (Priority: P3)

**Goal**: Expose the end-to-end `enrich_sessions()` pipeline where local Git conforms strictly to `OptionalSourceResult`, degrades gracefully for disabled config, missing `git`, non-Git/corrupted repos, unborn/detached HEAD, missing remotes, and per-workspace timeouts, respects Spec 002's workspace allowlist, and never falsely emits `applied_validated`.

**Independent Test**: Run `enrich_sessions()` with local Git disabled, `git` unavailable, non-Git/corrupted/remote-less/unborn/detached workspaces, and timeout simulation; verify valid `EnrichmentReport` output with explicit `OptionalSourceResult` status and `skip_reason`, zero `applied_validated` classifications, and `< 3.0s` execution across 10 temporary Windows Git workspaces.

### Tests for User Story 3

- [X] T012 [P] [US3] Add graceful-degradation unit tests covering `enabled=False` (`SourceStatus.SKIPPED`), missing `git` binary (`SourceStatus.ERROR`), non-Git folders, corrupted `.git`, unborn branch, detached HEAD, missing remote default branch, and per-workspace timeouts (`SourceStatus.PARTIAL`/`ERROR`) in `tests/unit/test_local_git.py` and `tests/unit/test_source_contract.py`

### Implementation for User Story 3

- [X] T013 [US3] Harden per-workspace and source-level degradation in `src/standup_ai/signals/local_git.py` so disabled config, missing `git` executable, non-Git directories, corrupted metadata, unborn/detached HEAD, missing remotes, and subprocess timeouts never raise unhandled exceptions and always populate `OptionalSourceResult.status` and non-empty `OptionalSourceResult.skip_reason` per `data-model.md`
- [X] T014 [US3] Implement `enrich_sessions()` orchestrator in `src/standup_ai/signals/pipeline.py` wiring Spec 002 `PrivacyPipelineResult`, optional `inspect_local_git_workspaces()`, `classify_session_evidence()`, ticket matching, `deduplicate_work_items()`, and `ExternalMergeSignal` inputs into `EnrichmentReport`, and export Spec 003 public symbols in `src/standup_ai/signals/__init__.py` and `src/standup_ai/__init__.py`
- [X] T015 [US3] Write end-to-end integration tests with ephemeral `tmp_path` synthetic Git repositories covering all 4 evidence categories, multi-agent de-duplication, disabled/missing-git/non-Git/remote-less degradation (never emitting `applied_validated`), secret redaction on Git text, allowlist-only workspace scoping, and the 10-workspace `< 3.0s` Windows performance benchmark in `tests/integration/test_signals_pipeline.py`

**Checkpoint**: All three user stories and the end-to-end pipeline are complete and independently verified.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Final documentation alignment and full-suite regression validation.

- [X] T016 [P] Update Spec 003 status in `docs/specs-roadmap.md` and append a concise milestone entry in `docs/logbook.md`
- [X] T017 Run quickstart validation commands from `specs/003-local-git-and-deterministic-signals/quickstart.md` and full test suite (`pytest -q`) to confirm Specs 001 + 002 + 003 pass cleanly

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — BLOCKS all user stories.
- **Phase 3 (US1 — P1 MVP)**: Depends on Phase 2.
- **Phase 4 (US2 — P2)**: Depends on Phase 2 (and integrates with US1's classifier output in T011).
- **Phase 5 (US3 — P3)**: Depends on Phase 2, US1 (`local_git.py`, `classifier.py`), and US2 (`tickets.py`, `deduplicator.py`) for full `enrich_sessions()` orchestration in T014–T015.
- **Phase 6 (Polish)**: Depends on all user stories completing.

### Parallel Opportunities

- **Phase 2**: T002, T003, and T004 touch different files and can run in parallel.
- **Phase 3 (US1)**: T005 and T006 can be written in parallel; T007 and T008 can then run in parallel once tests are in place.
- **Phase 4 (US2)**: T009 and T010 can run in parallel before T011.
- **Phase 5 (US3)**: T012 can be authored while hardening T013, followed by T014 and T015.

---

## Parallel Example: User Story 1

```bash
# Author US1 unit tests in parallel:
Task: "T005 [P] [US1] Write unit tests for local Git workspace inspection in tests/unit/test_local_git.py"
Task: "T006 [P] [US1] Write unit tests for deterministic 4-category classification in tests/unit/test_classifier.py"

# Implement US1 modules in parallel once tests fail as expected:
Task: "T007 [US1] Implement inspect_local_git_workspaces() in src/standup_ai/signals/local_git.py"
Task: "T008 [US1] Implement classify_session_evidence() in src/standup_ai/signals/classifier.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (User Story 1: local Git inspector + 4-category deterministic classifier + unit tests).
3. **STOP and VALIDATE**: Run `pytest tests/unit/test_source_contract.py tests/unit/test_local_git.py tests/unit/test_classifier.py -v`.

### Incremental Delivery

1. Phase 1 + Phase 2 → Shared contract & immutable models ready.
2. Phase 3 (US1) → Deterministic local Git + 4-category evidence classification (MVP).
3. Phase 4 (US2) → Ticket extraction + multi-agent/commit de-duplication into `WorkItem`s.
4. Phase 5 (US3) → Graceful degradation hardening + `enrich_sessions()` pipeline + ephemeral-repo integration & 10-workspace benchmark.
5. Phase 6 (Polish) → Roadmap/logbook updates + full `pytest -q` regression check.

## Phase 7: Convergence

- [X] T018 Redact all Git-derived branch and path metadata, including `remote_default_branch`, `uncommitted_files`, and `GitCommitInfo.changed_files`, before returning snapshots; add secret-redaction regression tests per FR-013 (partial)
- [X] T019 Match merged commits only against session-specific edited files, branch, or prompt ticket keys; add a regression test proving an unrelated merged ticket cannot validate session edits per FR-006 (partial)
- [X] T020 Filter in-window commits by author timestamp without pruning them first by committer-date `--since`/`--until`; add author/committer boundary tests per FR-004 and FR-011 (partial)

## Phase 8: Convergence

- [X] T021 Require branch, commit SHA, or ticket correlation before an external merged signal validates session work; treat workspace path only as scope and add a regression test per FR-012 (contradicts)
- [X] T022 Redact or withhold remaining Git-derived paths and commit identity fields before exposing snapshots downstream; add synthetic secret-redaction tests per FR-013 (partial)

## Phase 9: Convergence

- [X] T023 Filter `session.events` to `privacy_result.time_window` when assembling `prompt` for `match_session_ticket()` in `src/standup_ai/signals/pipeline.py` and add a multi-day regression test verifying out-of-window user messages do not contribute ticket keys per FR-008, FR-011, US2/AC4 (partial)
