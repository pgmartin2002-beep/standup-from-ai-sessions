# Project Logbook (`standup-from-ai-sessions`)

Append-only engineering log recording meaningful milestones, decisions, and Spec Kit progress across contributors and AI agents (GitHub Copilot CLI, Claude Code).

## Rules for Contributors & Agents
- **Append at the bottom** (chronological order).
- **Log milestones, not micro-edits:** record completed Spec Kit phases (`specify`, `plan`, `tasks`, `implement`, `converge`), ADR decisions, roadmap changes, or notable blockers/resolutions.
- **Keep entries short** (3–5 bullets max) so any teammate or agent can catch up in seconds.
- **Never include secrets, tokens, or real user session data.**

### Entry Format
```markdown
## YYYY-MM-DD — <Short milestone title>
- **Agent / Contributor:** <e.g., Copilot CLI / Claude Code / @handle>
- **Branch / Spec:** `<branch-name>` (and `specs/NNN-...` if applicable)
- **Done:** <concise summary of what changed or was decided>
- **Next:** <clear next step or open blocker>
```

---

## 2026-12-21 — Intent, SDD structure, and Spec Kit initialization
- **Agent / Contributor:** Team + AI agents
- **Branch / Spec:** `docs/intent-and-sdd-structure`
- **Done:**
  - Added consolidated `docs/intent.md`, `AGENTS.md`, and base SDD folders (`docs/adr/`, `src/`, `tests/fixtures/`).
  - Initialized GitHub Spec Kit (`.specify/` and `.github/skills/speckit-*`).
  - Drafted proposed ADRs `001`–`004` (Windows packaging/UI, LLM provider strategy, integration auth, company policy & privacy).
  - Ratified `.specify/memory/constitution.md` v1.0.0 via `/speckit-constitution` (PR `#2`).
- **Next:** Define the V1 spec breakdown and accept ADRs `001`–`004`.

## 2026-12-22 — V1 Specs Roadmap, Project Logbook, and ADRs 001–004 Accepted
- **Agent / Contributor:** Copilot CLI
- **Branch / Spec:** `docs/intent-and-sdd-structure`
- **Done:**
  - Accepted ADRs `001`–`004` and confirmed **Python + FastAPI + lightweight static HTML/Vanilla JS UI** in `docs/adr/001-windows-packaging-and-ui.md`.
  - Created `docs/specs-roadmap.md` splitting V1 into 11 focused, single-responsibility specs (`001`–`011`, including separate specs for Outlook 365 and Google Calendar) with draft `/speckit-specify` inputs (keeping `specs/` clean so `create-new-feature.ps1` manages numbering).
  - Updated `docs/intent.md` to reflect accepted ADRs `001`–`004` and separate calendar specs.
  - Created `docs/logbook.md`, updated `AGENTS.md`, and added `CLAUDE.md` pointing to `AGENTS.md` so both Copilot CLI and Claude Code read recent entries on start and log completed milestones.
- **Next:** Commit docs/ADR updates and run `/speckit-specify` for `001-session-readers-and-time-window`.

## 2026-12-22 — Spec 001 (`session-readers-and-time-window`) created
- **Agent / Contributor:** Copilot CLI
- **Branch / Spec:** `docs/intent-and-sdd-structure` / `specs/001-session-readers-and-time-window`
- **Done:**
  - Ran `/speckit-specify` for `001-session-readers-and-time-window`: generated `specs/001-session-readers-and-time-window/spec.md`, persisted `.specify/feature.json`, and validated all 16 items in `checklists/requirements.md`.
  - Ran `/speckit-clarify` (3 questions resolved): fixed `previous_working_day` strictly to `00:00:00`–`23:59:59.999` (no overlap across dailies), set `events.jsonl` as primary + `session-store.db` as metadata/fallback for Copilot CLI, and preserved unknown-workspace sessions with `workspace_path = None` + warning so Spec 002 can exclude them by default and surface omitted paths to the user.
  - Ran `/speckit-plan`: generated `plan.md`, `research.md`, `data-model.md`, `contracts/ingestion-api.md`, and `quickstart.md` targeting Python `>=3.11` (`src/standup_ai/`, stdlib `dataclasses`/`sqlite3`/`zoneinfo` + `PyYAML` + `tzdata`, zero native C++ build on Windows); Constitution Check passed pre- and post-design (Principles I–VII).
  - Ran `/speckit-tasks`: generated `specs/001-session-readers-and-time-window/tasks.md` (30 tasks across 7 phases covering Setup, Foundational, US1–US4, synthetic fixtures, and `< 3s` 100-file benchmark).
- **Next:** Commit docs + Spec 001 design artifacts, optionally run `/speckit-analyze`, then start a fresh session for `/speckit-implement`.

## 2026-12-22 — Spec 001 implementation complete
- **Agent / Contributor:** Copilot CLI
- **Branch / Spec:** `001-session-readers-and-time-window` / `specs/001-session-readers-and-time-window`
- **Done:**
  - Implemented the Python package, versioned Claude Code and Copilot CLI readers, time-window/state utilities, scanner, public exports, and anonymized synthetic fixtures.
  - Completed all 30 Spec Kit tasks; `python -m pip install -e ".[dev]"` and `python -m pytest tests/ -v` pass (26 tests), including the 100-session performance check.
  - Updated the Spec 001 roadmap status.
- **Next:** Begin Spec 002 (workspace privacy and redaction).

## 2026-12-22 — Roadmap review and default time window
- **Agent / Contributor:** Claude Code
- **Branch / Spec:** `docs/roadmap-review-and-window` / `specs/001-session-readers-and-time-window`
- **Done:**
  - Roadmap: added `packaging-and-release` as 008 (GitHub, Jira and calendar shift to 009–011), delivery order, cross-cutting criteria and a post-v1 section with Teams calls; one calendar in v1, chosen in ADR-005.
  - Roadmap/intent: only merged work counts as "applied & validated"; tightened inputs for 003–006.
  - Spec 001: the default window now ends just before today, so weekend and holiday work is kept (spec, code and tests).
- **Next:** Review with both teammates, then start Spec 002.

## 2026-12-22 — Spec Kit workflow and roadmap status alignment
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `003-local-git-and-deterministic-signals`
- **Done:**
  - Added `/speckit-analyze` after `/speckit-tasks` in `AGENTS.md` and the project constitution, matching the roadmap workflow.
  - Updated the roadmap overview to show Spec 001 as implemented and validated and Spec 002 as implementation complete, pending review.

## 2026-12-22 — Outlook and Google Calendar as separate specs
- **Agent / Contributor:** Claude Code
- **Branch / Spec:** `docs/calendar-specs-split`
- **Done:**
  - Roadmap: Outlook 365 (011) and Google Calendar (012) are independent specs again, and both ship in v1. Proposed ADR-005 and amended the constitution to v1.1.0.
  - Outlook does not depend on Teams: 011 builds the Microsoft Graph connection that the post-v1 Teams source reuses. Documented the administrator approval both may need.
- **Next:** Test calendar consent in a real tenant, then accept ADR-005.

## 2026-12-22 — Spec 002 implementation
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `002-workspace-privacy-and-redaction` / `specs/002-workspace-privacy-and-redaction`
- **Done:**
  - Implemented workspace discovery and fail-closed allowlist/denylist filtering before transcript parsing, local config persistence, secret redaction, compaction, and the end-to-end privacy pipeline.
  - Added synthetic privacy fixtures and unit/integration coverage; full test suite passes (50 tests).
  - Updated the roadmap status; implementation is pending review and merge.
- **Next:** Review the implementation and merge through the normal PR process.

## 2026-12-22 — Spec 003 implementation
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `003-local-git-and-deterministic-signals` / `specs/003-local-git-and-deterministic-signals`
- **Done:**
  - Implemented the shared optional-source contract, immutable signal models, local-only Git inspection, deterministic classification, ticket matching, de-duplication, and the enrichment pipeline.
  - Added unit and integration coverage using synthetic events and ephemeral Git repositories; verified zero-network operation, redaction, graceful degradation, and the 10-workspace timing target.
  - Updated the Spec 003 roadmap status; all implementation tasks are complete.
- **Next:** Review the implementation and merge through the normal PR process.

## 2026-12-22 — Spec 003 convergence fixes
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `003-local-git-and-deterministic-signals` / `specs/003-local-git-and-deterministic-signals`
- **Done:**
  - Redacted Git-derived branch and path metadata and hardened API-key redaction for embedded filename tokens.
  - Prevented unrelated ticket commits from validating session edits and selected commits using author timestamps.
  - Added regression tests; all Spec 003 tasks are complete and the full test suite passes.
- **Next:** Review the implementation and merge through the normal PR process.

## 2026-12-22 — Spec 003 Phase 8 convergence fixes
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `003-local-git-and-deterministic-signals` / `specs/003-local-git-and-deterministic-signals`
- **Done:**
  - Tightened `ExternalMergeSignal` matching in `src/standup_ai/signals/classifier.py` to require branch, session-correlated commit SHA, or ticket correlation while treating `workspace_path` strictly as scope (`T021`).
  - Redacted remaining Git-derived paths (`workspace_path`, `repo_root`), commit identity fields (`author_name`, `author_email`), and Git error/warning strings in `src/standup_ai/signals/local_git.py` (`T022`).
  - Added synthetic regression tests in `tests/unit/test_classifier.py` and `tests/unit/test_local_git.py`; full test suite passing.
- **Next:** Run `/speckit-converge` or merge via PR.

## 2026-12-23 — Spec 004 (`004-llm-provider-adapters`) implemented
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `004-llm-provider-adapters` / `specs/004-llm-provider-adapters`
- **Done:**
  - Implemented pluggable `LLMProvider` and `CredentialStore` contracts, models, privacy/output guardrails (enforcing `RedactedPayload`, `****` residual secret masking, untrusted-data framing, and fail-fast JSON validation with zero retries), and `OsKeyringCredentialStore` / `InMemoryCredentialStore`.
  - Implemented all 7 provider adapters across 3 categories: `CopilotCliProvider` & `ClaudeCliProvider` (non-interactive tool-disabled flags, Windows process-tree timeout cleanup, dual-layer session self-exclusion in `scanner.py`), `DirectApiProvider` (OpenAI, Anthropic, GitHub Models, OpenAI-compatible), and strict loopback-only `OllamaProvider`.
  - Implemented `detect_local_providers`/`detect_providers` (explicit-choice rule when ≥2 authenticated CLIs are available) and `create_provider()` factory, plus `load_provider_config`/`save_provider_config` in `config.py`.
  - Added comprehensive unit and cross-provider contract conformance tests (`159 passed`, 0 regressions across Specs 001–004).
- **Next:** Run `/speckit-converge`, commit implementation on `004-llm-provider-adapters`, and open a Pull Request.

## 2026-12-24 — Spec 004 merged
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `004-llm-provider-adapters` / `specs/004-llm-provider-adapters`
- **Done:** PR #10 merged to `main` (merge commit `4e663fb`); updated roadmap statuses for Specs 002–004 to reflect their merges.
- **Next:** Await the user's decision on whether to start Spec 005.

## 2026-12-24 — Spec 005 (`005-standup-draft-and-formatting`) implemented
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `005-standup-draft-and-formatting` / `specs/005-standup-draft-and-formatting`
- **Done:**
  - Completed Spec Kit flow (`specify` → `plan` → `tasks` → `analyze` → `implement` → `converge`) for `specs/005-standup-draft-and-formatting/`.
  - Implemented `src/standup_ai/draft/` (`models.py`, `localization.py`, `prompt_builder.py`, `postprocess.py`, `formatter.py`, `generator.py`) delivering 4-block standup drafts, deterministic evidence certainty ceilings, mandatory `[inferred]` marking, ticket grouping, hard 6-line block caps, sparse-source empty-block guiding questions, cross-language output (`en`/`es`/custom), customizable templates, and instantaneous zero-LLM Slack `mrkdwn` / Microsoft Teams Markdown rendering.
  - Extended `src/standup_ai/config.py` with atomic, secret-rejecting `StandupPreferences` persistence; persisted only `last_generated_at` in `state.json` (never draft text) and never auto-posted.
  - Added 24 unit and integration tests (`187 passed` total across Specs 001–005, 0 regressions).
- **Next:** Open Pull Request to merge `005-standup-draft-and-formatting` into `main`, then proceed to Spec 006 (`local-web-ui`).

## 2026-12-24 — Spec 006 (`006-local-web-ui`) implemented
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `006-local-web-ui` / `specs/006-local-web-ui`
- **Done:**
  - Completed Spec Kit flow (`specify` → `plan` → `tasks` → `analyze` → `implement` → `converge`) for `specs/006-local-web-ui/`.
  - Implemented Windows-first CLI launcher (`src/standup_ai/cli.py`, `__main__.py`, `standup-ai` script) binding strictly to `127.0.0.1`, rotating a random per-launch token, printing the URL, and opening the browser with graceful fallback.
  - Implemented FastAPI backend (`src/standup_ai/web/{schemas,security,service,app}.py`) and `WorkingSchedule` persistence in `config.py`, enforcing `Host`, `Origin`/`Referer`, zero-CORS, and `X-Standup-Token` security checks, per-session checkbox exclusion, exact redacted payload preview, explicit-only LLM generation, zero draft persistence on disk, and zero-LLM Slack/Teams toggle.
  - Built zero-CDN static UI (`src/standup_ai/web/static/{index.html,styles.css,app.js}`) with onboarding wizard, workspace preview, payload inspector, actionable empty states, editable 4-block standup view, one-click copy, and settings modal.
  - Added automated security, API, CLI, and 30-session `<30s` performance tests (`199 passed` across Specs 001–006, 0 regressions).
- **Next:** Push branch `006-local-web-ui` and open Pull Request to merge into `main`, then proceed to Spec 007 (`demo-mode`).

## 2026-12-24 — Spec 007 (`007-demo-mode`) implemented
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `007-demo-mode` / `specs/007-demo-mode`
- **Done:**
  - Completed Spec Kit flow (`specify` → `plan` → `tasks` → `analyze` → `implement` → `converge`) for `specs/007-demo-mode/`.
  - Added bundled anonymized synthetic dataset (`src/standup_ai/demo/data/`) covering Claude Code + Copilot CLI sessions, allowlisted/denylisted/personal workspaces, synthetic secret redaction, synthetic local Git snapshots, and synthetic GitHub/Jira/Calendar context (`load_demo_dataset()` via `importlib.resources`).
  - Implemented deterministic offline `DemoOfflineProvider` (`ProviderId.DEMO_MOCK`, `ProviderCategory.DEMO`) with `en`/`es`/fallback localization, `[inferred]` prose-only marking, and full redaction guardrail + residual-secret masking conformance.
  - Wired `--demo` CLI flag, strict host-machine isolation in `StandupWebService` (in-memory settings/state/credentials, `git_snapshots_override` in `enrich_sessions`, zero disk/keyring/subprocess access), `POST /api/demo/reset`, and persistent Demo Mode UI banner with Reset Demo button.
  - Added unit and reusable offline E2E verification tests (`211 passed` across Specs 001–007, 0 regressions).
- **Next:** Commit and push `007-demo-mode` and open Pull Request to merge into `main`, then proceed to Spec 008 (`packaging-and-release`).

## 2026-12-24 — Spec 008 (`008-packaging-and-release`) implemented
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `008-packaging-and-release` / `specs/008-packaging-and-release`
- **Done:**
  - Completed Spec Kit flow (`specify` → `plan` → `tasks` → `analyze` → `implement` → `converge`) for `specs/008-packaging-and-release/`.
  - Enriched `pyproject.toml` PEP 621 metadata, added `src/standup_ai/version.py` (`get_version()`, `extract_release_notes()`), re-exported `__version__`, and added `--version` / `-V` plus `check_runtime_version()` (actionable Windows Python 3.11+ guidance) to `src/standup_ai/cli.py`.
  - Fixed a live `--demo` bug caught during screenshot capture in `src/standup_ai/web/service.py` (`_InMemoryCredentialStore` used `ref.service_name`/`ref.account_name` instead of `ref.service`/`ref.account`) and exported `STATIC_DIR` in `src/standup_ai/web/app.py`.
  - Captured 100% anonymized `--demo` UI screenshots (`docs/screenshots/demo-sessions-preview.png`, `docs/screenshots/demo-standup-draft.png`) and wrote the full newcomer-friendly `README.md` (single-command Windows install/launch/update/uninstall, `%APPDATA%\standup-from-ai-sessions` and Windows Credential Manager cleanup, Demo Mode, privacy, optional sources, troubleshooting).
  - Added `CHANGELOG.md`, Windows PR CI (`.github/workflows/ci.yml`), versioned release workflow (`.github/workflows/release.yml`), clean-Windows verification checklist (`docs/release-verification.md`), and `tests/test_packaging_and_release.py` (`225 passed`, isolated wheel install outside repo verified).
- **Next:** Commit and push `008-packaging-and-release` and open Pull Request to merge into `main`, then proceed to Spec 009 (`optional-github-integration`).

## 2026-12-28 — Fix clean-clone breakage, harden secret redaction, add CI
- **Agent / Contributor:** Claude Code (review of PRs #7–#14)
- **Branch / Spec:** `fix/clean-clone-redaction-ci` / Specs 002, 004, 006
- **Done:**
  - `.gitignore` pattern `credentials.*` silently excluded `src/standup_ai/providers/credentials.py`, so `main` failed to import on any clean clone since PR #10. Un-ignored source files named `credentials.py` and added the module (`OsKeyringCredentialStore` failing closed on fail/null backends or a locked vault, `InMemoryCredentialStore`), reconstructed from `tests/unit/test_credentials.py` and the Spec 004 contract.
  - `config.py` annotated with `WorkingSchedule` without importing it at module level: `NameError` on Python 3.11–3.13 (only 3.14's lazy annotations hid it). Moved the import to the top.
  - Demo-mode in-memory credential store used non-existent `ref.service_name`/`ref.account_name`; switched to `ref.service`/`ref.account`.
  - Redactor (Spec 002) missed `DB_PASSWORD=…`, `GITHUB_TOKEN=…`, `AZURE_OPENAI_API_KEY=…`, quoted JSON keys (`"password": "…"`) and Azure `AccountKey=…`. Broadened the key/value rule while leaving fields like `input_tokens` untouched; added regression tests.
  - Prepared `.github/workflows/tests.yml` (Windows 3.11–3.13 + Ubuntu 3.12, with an import check) on branch `ci/tests-workflow`; pushing it needs a token with `workflow` scope.
  - `220 passed` on Python 3.11 and 3.12.
- **Next:** Follow-up: Copilot CLI provider passes the prompt as an argv value, which goes through `cmd.exe` when `copilot` resolves to the npm `.cmd` shim on Windows (metacharacter injection, 8,191-char limit).

## 2026-12-28 — Spec Kit integration for Claude Code
- **Agent / Contributor:** Claude Code
- **Branch / Spec:** `chore/speckit-claude-integration` / tooling
- **Done:**
  - Installed the Spec Kit `claude` integration alongside `copilot` with Spec Kit v1.5.1 (the version the repo was initialized with), PowerShell scripts: `uvx --from git+https://github.com/github/spec-kit.git@v1.5.1 specify integration install claude --script ps --force`.
  - Added `.claude/skills/speckit-*` (same skill bodies as `.github/skills/`; only Claude-specific frontmatter differs) and `.specify/integrations/claude.manifest.json`. Shared templates, scripts and the constitution are unchanged; the default integration stays `copilot`.
  - `/speckit-*` commands now work in Claude Code as well as GitHub Copilot CLI.
- **Next:** When upgrading Spec Kit, upgrade both integrations together so the two skill sets stay in sync.

## 2027-01-01 — Sync `008-packaging-and-release` with `main` and unify Windows CI
- **Agent / Contributor:** GitHub Copilot CLI
- **Branch / Spec:** `008-packaging-and-release` / `specs/008-packaging-and-release`
- **Done:**
  - Merged `main` (PRs #15–#18) into `008-packaging-and-release` and resolved doc conflicts in `docs/logbook.md` and `docs/specs-roadmap.md`.
  - Unified `.github/workflows/tests.yml` into `.github/workflows/ci.yml` (Windows Python 3.11–3.13, `permissions: contents: read`, pip cache, clean-clone import check, `pytest`, and isolated wheel-install asset smoke test) and removed the duplicate `tests.yml`.
- **Next:** Push `008-packaging-and-release` and open Pull Request into `main`.
