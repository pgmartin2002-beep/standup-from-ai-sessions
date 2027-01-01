---

description: "Actionable task list for Spec 008: Packaging, Community README, and Release"
---

# Tasks: Packaging, Community README, and Release

**Input**: Design documents from `/specs/008-packaging-and-release/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/packaging-and-release-contract.md`, `quickstart.md`

**Tests**: Required by Constitution Principle VII ("Every implemented spec MUST include automated tests in `tests/` covering its acceptance criteria and edge cases").

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1–US5)
- Exact file paths are included in every task

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Ensure repository directories and package metadata structure are ready for distribution, screenshots, and CI/release workflows.

- [x] T001 Enrich PEP 621 package metadata (`readme`, `license`, `authors`, `keywords`, `classifiers`, `project.urls`) and verify bundled package-data entries (`standup_ai.web`, `standup_ai.demo`) in `pyproject.toml` per `data-model.md` (`PackageVersionMetadata.version`, `PackageVersionMetadata.package_name`, `PackageVersionMetadata.cli_command`, `PackageVersionMetadata.min_python`).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Canonical version module and module entrypoint required by CLI, README, CI, release workflow, and packaging tests.

- [x] T002 [P] Create canonical version and changelog-section extraction helper in `src/standup_ai/version.py` implementing `get_version()`, `FALLBACK_VERSION`, and `extract_release_notes()` per `data-model.md` (`PackageVersionMetadata.version`, `ReleaseNotesEntry.version`).
- [x] T003 [P] Create module execution fallback entrypoint (`python -m standup_ai`) in `src/standup_ai/__main__.py` delegating to `standup_ai.cli:main`.
- [x] T004 Re-export `__version__` from `src/standup_ai/__init__.py` using `src/standup_ai/version.py`.

**Checkpoint**: Canonical version resolution and `python -m standup_ai` fallback are ready.

---

## Phase 3: User Story 1 - One-Command Windows Install and Launch (Priority: P1) 🎯 MVP

**Goal**: Provide reliable CLI version reporting, actionable Windows missing/outdated runtime guidance, and verified bundled-asset loading outside the source checkout.

**Independent Test**: Run `standup-ai --version`, `python -m standup_ai --version`, test `check_runtime_version((3, 10))`, and verify wheel install in an isolated venv outside the repo directory loads UI static assets and demo dataset without errors.

### Implementation for User Story 1

- [x] T005 [US1] Add `--version` / `-V` flag and `check_runtime_version()` guard (enforcing `PackageVersionMetadata.min_python` from `data-model.md` with Windows `winget` / `python.org` guidance) in `src/standup_ai/cli.py`.
- [x] T006 [US1] Verify static UI asset loading and demo dataset loading work cleanly independent of current working directory in `tests/test_packaging_and_release.py` (testing `standup-ai --version`, `python -m standup_ai --version`, `check_runtime_version`, and `importlib.resources` / `STATIC_DIR` resolution).

**Checkpoint**: User Story 1 CLI and packaging invariants are implemented and tested.

---

## Phase 4: User Story 2 - Newcomer-Friendly Community README with Screenshots and Demo Guide (Priority: P1)

**Goal**: Deliver a complete, approachable `README.md` for newcomers with anonymized `--demo` screenshots, single-command Windows install/launch, Demo Mode walkthrough, privacy explanation, optional sources, and Windows troubleshooting.

**Independent Test**: Verify every required section, working relative screenshot links under `docs/screenshots/`, and zero real user paths/secrets in `README.md` and screenshots.

### Implementation for User Story 2

- [x] T007 [US2] Capture anonymized Demo Mode UI screenshots (`docs/screenshots/demo-sessions-preview.png` and `docs/screenshots/demo-standup-draft.png`) by running `standup-ai --demo --no-browser` locally and capturing via Playwright.
- [x] T008 [US2] Write the complete newcomer-friendly community documentation in `README.md` covering: what the app does and replaces, embedded screenshots from `docs/screenshots/`, Windows prerequisites & single-command install/launch, Demo Mode without sessions, privacy model, optional sources (local Git active; GitHub/Jira/Outlook 365/Google Calendar clearly marked as planned), and Windows troubleshooting.

**Checkpoint**: Newcomers can understand, install, launch, and try Demo Mode from `README.md` alone.

---

## Phase 5: User Story 3 - Documented Update, Uninstall, and Clean Data Removal (Priority: P2)

**Goal**: Ensure `README.md` includes a single documented update command and complete Windows uninstall + local settings + Windows Credential Manager cleanup instructions.

**Independent Test**: Verify `README.md` documents the update command, uninstall command, `%APPDATA%\standup-from-ai-sessions` deletion (`LocalUserDataFootprint.config_dir_windows`), and Windows Credential Manager cleanup for `standup-from-ai-sessions` (`LocalUserDataFootprint.credential_service_name`).

### Implementation for User Story 3

- [x] T009 [US3] Add Update, Uninstall, Local Settings Cleanup (`LocalUserDataFootprint.config_dir_windows`), and Windows Credential Manager Cleanup (`LocalUserDataFootprint.credential_service_name`, `LocalUserDataFootprint.cli_install_location` per `data-model.md`) sections to `README.md`.
- [x] T010 [US3] Add automated documentation contract assertions in `tests/test_packaging_and_release.py` verifying all required README sections, update/uninstall/credential-cleanup commands, and relative screenshot file existence.

**Checkpoint**: Update and clean-uninstall instructions are complete and contract-tested.

---

## Phase 6: User Story 4 - Automated Windows CI on Every Pull Request and Versioned Releases (Priority: P2)

**Goal**: Run automated tests and isolated wheel-install smoke checks on Windows for every PR, and provide `CHANGELOG.md` + versioned GitHub Release automation.

**Independent Test**: Validate `.github/workflows/ci.yml` and `.github/workflows/release.yml` YAML structure, `windows-latest` runner, PR triggers, tag-version parity checks, and `CHANGELOG.md` release notes extraction in automated tests.

### Implementation for User Story 4

- [x] T011 [P] [US4] Create concise versioned release notes in `CHANGELOG.md` following Keep a Changelog format (`ReleaseNotesEntry.version`, `ReleaseNotesEntry.release_date`, `ReleaseNotesEntry.summary_bullets` per `data-model.md`).
- [x] T012 [P] [US4] Create Windows CI workflow in `.github/workflows/ci.yml` running `pytest` and isolated wheel-install asset smoke test on `windows-latest` for every PR to `main` and push to `main`.
- [x] T013 [P] [US4] Create versioned release workflow in `.github/workflows/release.yml` triggered on `v*.*.*` tags on `windows-latest` that checks tag/package/changelog version parity, runs `pytest`, builds wheel/sdist, extracts release notes from `CHANGELOG.md`, and publishes a GitHub Release.
- [x] T014 [US4] Add automated tests for `CHANGELOG.md` release-notes extraction, version parity (`pyproject.toml` == `standup_ai.__version__` == `CHANGELOG.md`), and CI/Release workflow YAML contracts in `tests/test_packaging_and_release.py`.

**Checkpoint**: Windows CI and versioned release automation are in place and tested.

---

## Phase 7: User Story 5 - Clean-Machine Release Verification Protocol (Priority: P3)

**Goal**: Provide a literal, repeatable clean-Windows release verification checklist and execute an isolated wheel-install verification outside the repository checkout.

**Independent Test**: Execute the isolated clean-environment wheel install and asset/demo/CLI verification commands from `specs/008-packaging-and-release/quickstart.md` and confirm `docs/release-verification.md` covers all 6 `CleanWindowsVerificationRecord` stages.

### Implementation for User Story 5

- [x] T015 [P] [US5] Create literal clean-Windows release verification checklist in `docs/release-verification.md` covering all 6 stages of `CleanWindowsVerificationRecord` from `data-model.md` (fresh install → copied demo draft → real-session draft → update → uninstall & data/credential cleanup).
- [x] T016 [US5] Run isolated wheel build and clean-venv install verification outside the repository directory per `specs/008-packaging-and-release/quickstart.md` and confirm `standup-ai --version`, static UI assets, and demo mode API smoke test pass.

**Checkpoint**: Release verification protocol is documented and clean-environment wheel install is verified.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Final regression verification, roadmap status update, and project logbook update.

- [x] T017 Run full test suite (`pytest`) and confirm 0 failures and 0 regressions across Specs 001–008.
- [x] T018 [P] Update Spec 008 status in `docs/specs-roadmap.md` and append a concise milestone entry to `docs/logbook.md` per `AGENTS.md`.

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phase 3 (US1)**
- **Phase 4 (US2)** & **Phase 5 (US3)** both edit `README.md` (can be authored together cleanly in sequence or combined pass)
- **Phase 6 (US4)** tasks T011, T012, T013 are fully parallelizable (`[P]`) after Phase 2
- **Phase 7 (US5)** task T015 is parallelizable; T016 runs after Phase 3 + Phase 4
- **Phase 8 (Polish)** runs after all user story phases complete

## Implementation Strategy

- **MVP Scope**: Phase 1 + Phase 2 + Phase 3 (US1) + Phase 4 (US2) delivers a Windows-installable package with `--version`, runtime guard, and a complete community README with demo screenshots.
- **Full Spec 008**: Complete Phases 5–8 to deliver clean uninstall/credential docs, Windows CI, versioned release workflow, clean-machine verification checklist, and full regression validation.
