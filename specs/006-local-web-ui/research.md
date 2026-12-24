# Research: Local Web UI & CLI Launch (Spec 006)

**Feature**: `006-local-web-ui`  
**Date**: 2026-12-24

## R1: Web Server & Frontend Architecture (ADR-001 Alignment)

- **Decision**: Use **FastAPI + Uvicorn** bound strictly to `127.0.0.1` serving a lightweight static single-page UI built with **HTML5 + CSS + Vanilla JS** packaged inside `src/standup_ai/web/static/`.
- **Rationale**:
  - Directly mandated by accepted `docs/adr/001-windows-packaging-and-ui.md`.
  - Requires zero Node.js runtime, zero frontend build step, and zero native C++ compilation on Windows.
  - `starlette`, `uvicorn`, and `pydantic` are already present in the Python environment; adding `fastapi` (and `httpx` for dev tests) keeps the dependency tree minimal and Windows-first.
  - Static files are resolved via `importlib.resources` / `Path(__file__).parent / "static"` so editable installs and wheel installs both serve assets cleanly on Windows.
- **Alternatives considered**:
  - *Pure `http.server` stdlib*: Too low-level for clean routing, validation, middleware, and OpenAPI/contract clarity; contradicts ADR-001.
  - *React/Vite SPA*: Adds Node.js build pipeline and slower Windows contributor onboarding; contradicts ADR-001.

## R2: Local Server Security (Token, Host, Origin, No Permissive CORS)

- **Decision**: Implement a dedicated ASGI/HTTP security middleware (`LocalSecurityMiddleware`) plus per-launch token generator (`secrets.token_urlsafe(32)`):
  1. **Strict loopback bind**: Uvicorn always binds to `127.0.0.1` (never `0.0.0.0` or `::`). Port defaults to an available ephemeral port (`socket` bind on `127.0.0.1:0` or configurable `--port <N>`).
  2. **`Host` header validation** (every request, including static assets and `/`): Only allow exact `127.0.0.1:<port>` or `localhost:<port>` matching the bound port; reject all others with `403 Forbidden` (defends against DNS rebinding).
  3. **`Origin` & `Referer` validation**:
     - If `Origin` header is present on any request, it MUST exactly equal `http://127.0.0.1:<port>` or `http://localhost:<port>`. Otherwise reject with `403 Forbidden`.
     - For state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) where `Origin` is absent, if `Referer` is present it MUST start with `http://127.0.0.1:<port>/` or `http://localhost:<port>/`.
     - Never add `CORSMiddleware` and never emit `Access-Control-Allow-Origin` headers. Explicit `OPTIONS` preflight requests from foreign origins are rejected with `403 Forbidden`.
  4. **Per-launch random token**:
     - Generated once per server start via `secrets.token_urlsafe(32)`.
     - Browser is opened to `http://127.0.0.1:<port>/?token=<token>`.
     - On initial page load, Vanilla JS extracts `token` from `window.location.search`, stores it in JS memory (and `sessionStorage` for same-tab reload), immediately strips it from the address bar via `window.history.replaceState({}, "", "/")`, and sends it on every `/api/*` request in the `X-Standup-Token` header.
     - All `/api/*` endpoints require `X-Standup-Token` matching the current launch token via `hmac.compare_digest`; missing or mismatched tokens return `401 Unauthorized`.
     - Static UI assets (`/`, `/static/*`) do not expose any user data or config and still enforce `Host` + `Origin` checks.
- **Rationale**: Protects against cross-site request forgery, DNS rebinding, and cross-origin data exfiltration from other tabs in the same browser without requiring cookies or complex user accounts.
- **Alternatives considered**:
  - *HttpOnly cookie set on `/?token=...`*: Cookies are sent automatically by browsers on cross-site requests and require additional CSRF token plumbing; an explicit `X-Standup-Token` custom header cannot be forged cross-origin without CORS preflight (which we reject).

## R3: CLI Entry Point & Windows Browser Launch

- **Decision**: Expose `standup-ai` console script in `pyproject.toml` (`[project.scripts]`) backed by `src/standup_ai/cli.py` using `argparse` (stdlib) with flags:
  - `--port <int>` (optional; default `0` → auto-select free port on `127.0.0.1`)
  - `--no-browser` (optional; suppresses automatic `webbrowser.open`)
  - `--config-dir <path>` (optional; overrides default config dir for testing/isolation)
  - `--claude-dir <path>` / `--copilot-home <path>` (optional overrides for testing/custom paths)
- **Rationale**:
  - Zero extra CLI dependency needed; works identically via `standup-ai` or `python -m standup_ai`.
  - Pre-binding a socket on `127.0.0.1` when `--port 0` lets us know the exact chosen port before launching the browser thread and starting Uvicorn, avoiding race conditions.
  - Browser launch uses `webbrowser.open(url)` in a short background timer/startup hook after the server socket is listening; if `webbrowser.open` raises or returns False, the server stays running and the printed terminal URL lets the user open it manually.

## R4: Working Schedule Persistence & Bridging Signals → RedactedPayload

- **Decision**:
  - Add `load_working_schedule` / `save_working_schedule` to `src/standup_ai/config.py` (stored as `schedule.json` in `config_dir` using the same atomic write + secret rejection rules as `privacy.json`, `provider.json`, and `standup_preferences.json`).
  - Add a pure helper module `src/standup_ai/web/service.py` that orchestrates Specs 001–005:
    1. **Discovery**: Calls `discover_workspaces(paths, privacy_settings)` for onboarding and Settings.
    2. **Preview**: Computes `TimeWindow` (supporting `previous_working_day`, `last_24h`, `last_48h`, `last_72h`, `since_last_generated`, and `custom` start/end), runs `run_privacy_pipeline(...)`, filters `compacted_sessions` by `selected_session_ids` (defaulting to all matched sessions), runs `enrich_sessions(...)` on the selected subset, and deterministically builds the exact `RedactedPayload` + serialized JSON preview.
    3. **Generate**: Re-uses the exact `RedactedPayload` for the user's `selected_session_ids` and time window, calls `create_provider(provider_config, credential_store)` + `generate_standup_draft(payload, provider, options, state_path=...)` (which updates `last_generated_at` ONLY on generation and never writes draft text to disk).
    4. **Format**: Instant client-side + server-side (`POST /api/format`) deterministic re-rendering between Slack `mrkdwn` and Teams Markdown with zero LLM calls, preserving inline user edits.
- **Rationale**: Keeps all privacy filtering, redaction, enrichment, and draft generation grounded in existing tested Specs 001–005 modules without duplicating business logic in the web layer.
- **Alternatives considered**:
  - *Client-side payload assembly*: Rejected because compaction, redaction, and Git enrichment must run in the local Python backend with verified rules from Specs 002–003.

## R5: Performance Budget (<30s End-to-End, <100ms Format Toggle)

- **Decision**:
  - Keep session scanning, compaction, redaction, and Local Git enrichment fast (existing Specs 001–003 already run in <1s for 50 synthetic sessions; Local Git has a 2.0s per-command timeout).
  - Cache nothing sensitive on disk; allow toggling checkboxes to rebuild the `RedactedPayload` quickly from the already-loaded preview or fresh fast pipeline run.
  - Perform Slack/Teams formatting toggle either via immediate local rendering in JS for edited text or via a fast local `/api/format` endpoint (<10ms) with zero LLM calls.
- **Rationale**: Guarantees <3s local preview and <100ms format toggle, leaving ample headroom within the 30s end-to-end budget for the user's chosen LLM provider.
