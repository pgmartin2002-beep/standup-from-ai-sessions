# Contract: Packaging, CLI Distribution, and Release Workflows

**Feature**: `008-packaging-and-release`  
**Date**: 2026-12-24

## 1. CLI Contract (`standup-ai` / `python -m standup_ai`)

### Supported Flags (Additions in Spec 008)
- `standup-ai --version` / `standup-ai -V`
  - **Stdout**: `standup-ai <MAJOR.MINOR.PATCH>` (e.g., `standup-ai 0.1.0`)
  - **Exit code**: `0`
- `python -m standup_ai [args...]`
  - Delegates directly to `standup_ai.cli:main` so Windows users whose `Scripts` directory is not yet on `PATH` have an immediate fallback.

### Runtime Prerequisite Guard
- `check_runtime_version(version_info=None) -> tuple[bool, str | None]`
  - Returns `(True, None)` when `version_info >= (3, 11)`.
  - Returns `(False, message)` when `< (3, 11)`, where `message` states the detected version, required version (`Python 3.11+`), and Windows install guidance (`winget install Python.Python.3.12` and `https://www.python.org/downloads/windows/`).
  - When `main()` detects an unsupported runtime, it writes the message to `stderr` and returns exit code `2`.

## 2. Packaged Assets Contract

A built wheel/sdist of `standup-from-ai-sessions` MUST contain:
- `standup_ai/web/static/index.html`
- `standup_ai/web/static/styles.css`
- `standup_ai/web/static/app.js`
- `standup_ai/demo/data/manifest.json`
- `standup_ai/demo/data/git_snapshots.json`
- `standup_ai/demo/data/external_context.json`
- All bundled synthetic Claude Code (`.jsonl`) and Copilot CLI (`session-state/*/*`) files under `standup_ai/demo/data/`

All bundled assets MUST be loadable from any working directory outside the repository root.

## 3. README Documentation Contract (`README.md`)

`README.md` MUST contain these clearly structured sections:
1. Project overview: what it does and what manual standup prep it replaces
2. Screenshots (relative links under `docs/screenshots/`, captured from anonymized `--demo` mode)
3. Quick Install & Launch on Windows (single install command, single launch command, missing-runtime guidance, `< 5 min` path)
4. Try Demo Mode Without Any Sessions (`standup-ai --demo`)
5. How Privacy Works (workspace allowlist/denylist, local secret redaction, payload preview, `127.0.0.1`-only binding, OS credential store, zero telemetry)
6. Optional Sources (local Git active today; GitHub, Jira, Outlook 365 Calendar, Google Calendar documented clearly as planned v1 integrations with graceful degradation)
7. Update & Uninstall (single update command, uninstall command, exact steps to delete `%APPDATA%\standup-from-ai-sessions` and remove `standup-from-ai-sessions` entries from Windows Credential Manager)
8. Windows Troubleshooting (missing/old Python, `standup-ai` not recognized on `PATH`, browser not auto-opening, no sessions detected, port already in use)

## 4. CI & Release Workflow Contract

### `.github/workflows/ci.yml`
- **Triggers**: `pull_request` (targeting `main`), `push` (to `main`), `workflow_dispatch`
- **Runner**: `windows-latest`
- **Steps**:
  1. Checkout repository
  2. Set up Python (`3.11`, `3.12`)
  3. Install package with `[dev]` extras
  4. Run full `pytest` suite
  5. Build wheel into a temporary directory, install wheel into a fresh isolated venv outside the repo directory, and verify `standup-ai --version` and bundled asset loading

### `.github/workflows/release.yml`
- **Triggers**: `push` tags matching `v*.*.*`, `workflow_dispatch`
- **Runner**: `windows-latest`
- **Steps**:
  1. Checkout repository
  2. Verify tag version (`vX.Y.Z` -> `X.Y.Z`) matches `pyproject.toml` version and has a `## [X.Y.Z]` section in `CHANGELOG.md`
  3. Run full `pytest` suite
  4. Build wheel and sdist (`python -m build`)
  5. Smoke-test installed wheel (`standup-ai --version` + demo asset loading)
  6. Extract release notes for `X.Y.Z` from `CHANGELOG.md` and publish a GitHub Release with wheel/sdist attached
