# Quickstart Validation: Session Readers and Time Window

**Feature**: `001-session-readers-and-time-window`  
**Date**: 2026-12-22

## Prerequisites
- Windows (or macOS/Linux) with **Python 3.11+** installed (`python --version`).
- Repository cloned locally.

## 1. Install in Editable Mode with Dev Dependencies
```powershell
python -m pip install -e ".[dev]"
```

## 2. Run the Automated Test Suite
```powershell
pytest tests/ -v
```

### Expected Outcomes
- **Time window tests** pass across:
  - Standard weekday morning → previous day `00:00:00`–`23:59:59.999999`
  - Monday morning → Friday `00:00:00` to Sunday `23:59:59.999999`
  - Post-holiday morning (e.g. Friday holiday on Monday run) → Thursday
  - Custom 4-day week (Mon–Thu) on Monday run → Thursday
  - DST spring-forward (23h day) and fall-back (25h day) transitions
  - Overrides `last_24h`, `last_48h`, `last_72h`, and `since_last_generated` (including fallback when missing/corrupted)
- **Claude Code parser tests** pass on anonymized synthetic fixtures (`tests/fixtures/claude_code/v1/`):
  - Extracts messages, `tool_use` / `tool_result`, file-edit target paths, `cwd`, and UTC timestamps
  - Filters multi-day & midnight-spanning sessions strictly by event timestamp
- **Copilot CLI parser tests** pass on anonymized synthetic fixtures (`tests/fixtures/copilot_cli/v1/`):
  - Uses `events.jsonl` as primary source, enriches with `workspace.yaml`, `plan.md`, and read-only `session-store.db`
  - Falls back to `session-store.db` when `events.jsonl` is absent
  - Respects `COPILOT_HOME` and custom path overrides
- **Resilience & warning tests** pass:
  - Unknown format versions emit `unknown_format_version` without crashing
  - Malformed/truncated JSONL lines emit `malformed_line` while preserving valid lines
  - Missing companion files and missing `workspace_path` emit structured warnings (`missing_companion_file`, `missing_workspace_path`)
  - Empty / non-existent directories return an empty session list with populated `searched_paths`

## 3. Smoke-Check Performance Target (`SC-005`)
Run the benchmark test verifying 100 synthetic session files scan and normalize in under 3 seconds:
```powershell
pytest tests/ -k "performance" -v
```
