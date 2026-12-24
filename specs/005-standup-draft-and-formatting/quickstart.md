# Quickstart Validation Guide: Standup Draft Generation and Formatting

**Feature**: `005-standup-draft-and-formatting`
**Date**: 2026-12-24

## Prerequisites

- Python 3.11+ with project dependencies installed (`pip install -e ".[dev]"`).
- Existing Specs 001–004 tests passing (`pytest`).

## Validation Scenarios

### 1. Run Spec 005 Unit & Integration Tests
```powershell
pytest tests/unit/test_draft_models_and_template.py tests/unit/test_draft_localization.py tests/unit/test_draft_postprocess.py tests/unit/test_draft_formatter.py tests/unit/test_standup_preferences.py tests/integration/test_standup_draft_generation.py -v
```
Expected: All tests pass, covering:
- 4-block structure, ticket grouping, and hard 6-line cap per block.
- Deterministic evidence ceiling enforcement (LLM cannot upgrade `prose_only` or `applied_pending_review` to `applied_validated`) and mandatory `[inferred]` tagging.
- Local-sessions-only sparse-source rules (Planned today from unchecked plan items / unfinished branches; Blockers marked `[inferred]`; empty blocks show guiding questions with zero fabricated items).
- Instantaneous (< 50 ms) Slack `mrkdwn` (`*bold*`, `<url|label>`) and Microsoft Teams Markdown (`**bold**`, `[label](url)`) rendering with safe fallback for invalid URLs.
- Cross-language generation (`en` ↔ `es` and custom languages) preserving ticket keys and `[inferred]`.
- Custom template validation, rendering, persistence, and reset-to-default.
- Timestamp-only persistence (`state.json` updated, zero draft text written to disk) and zero external posting calls.

### 2. Full Regression Suite
```powershell
pytest
```
Expected: All Spec 001–005 tests pass with zero regressions.
