# Quickstart Validation Guide: Local Web UI & CLI Launch (Spec 006)

**Feature**: `006-local-web-ui`  
**Date**: 2026-12-24

## Prerequisites

- Python 3.11+ on Windows (or macOS/Linux)
- Editable install with dev dependencies:
  ```powershell
  pip install -e ".[dev]"
  ```

## 1. Run Automated Test Suite

Run all Spec 006 tests (security, CLI, API, end-to-end preview/generate/format/empty-states):

```powershell
pytest tests/test_web_security.py tests/test_web_api.py tests/test_cli.py
```

Run the full repository regression suite:

```powershell
pytest
```

## 2. Manual Local Smoke Test (Windows)

1. Launch the local CLI with an isolated temporary config directory (so your real settings are untouched):
   ```powershell
   standup-ai --config-dir "$env:TEMP\standup-smoke"
   ```
2. Verify terminal output prints `http://127.0.0.1:<port>/?token=...` and opens your default browser.
3. Verify the browser address bar strips `?token=...` after loading.
4. Complete the first-run onboarding wizard:
   - Select one or more discovered workspace roots (or add a path) and optional denylist exclusions.
   - Confirm working days, timezone, and holidays.
   - Select an LLM provider.
5. In the main preview screen:
   - Confirm matched sessions appear with checkboxes and optional source statuses (e.g., Local Git) are visible.
   - Uncheck one session and open the expandable **Exact Payload Inspector**; confirm the unchecked session is absent and secrets are redacted.
   - Switch time window (e.g., `24h` → `72h`) and confirm preview refreshes without creating/updating `last_generated_at` in `state.json`.
6. Click **Generate Standup**:
   - Confirm the 4-block editable standup appears.
   - Edit a line, toggle **Slack ↔ Teams**, and verify instant re-rendering with zero additional LLM calls.
   - Click **Copy** and paste into a scratchpad to verify formatted output.
   - Check `$env:TEMP\standup-smoke\state.json`: confirm only `last_generated_at` is stored and no draft text is written anywhere on disk.
7. Press `Ctrl+C` in the terminal and confirm the server exits cleanly.
