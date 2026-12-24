# Tasks: Demo Mode (`007-demo-mode`)

**Input**: Design documents from `/specs/007-demo-mode/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/demo-api.md`

## Phase 1: Setup (Packaging & Demo Package Skeleton)

- [x] T001 Update `pyproject.toml` to include `standup_ai.demo` package data (`data/*.json`, `data/claude_projects/*/*.jsonl`, `data/copilot_home/session-state/*/*`)
- [x] T002 Create `src/standup_ai/demo/__init__.py` and `src/standup_ai/demo/models.py` defining `DemoGitHubItem`, `DemoJiraItem`, `DemoCalendarItem`, `DemoOptionalContext`, and `DemoDataset`

---

## Phase 2: Foundational (Bundled Synthetic Dataset, Signal Hook & Offline Provider)

- [x] T003 [P] Create bundled synthetic Claude Code JSONL sessions under `src/standup_ai/demo/data/claude_projects/` covering two allowed work workspaces (`acme-payments` with synthetic secret string and file edits for `AUTH-412`, `acme-analytics` with file edits for `DATA-108`), a denylisted subfolder (`acme-payments\scratch-experiments`), and a non-allowlisted personal workspace (`weekend-chess-bot`)
- [x] T004 [P] Create bundled synthetic Copilot CLI session folders under `src/standup_ai/demo/data/copilot_home/session-state/` (`workspace.yaml` + `events.jsonl`) covering `AUTH-412` companion session, `PLAT-205` research/proposed session, and `OPS-99` prose-only session
- [x] T005 Create `src/standup_ai/demo/data/demo_context.json` with `reference_now_iso`, `default_allowlist`, `default_denylist`, synthetic local Git snapshots, synthetic PR merge signals, and synthetic GitHub/Jira/Calendar context items
- [x] T006 Implement `src/standup_ai/demo/loader.py` (`load_demo_dataset()`) using `importlib.resources` to load `demo_context.json` and resolve bundled synthetic session directories cleanly on Windows and POSIX
- [x] T007 Update `src/standup_ai/signals/pipeline.py` (`enrich_sessions`) to accept optional `git_snapshots_override: dict[str, LocalGitWorkspaceSnapshot] | None = None` so demo mode never shells out to `git` on the host machine
- [x] T008 Update `src/standup_ai/providers/models.py` and `src/standup_ai/providers/factory.py` to add `ProviderCategory.DEMO` and `ProviderId.DEMO_MOCK` (excluded from normal-mode `detect_providers()`)
- [x] T009 Implement `src/standup_ai/demo/provider.py` (`DemoOfflineProvider`) conforming to `LLMProvider` that deterministically generates a 4-block JSON standup from `SynthesisRequest.payload` and `request.language` (`en`, `es`, plus graceful English fallback), reflecting checked sessions and evidence categories (`[inferred]` for prose-only)

---

## Phase 3: User Story 1 & 2 — Zero-Setup Demo Launch, Isolation & Interactive Privacy Controls (P1)

- [x] T010 [US1] [US2] Update `src/standup_ai/web/schemas.py` to add `demo_mode: bool = False` to `BootstrapResponseDTO` and `StandupPreviewDTO`
- [x] T011 [US1] [US2] [US3] [US4] Update `src/standup_ai/web/service.py` (`StandupWebService`) to support `demo_mode: bool = False`: in-memory settings/state isolation (zero reads/writes to `config_dir` or `state.json`), bundled demo dataset paths, deterministic `reference_now`, synthetic Git snapshot injection, synthetic GitHub/Jira/Calendar source statuses & payload enrichment, `demo_mock` default provider with optional live provider switching, and `reset_demo()`
- [x] T012 [US1] [US2] Update `src/standup_ai/web/app.py` to expose `POST /api/demo/reset` (returns updated `BootstrapResponseDTO` in demo mode, HTTP 400 otherwise)
- [x] T013 [US1] Update `src/standup_ai/cli.py` to add `--demo` flag launching `StandupWebService(demo_mode=True)` with clear console banner and ignoring host config/session path flags

---

## Phase 4: User Story 3 & 4 — Demo Mode Web UI Banner, Offline/Live Provider UX & Reset (P1/P2)

- [x] T014 [US1] [US2] [US3] [US4] Update `src/standup_ai/web/static/index.html`, `src/standup_ai/web/static/styles.css`, and `src/standup_ai/web/static/app.js` to display a persistent Demo Mode banner with a Reset Demo button, show `Demo Offline (Deterministic)` in the provider selector when in demo mode (while allowing optional live provider selection and fallback), and render synthetic GitHub/Jira/Calendar source badges

---

## Phase 5: User Story 5 — Unit Tests & Reusable E2E Verification Suite (P2)

- [x] T015 [P] [US1] [US2] Create `tests/unit/test_demo_dataset.py` validating bundled dataset loading, synthetic Claude Code + Copilot CLI parsing, workspace allowlist/denylist exclusion, and synthetic secret redaction
- [x] T016 [P] [US3] Create `tests/unit/test_demo_provider.py` validating `DemoOfflineProvider` determinism, 4-block structure, <=6 lines per block, session toggle responsiveness, `[inferred]` tagging, `en`/`es`/fallback localization, and zero network calls
- [x] T017 [US1] [US2] [US3] [US4] [US5] Create `tests/e2e/test_demo_mode_e2e.py` reusing the bundled demo dataset through the full FastAPI + CLI workflow: `--demo` launch, bootstrap, workspace allowlist/denylist edits, session toggling, redacted payload inspection, offline 4-block generation, zero-LLM Slack/Teams toggle, Spanish regeneration, optional live provider selection + error fallback, reset demo, and strict host filesystem isolation (0 reads/writes to real config/session paths and 0 `git` subprocesses)

---

## Phase 6: Polish, Convergence & Documentation

- [x] T018 Run full test suite (`pytest`) to verify 100% pass rate with zero regressions across Specs 001–007
- [x] T019 Update `docs/logbook.md` with Spec 007 completion entry and verify `specs/007-demo-mode/tasks.md` checkboxes
