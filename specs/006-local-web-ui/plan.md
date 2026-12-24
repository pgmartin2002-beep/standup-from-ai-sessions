# Implementation Plan: Local Web UI & CLI Launch

**Branch**: `006-local-web-ui` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

Deliver the Windows-first local CLI (`standup-ai` / `python -m standup_ai`) and `127.0.0.1` web UI built with **FastAPI + Uvicorn** and lightweight static **HTML5/CSS/Vanilla JS** (per ADR-001). The server orchestrates Specs 001–005 end-to-end: first-run onboarding (discovered workspace allowlist, denylist, working schedule, LLM provider), pre-generation preview with per-session checkboxes, optional source statuses, expandable exact compacted & redacted payload inspector, explicit 4-block standup generation with inline editing, instantaneous zero-LLM Slack/Teams formatting toggle, language selection, one-click clipboard copy, actionable empty states with in-place fixes, `last_generated_at`-only timestamp persistence, and strict same-browser security (random per-launch token, `Host` and `Origin`/`Referer` validation, and zero permissive CORS headers).

## Technical Context

**Language/Version**: Python 3.11+ (tested on Windows Python 3.11–3.15)

**Primary Dependencies**: FastAPI, Uvicorn, Pydantic v2, keyring, PyYAML, tzdata, tzlocal (frontend: zero-build static HTML5/CSS/Vanilla JS served directly by FastAPI)

**Storage**: Local non-secret JSON config files in `%APPDATA%\standup-from-ai-sessions` (or `--config-dir`): `privacy.json`, `schedule.json`, `provider.json`, `standup_preferences.json`, and `state.json` (`last_generated_at` only). Secrets stored exclusively via `keyring` (Windows Credential Manager / OS keyring). Draft text is never persisted to disk.

**Testing**: `pytest` + FastAPI/Starlette `TestClient` (`httpx`) with synthetic fixtures only (zero real session logs or credentials).

**Target Platform**: Windows-first desktop (cross-platform macOS/Linux compatible) with any modern local web browser.

**Project Type**: Local Python CLI + `127.0.0.1` single-user local web application.

**Performance Goals**: Local preview (scan, compact, redact, enrich 20–50 realistic sessions) < 3s; full run to draft < 30s; Slack ↔ Teams format toggle < 100ms with 0 LLM calls.

**Constraints**: Loopback-only (`127.0.0.1`), random per-launch token, `Host` & `Origin`/`Referer` validation, no permissive CORS headers, no telemetry, no auto-posting, no plain-text secrets, no persisted draft text.

**Scale/Scope**: Single developer workstation, ~1–50 local sessions per standup window, 1 local web UI SPA with Onboarding, Preview, Draft Editor, Settings, and Empty States.

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-checked after Phase 1 design.*

- **I. Private by Default**: PASS — Workspace allowlist enforced before opening transcripts; onboarding discovers roots via `discover_workspaces`; expandable payload inspector shows exact compacted & redacted `RedactedPayload`; per-session checkboxes exclude unchecked sessions; secrets rejected from JSON config and stored only via `OsKeyringCredentialStore`; no telemetry.
- **II. Human in the Loop**: PASS — Editable 4-block draft with one-click Copy only; zero auto-posting to Slack/Teams; LLM never invoked automatically on page load.
- **III. Honest, Evidence-Backed Output**: PASS — Uses Spec 003 deterministic signals (`enrich_sessions`) and Spec 005 post-processing/formatting (`generate_standup_draft`, `render_standup`), preserving `[inferred]` tags and 4-block 6-line caps.
- **IV. Local AI Sessions as Core, Everything Else Optional**: PASS — Claude Code and Copilot CLI sessions are core; Local Git is optional and its active/skipped/warning status is shown explicitly in the UI; parser warnings never crash preview.
- **V. Windows-First, Install in Under 5 Minutes**: PASS — Pure Python + FastAPI + static HTML/JS (ADR-001), no Node.js or native C++ build; handles `%USERPROFILE%`, `%APPDATA%`, `COPILOT_HOME`, backslashes; actionable empty states with in-place fixes; `--no-browser` and `--port` flags.
- **VI. Spec-First, AI-Generated Code**: PASS — Follows `specify` → `plan` → `tasks` → `analyze` → `implement` → `converge` on dedicated branch `006-local-web-ui` for PR merge; aligns with ADR-001..004.
- **VII. Tested with Synthetic Data Only**: PASS — Automated tests in `tests/` cover security, CLI, API, preview/checkbox exclusion, draft generation, formatting, empty states, and performance using synthetic fixtures only.

## Project Structure

### Documentation (this feature)

```text
specs/006-local-web-ui/
├── plan.md              # This file
├── research.md          # Phase 0 research decisions
├── data-model.md        # Entities, DTOs, and state transitions
├── quickstart.md        # Validation and smoke-test guide
├── contracts/
│   └── http-api.md      # CLI & HTTP API + security contracts
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 task breakdown (/speckit-tasks)
```

### Source Code (repository root)

```text
pyproject.toml                           # Add fastapi, uvicorn, [project.scripts] standup-ai, dev httpx
src/standup_ai/
├── __main__.py                          # Enables `python -m standup_ai`
├── cli.py                               # CLI argument parser, port binding, token creation, browser launch, uvicorn runner
├── config.py                            # Extend with atomic secret-rejecting WorkingSchedule persistence (schedule.json)
└── web/
    ├── __init__.py                      # Public factory exports
    ├── security.py                      # LocalSecurityMiddleware (Host, Origin/Referer, no CORS, X-Standup-Token)
    ├── schemas.py                       # Pydantic request/response DTOs
    ├── service.py                       # StandupWebService orchestrating Specs 001–005 (bootstrap, settings, preview, generate, format)
    ├── app.py                           # FastAPI app factory, routes (/api/*, /, /static/*)
    └── static/
        ├── index.html                   # Single-page local UI shell (Onboarding, Preview, Inspector, Draft Editor, Settings, Empty State)
        ├── styles.css                   # Clean, responsive, high-contrast local UI styles
        └── app.js                       # Vanilla JS client (token capture + URL strip, onboarding, checkboxes, inspector, editor, format toggle, copy)

tests/
├── test_web_security.py                 # Token auth, Host DNS-rebinding, Origin/Referer, CORS rejection, token rotation
├── test_web_api.py                      # Bootstrap, onboarding/settings persistence, preview & checkbox exclusion, payload fidelity, generate, format toggle, empty states, <30s performance
└── test_cli.py                          # CLI args, 127.0.0.1 bind, random port, --no-browser, browser launch fallback, graceful shutdown
```

**Structure Decision**: Single Python package layout (`src/standup_ai/`) extended with `cli.py`, `__main__.py`, and `web/` subpackage (including packaged static assets under `src/standup_ai/web/static/`), matching existing Specs 001–005 modules and ADR-001.

## Complexity Tracking

No Constitution Check violations. All design choices directly implement ADR-001 through ADR-004 with minimal dependencies.
