# Contracts: Demo Mode API & CLI (`007-demo-mode`)

## CLI Contract (`standup-ai`)
- New flag: `--demo` (boolean flag, default `False`).
- Behavior when `--demo` is passed:
  - Binds strictly to `127.0.0.1` with a random per-launch token (same security model as Spec 006).
  - Prints a clear notice indicating Demo Mode is active with bundled synthetic data and zero real file access.
  - Ignores `--config-dir`, `--claude-dir`, `--copilot-home`, and environment variables pointing to real user session paths.
  - Instantiates `StandupWebService(demo_mode=True)`.

## Local HTTP API Contract (`127.0.0.1`)
All existing security middleware (`Host`, `Origin`/`Referer`, `X-Standup-Token`, zero CORS) applies identically in demo mode.

### `GET /api/bootstrap`
- Adds `"demo_mode": true | false` to `BootstrapResponseDTO`.
- In demo mode:
  - `onboarding_required` is `false` on launch (default synthetic allowlist is pre-populated).
  - `settings.provider.provider_id` defaults to `"demo_mock"`.
  - `providers.providers` includes `"demo_mock"` first with `state: "available"`, followed by detected live providers (so users can optionally switch to a live provider).
  - `providers.recommended_provider` is `"demo_mock"`.

### `POST /api/preview`
- Adds `"demo_mode": true | false` to `StandupPreviewDTO`.
- In demo mode:
  - `sources` includes `local_git`, `github`, `jira`, and `calendar` with `status: "ok"` and descriptive details (or `local_git` `skipped` if `enable_local_git=false`).
  - `redactions.total_redactions >= 1` when the synthetic session containing the synthetic secret is checked.
  - `payload_json` contains the exact compacted, redacted payload (including synthetic Git, GitHub, Jira, and calendar signals for selected workspaces).

### `POST /api/generate`
- In demo mode:
  - Defaults to `DemoOfflineProvider` (`demo_mock`) when `provider_id == "demo_mock"`.
  - If the user switched `provider_id` to a live provider in settings, invokes that provider with the exact compacted, redacted synthetic payload.
  - Never writes `state.json` or any draft file to disk; updates in-memory `_demo_last_generated_at` only.

### `PUT /api/settings`
- In demo mode:
  - Updates only the in-memory demo state (`_demo_privacy`, `_demo_schedule`, `_demo_provider_cfg`, `_demo_preferences`).
  - Never writes to `config_dir` on disk.

### `POST /api/demo/reset`
- Available when `demo_mode=True` (returns HTTP `400` in non-demo mode).
- Resets all in-memory demo settings (allowlist, denylist, schedule, provider, preferences, last_generated_at) back to the bundled `DemoDataset` defaults and returns `BootstrapResponseDTO`.
