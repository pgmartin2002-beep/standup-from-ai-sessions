# Phase 0 Research: Packaging, Community README, and Release

**Feature**: `008-packaging-and-release`  
**Date**: 2026-12-24

## 1. Windows Single-Command Install & Launch Strategy

- **Decision**: Document `python -m pip install --user --upgrade https://github.com/pgmartin2002-beep/standup-from-ai-sessions/archive/refs/heads/main.zip` as the primary single install/update command (and pinned release wheel URLs from GitHub Releases for versioned installs), with `uv tool install` and `pipx install` listed as concise alternatives. Provide `standup-ai` as the single launch command (`standup-ai --demo` for Demo Mode) plus `python -m standup_ai` via `src/standup_ai/__main__.py` as a guaranteed fallback if the user's `Scripts` folder is not yet on `PATH`.
- **Rationale**:
  - Per ADR-001, Python 3.11+ is the single required runtime with zero C++ compilation on Windows (`sqlite3` stdlib, `keyring`, FastAPI, uvicorn, PyYAML, tzdata, tzlocal all ship pure-Python or prebuilt Windows wheels).
  - Using GitHub's `.zip` archive or GitHub Release `.whl` URL means a clean Windows machine does **not** even need `git` installed to install the app.
  - Using `python -m pip install --user --upgrade ...` avoids `pip`-not-on-PATH issues and lets the same command handle both install and update cleanly.
  - Adding `src/standup_ai/__main__.py` ensures `python -m standup_ai` and `python -m standup_ai --demo` always work immediately even before a terminal restart updates `PATH`.
- **Alternatives considered**:
  - Requiring `uv` or `pipx` as the only path: adds an extra prerequisite tool on a clean Windows machine.
  - PyInstaller / Electron / Tauri `.exe` installer: explicitly rejected in ADR-001 for v1 due to Windows SmartScreen signing friction and heavy build pipelines.
  - `git+https://...` as primary command: fails on clean Windows machines without `git` installed.

## 2. Runtime Version Check & CLI Version Inspection

- **Decision**:
  - Add `src/standup_ai/version.py` exposing `get_version()` (resolving via `importlib.metadata.version("standup-from-ai-sessions")` with fallback to the source constant synced with `pyproject.toml`), re-export `__version__` from `standup_ai`, and wire `--version` / `-V` in `standup_ai.cli.build_parser()`.
  - Add `check_runtime_version(version_info=None)` in `standup_ai.cli` that validates Python `>= 3.11` and emits a clear, Windows-friendly message (`winget install Python.Python.3.12` and `https://www.python.org/downloads/windows/`) if violated.
- **Rationale**: Gives users and clean-machine release verifiers an unambiguous way to verify installed versions and ensures runtime-requirement errors are actionable rather than cryptic tracebacks.
- **Alternatives considered**:
  - Relying solely on `requires-python = ">=3.11"` in `pyproject.toml`: only fires during `pip install`, not if invoked directly with an older interpreter or from a broken environment.

## 3. Package Metadata & Bundled Runtime Assets

- **Decision**:
  - Enrich `pyproject.toml` with complete PEP 621 metadata (`readme = "README.md"`, `license`, `authors`, `keywords`, `classifiers`, `project.urls`) and ensure `include-package-data` / `[tool.setuptools.package-data]` bundles all `standup_ai.web` static assets (`*.html`, `*.css`, `*.js`) and all `standup_ai.demo` dataset files.
  - Add automated packaging tests in `tests/test_packaging_and_release.py` that verify `pyproject.toml` metadata, version consistency across `pyproject.toml`, `standup_ai.__version__`, `CHANGELOG.md`, and `standup-ai --version`, and verify that all static UI assets and demo dataset files resolve via `importlib.resources` independently of the current working directory.
- **Rationale**: Guarantees that an installed wheel/package run from any directory (e.g., `C:\Users\alice\Desktop`) works identically to running from the source checkout.
- **Alternatives considered**:
  - Checking assets via relative filesystem paths from `Path.cwd()`: fragile outside the source tree and fails clean-machine verification.

## 4. Community README & Anonymized Screenshots

- **Decision**:
  - Replace the 2-line stub `README.md` with a comprehensive, newcomer-friendly community README covering: value proposition & what it replaces, anonymized Demo Mode screenshots (`docs/screenshots/`), prerequisites & single-command Windows install/launch, Demo Mode walkthrough, privacy architecture, optional sources (local Git active; GitHub/Jira/Outlook 365/Google Calendar clearly marked as planned v1 specs), update/uninstall + exact `%APPDATA%\standup-from-ai-sessions` and Windows Credential Manager (`standup-from-ai-sessions`) cleanup steps, and Windows troubleshooting.
  - Capture crisp screenshots directly from the live `--demo` web UI using Playwright against `127.0.0.1` so screenshots are 100% synthetic, anonymized, and visually faithful to the shipped app.
- **Rationale**: Satisfies Constitution Principle V (<5 min install from README alone) and Principle VII (synthetic data only, zero real transcripts or credentials in repo).
- **Alternatives considered**:
  - Hand-drawn ASCII mockups only: does not satisfy the spec requirement for real visual screenshots.

## 5. Windows CI, Versioned Releases, and Clean-Machine Verification

- **Decision**:
  - Add `.github/workflows/ci.yml` running on `windows-latest` on every `pull_request` to `main` and `push` to `main`: sets up Python 3.11 and 3.12, installs the package + dev dependencies, builds a wheel, installs the wheel into a fresh isolated venv outside the repo directory to smoke-test `standup-ai --version` and bundled asset loading, and runs `pytest`.
  - Add `.github/workflows/release.yml` triggered on `v*.*.*` tags on `windows-latest`: validates tag-to-package-to-changelog version parity, runs `pytest`, builds wheel + sdist, extracts the version's release notes section from `CHANGELOG.md`, and publishes a GitHub Release with attached distributions.
  - Add `CHANGELOG.md` (Keep a Changelog format) and `docs/release-verification.md` (literal clean-Windows release verification checklist from fresh install → copied demo draft → real-session draft → update & uninstall cleanup).
- **Rationale**: Automates Windows regression detection on every PR, keeps versioned releases reproducible and concise, and codifies the clean-machine acceptance gate.
- **Alternatives considered**:
  - Linux-only CI: violates the spec requirement to run automated tests on Windows for every PR and misses Windows path/encoding issues.
