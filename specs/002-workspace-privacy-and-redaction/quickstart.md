# Quickstart Validation: Workspace Privacy, Local Compaction, and Secret Redaction

**Feature**: `002-workspace-privacy-and-redaction`  
**Date**: 2026-12-22

## Prerequisites
- Python 3.11+ with the repository installed in editable mode (`python -m pip install -e ".[dev]"`).

## 1. Run Spec 002 Unit and Integration Tests
```powershell
python -m pytest tests/unit/test_config.py tests/unit/test_workspace_privacy.py tests/unit/test_redactor.py tests/unit/test_compactor.py tests/integration/test_privacy_pipeline.py -v
```

### Expected Outcomes
- **Workspace filtering (`test_workspace_privacy.py`)**:
  - Empty allowlist excludes 100% of sessions (fail-closed) and lists discovered workspaces.
  - Allowlist admits exact matches and nested descendants while rejecting sibling prefixes (`C:\work\app` does not match `C:\work\app-private`).
  - Denylist overrides allowlist for subfolders inside an allowed root.
  - Missing/unknown workspace paths are excluded with `OmissionReason.MISSING_WORKSPACE_PATH`.
  - Excluded session transcripts are verified never to be opened for full parsing.
- **Settings persistence (`test_config.py`)**:
  - Resolves `%APPDATA%\standup-from-ai-sessions\config.json` on Windows and XDG config on POSIX.
  - Saves and reloads cleanly; falls back fail-closed with `WarningCode.INVALID_CONFIG_FILE` on corrupted JSON.
  - Rejects plain-text persistence of secret keys or secret values.
- **Secret redaction (`test_redactor.py`)**:
  - 100% of synthetic secrets (API keys, bearer tokens, JWTs, passwords, multi-line PEM private keys, connection strings) are replaced with `[REDACTED:<CATEGORY>]`.
  - 0% false positives on file paths, git commit SHAs, Jira keys (`PROJ-123`), and public HTTPS URLs.
  - No raw secret text appears in redacted output or `RedactionSummary`.
- **Compaction (`test_compactor.py`)**:
  - Synthetic 50 KB+ tool-output sessions shrink by >= 70% while retaining 100% of user prompts, edited file paths, and UTC timestamps.
- **End-to-end pipeline & performance (`test_privacy_pipeline.py`)**:
  - Runs workspace filtering, compaction, and redaction over synthetic fixtures and completes 100 synthetic sessions in under 2 seconds.

## 2. Run Full Regression Suite (Spec 001 + Spec 002)
```powershell
python -m pytest tests/ -v
```
