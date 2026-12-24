---
description: "Task list for Spec 006: Local Web UI & CLI Launch"
---

# Tasks: Local Web UI & CLI Launch (`006-local-web-ui`)

**Input**: Design documents from `specs/006-local-web-ui/`
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/http-api.md`

## Phase 1: Setup (Dependencies & Packaging)

- [x] T001 Update `pyproject.toml` to add `fastapi>=0.115` and `uvicorn>=0.30` runtime dependencies, `httpx>=0.27` dev dependency, `[project.scripts]` entry point `standup-ai = "standup_ai.cli:main"`, and package data for `standup_ai.web.static` (`*.html`, `*.css`, `*.js`)
- [x] T002 Install updated editable package dependencies (`pip install -e ".[dev]"`) and verify `fastapi`, `uvicorn`, `httpx`, and `pytest` import cleanly

## Phase 2: Foundational (Config Persistence, Security Middleware & Schemas)

- [x] T003 Extend `src/standup_ai/config.py` with atomic, secret-rejecting `load_working_schedule` and `save_working_schedule` (`schedule.json`) for `WorkingSchedule` (`working_days`, `timezone`, `holidays`)
- [x] T004 [P] Create `src/standup_ai/web/__init__.py` and `src/standup_ai/web/schemas.py` defining Pydantic v2 request/response DTOs matching `data-model.md` and `contracts/http-api.md`
- [x] T005 [P] Implement `src/standup_ai/web/security.py` with `generate_launch_token()` and `LocalSecurityMiddleware` enforcing:
  - strict `Host` header validation (`127.0.0.1:<port>` or `localhost:<port>`)
  - strict `Origin` header validation (and `Referer` check on mutating requests when `Origin` is absent)
  - zero permissive CORS headers (and `403` on foreign `OPTIONS` preflight)
  - mandatory `X-Standup-Token` constant-time validation on all `/api/*` routes (`401` on missing/invalid)

## Phase 3: User Story 4 — Local Server Security Tests (Priority: P1)

- [x] T006 [US4] Write `tests/test_web_security.py` covering missing/invalid `X-Standup-Token` (`401`), rotated token after relaunch, DNS-rebinding forged `Host` header (`403`), foreign `Origin` header (`403`), foreign `Referer` on POST (`403`), foreign `OPTIONS` preflight (`403`), and asserting no `Access-Control-Allow-Origin` header on any response

## Phase 4: User Stories 1, 2, 3 & 5 — Backend Orchestration Service & FastAPI App (Priority: P1/P2)

- [x] T007 [US1] [US2] [US3] [US5] Implement `src/standup_ai/web/service.py` (`StandupWebService`) orchestrating Specs 001–005:
  - `get_bootstrap()` (onboarding flag, settings, discovered workspaces, provider detection, `last_generated_at`, searched paths)
  - `discover_workspaces()` and `update_settings()` (atomic save of `PrivacySettings`, `WorkingSchedule`, `ProviderConfig`, `StandupPreferences`, plus OS keyring storage for API keys with zero plain-text secret persistence)
  - `build_preview(request)` (time window resolution including `custom`, `run_privacy_pipeline`, per-session selection filtering, `enrich_sessions`, optional source status list, exact `RedactedPayload` construction, and structured `EmptyStateDiagnostic` without calling LLM or updating `last_generated_at`)
  - `generate_draft(request)` (rejects empty `selected_session_ids`, builds exact `RedactedPayload` for selected sessions, invokes `create_provider` + `generate_standup_draft` updating `last_generated_at` only on generation, never persists draft text, returns 4-block editable draft + Slack & Teams renderings)
  - `format_draft(request)` (deterministic zero-LLM re-rendering of user-edited blocks into Slack `mrkdwn` or Teams Markdown)
- [x] T008 [US1] [US2] [US3] [US4] [US5] Implement `src/standup_ai/web/app.py` (`create_app`) wiring `LocalSecurityMiddleware`, all `/api/*` routes (`GET /api/bootstrap`, `GET /api/workspaces/discover`, `GET/PUT /api/settings`, `GET /api/providers`, `POST /api/preview`, `POST /api/generate`, `POST /api/format`), and static file serving (`GET /`, `GET /static/*`)

## Phase 5: User Story 1 — Local CLI Entry Point & Loopback Launcher (Priority: P1)

- [x] T009 [US1] Implement `src/standup_ai/cli.py` and `src/standup_ai/__main__.py` supporting `standup-ai [--port PORT] [--no-browser] [--config-dir PATH] [--claude-dir PATH] [--copilot-home PATH]`, strictly binding `127.0.0.1`, generating a fresh random token per launch, printing the launch URL, opening the default browser with graceful fallback, and handling `Ctrl+C` cleanly

## Phase 6: User Stories 1, 2, 3 & 5 — Lightweight Static Web UI (HTML/CSS/Vanilla JS)

- [x] T010 [P] [US1] [US2] [US3] [US5] Create `src/standup_ai/web/static/index.html` with semantic views for:
  - First-run Onboarding Wizard (discovered workspaces allowlist + manual add + denylist, working schedule/timezone/holidays, LLM provider selector)
  - Main Workspace Preview (time window selector + custom range, optional sources status bar, matched sessions list with per-session checkboxes, expandable exact compacted & redacted payload inspector with redaction counts)
  - Actionable Empty State panel (searched paths, active window, active allowlist, in-place window widen & allowlist/settings fix buttons)
  - Editable 4-Block Standup Draft view (editable blocks + raw editable text, Slack/Teams format toggle, language selector, Regenerate, one-click Copy with confirmation & fallback)
  - Settings modal/drawer accessible at any time
- [x] T011 [P] [US1] [US2] [US3] [US5] Create `src/standup_ai/web/static/styles.css` with clean, accessible, high-contrast styling (no external CDN fonts/scripts so zero third-party network calls occur)
- [x] T012 [US1] [US2] [US3] [US5] Create `src/standup_ai/web/static/app.js` implementing:
  - Per-launch token extraction from `?token=...`, storage in memory/`sessionStorage`, immediate `history.replaceState` URL stripping, and `X-Standup-Token` header injection on every `/api/*` call
  - Onboarding wizard & Settings save flow
  - Dynamic preview refresh on window change or session checkbox toggle (updating the exact payload inspector live)
  - Actionable empty states & inline provider error handling
  - Explicit Generate/Regenerate flow, editable 4-block draft, instantaneous zero-LLM Slack/Teams toggle, and one-click Copy to clipboard with fallback

## Phase 7: Automated Tests, Analysis & Convergence Verification

- [x] T013 [P] [US1] [US2] [US3] [US5] Write `tests/test_web_api.py` covering:
  - Onboarding required on fresh config, workspace discovery, settings persistence (including `WorkingSchedule`, secret rejection, and OS keyring credential storage)
  - Preview with synthetic sessions & synthetic secrets, per-session checkbox exclusion verified in both payload inspector and LLM input, optional source statuses (active/skipped/warning), and verifying preview does NOT update `last_generated_at`
  - Explicit Generate updates `last_generated_at`, never writes draft text to disk, rejects empty selection, handles `ProviderError` cleanly
  - Slack ↔ Teams format toggle re-renders edited blocks with 0 LLM calls in <100ms
  - Empty states (empty allowlist, no sessions in window, all sessions unchecked) return searched paths, window, allowlist, and in-place recovery actions
  - Performance benchmark: realistic synthetic set of 30 sessions across workspaces loads, compacts, redacts, enriches, and generates a draft well under 30s
- [x] T014 [P] [US1] Write `tests/test_cli.py` covering CLI argument parsing, `127.0.0.1` loopback binding, ephemeral free port selection, `--port` override, `--no-browser` flag, browser open failure fallback, and token uniqueness across launches
- [x] T015 Run full test suite (`pytest`) and verify 0 regressions across Specs 001–006
- [x] T016 Run `/speckit-converge` check against `spec.md`, `plan.md`, and `tasks.md`; update `docs/specs-roadmap.md` and `docs/logbook.md`
