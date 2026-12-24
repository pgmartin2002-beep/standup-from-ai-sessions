# Research: Demo Mode (`007-demo-mode`)

## Decision 1: Bundled Synthetic Dataset Packaging & Resolution
- **Decision**: Place the read-only synthetic demo dataset inside `src/standup_ai/demo/data/` and declare package data in `pyproject.toml` so `importlib.resources.files("standup_ai.demo")` locates it reliably from editable installs, wheels, and any working directory on Windows.
- **Rationale**: Keeps the bundled dataset self-contained within the installed Python package with zero runtime downloads, zero dependence on repository checkout layout, and one single source of truth shared between `--demo` and the automated E2E test suite.
- **Alternatives considered**:
  - Storing fixtures only under `tests/fixtures/`: Rejected because `tests/` is not shipped in built wheels, which would break `standup-ai --demo` for installed users.
  - Generating synthetic files into a temp directory at startup: Rejected because static versioned fixture files under `src/standup_ai/demo/data/` directly exercise the real `ClaudeV1Parser` and `CopilotV1Parser` disk readers and are easier to audit for synthetic-only compliance (Principle VII).

## Decision 2: Strict Host-Machine Isolation in Demo Mode
- **Decision**: When `demo_mode=True`, `StandupWebService`:
  1. Uses `SessionSourcePaths` pointing strictly to the packaged `src/standup_ai/demo/data/claude_projects` and `src/standup_ai/demo/data/copilot_home` directories.
  2. Stores `PrivacySettings`, `WorkingSchedule`, `ProviderConfig`, `StandupPreferences`, and `last_generated_at` solely in memory (never reading or writing `config_dir` files or `state.json`).
  3. Passes synthetic `LocalGitWorkspaceSnapshot` and `ExternalMergeSignal` objects into `enrich_sessions(..., git_snapshots_override=...)` so `inspect_local_git_workspaces` never invokes `git` subprocesses against host directories.
  4. Never queries the OS credential store unless the user explicitly switches to a live API-key provider during the demo session.
- **Rationale**: Guarantees 0 reads and 0 writes to real user session folders, real Git repositories, real config files, or real credentials (FR-002, FR-003, SC-004).
- **Alternatives considered**:
  - Writing demo config to a temporary directory: Unnecessary disk I/O and cleanup risk; pure in-memory state is simpler, faster, and guarantees zero disk mutations.

## Decision 3: Deterministic Reference Clock for Time Window Alignment
- **Decision**: Bundle a fixed `reference_now_iso` timestamp in `demo_context.json` (e.g., `2026-03-19T09:00:00+00:00`, a Thursday) with synthetic session events on the previous working day (`2026-03-18`). In demo mode, `StandupWebService` uses `now_fn = lambda: dataset.reference_now`.
- **Rationale**: Ensures the default `previous_working_day` time window always matches the bundled synthetic sessions regardless of the calendar date, weekday, or timezone when a user or CI runs `--demo`.
- **Alternatives considered**:
  - Rewriting fixture timestamps dynamically at startup: Would require mutating files or duplicating parsing logic; injecting `now_fn` (already supported by `StandupWebService.__init__`) is clean and deterministic.

## Decision 4: Deterministic Offline Demo Provider (`demo_mock`)
- **Decision**: Add `ProviderId.DEMO_MOCK = "demo_mock"` and `ProviderCategory.DEMO = "demo"` implemented by `DemoOfflineProvider` (`src/standup_ai/demo/provider.py`) conforming to the `LLMProvider` protocol.
- **Rationale**:
  - Flows through the exact same `generate_standup_draft()` pipeline (`prompt_builder` → `provider.synthesize()` → `postprocess` → `formatter`), verifying the full Spec 004 + Spec 005 pipeline offline.
  - Derives its 4-block JSON response directly from `request.payload.items` and `request.language` (`en` and `es` natively localized, graceful English fallback for other codes), so unchecking sessions or changing the allowlist visibly changes the generated standup.
  - Excluded from `detect_providers()` in normal (non-demo) mode so real runs are unaffected; prepended as the default available provider in demo mode.
- **Alternatives considered**:
  - Returning a hardcoded static markdown string from `StandupWebService`: Rejected because it would bypass `generate_standup_draft()`, ignore session toggles, and fail to exercise Spec 005 post-processing and formatting.

## Decision 5: Synthetic GitHub, Jira, and Calendar Context
- **Decision**: Represent synthetic GitHub PRs/reviews, Jira tickets, and Calendar meetings in `demo_context.json` as structured `DemoOptionalContext` models. In demo mode, `StandupWebService` surfaces `github`, `jira`, and `calendar` as `SourceStatusItemDTO(status="ok")` entries and attaches workspace-matched synthetic context signals to the redacted `RedactedPayload` items and `DemoOfflineProvider` output.
- **Rationale**: Spec 007 precedes optional live integrations (Specs 009–012). Representing them as structured synthetic optional sources satisfies FR-005 and FR-009 now without coupling to unbuilt OAuth/API clients.
