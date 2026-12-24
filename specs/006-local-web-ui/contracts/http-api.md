# HTTP API & CLI Contracts: Local Web UI (Spec 006)

**Feature**: `006-local-web-ui`  
**Date**: 2026-12-24

## 1. CLI Contract (`standup-ai`)

Entry point: `standup-ai` (and `python -m standup_ai`).

```text
standup-ai [--port PORT] [--no-browser] [--config-dir PATH] [--claude-dir PATH] [--copilot-home PATH]
```

- Always binds exclusively to `127.0.0.1`.
- Prints the local launch URL (`http://127.0.0.1:<port>/?token=<token>`) to stdout.
- Unless `--no-browser` is passed, opens the launch URL in the default browser.
- Handles `SIGINT` / `Ctrl+C` for graceful shutdown.

## 2. Security Contract (All Endpoints)

1. **Host Check (all routes)**: `Host` header MUST be `127.0.0.1:<port>` or `localhost:<port>` matching the bound port. Mismatch → `403 Forbidden`.
2. **Origin / Referer Check (all routes)**:
   - If `Origin` header is present, it MUST equal `http://127.0.0.1:<port>` or `http://localhost:<port>`. Mismatch → `403 Forbidden`.
   - On `POST`/`PUT`/`PATCH`/`DELETE` when `Origin` is absent, if `Referer` is present it MUST start with `http://127.0.0.1:<port>/` or `http://localhost:<port>/`. Mismatch → `403 Forbidden`.
3. **No Permissive CORS**: Never return `Access-Control-Allow-Origin` on any response. Foreign `OPTIONS` preflight → `403 Forbidden`.
4. **Per-Launch Token (all `/api/*` routes)**: Require `X-Standup-Token: <token>` header matching the current process's random launch token using constant-time comparison. Missing/invalid → `401 Unauthorized`.

## 3. HTTP Endpoints

### Static UI
- `GET /` — Serves `index.html` (no user data embedded).
- `GET /static/{path}` — Serves `styles.css` and `app.js`.

### Health & Bootstrap
- `GET /api/bootstrap`
  - Returns `{ onboarding_required, settings, discovered_workspaces, providers, last_generated_at, searched_paths }`.
  - Never returns secret values (only boolean `has_credential` indicators for API-key providers).

### Workspace Discovery & Settings
- `GET /api/workspaces/discover`
  - Runs `discover_workspaces(...)` and returns `{ searched_paths, workspaces, missing_workspace_sessions }`.
- `GET /api/settings`
  - Returns `{ privacy, schedule, provider, preferences, onboarding_required }`.
- `PUT /api/settings`
  - Persists updated `privacy`, `schedule`, `provider`, and/or `preferences` atomically (rejecting secrets in config fields with `400 Bad Request`).
  - Optional `api_key` field (when configuring an API-key provider) is stored ONLY in `OsKeyringCredentialStore` (never written to JSON config) and cleared from response payloads.
  - Returns updated non-secret settings + `onboarding_required`.
- `GET /api/providers`
  - Runs `detect_providers(...)` and returns provider availability & recommendation.

### Pre-Generation Preview (No LLM Call, No `last_generated_at` Update)
- `POST /api/preview`
  - Body: `PreviewRequest` (`window_mode`, optional `custom_start`/`custom_end`, optional `selected_session_ids`, `enable_local_git`).
  - Returns `StandupPreview` including `sessions`, `sources`, `warnings`, `redaction_summary`, exact `payload`, and `empty_state` (if applicable).

### Draft Generation (Explicit User Action Only)
- `POST /api/generate`
  - Body: `GenerateRequest` (`window_mode`, optional `custom_start`/`custom_end`, `selected_session_ids`, `language`, `output_format`, `enable_local_git`).
  - Rejects empty `selected_session_ids` with `400 Bad Request`.
  - Invokes the configured `LLMProvider` with the exact redacted payload for `selected_session_ids`, updates `last_generated_at` in `state.json`, never persists draft text, and returns `StandupDraftDTO`.
  - On `ProviderError`, returns structured `502 Bad Gateway` / `400 Bad Request` JSON with `{ code, message, remediation }` without leaking secrets.

### Deterministic Re-Formatting (Zero LLM Calls)
- `POST /api/format`
  - Body: `FormatRequest` (`blocks`, `output_format`, `language`).
  - Deterministically renders `blocks` into Slack `mrkdwn` or Teams Markdown and returns `{ output_format, formatted_text }`.
