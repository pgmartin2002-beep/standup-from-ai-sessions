# Implementation Plan: Workspace Privacy, Local Compaction, and Secret Redaction

**Branch**: `002-workspace-privacy-and-redaction` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Implement the local-first privacy pipeline (`standup_ai.config` and `standup_ai.privacy`) on top of Spec 001's session readers. Before any full transcript parsing occurs, sessions are filtered against a fail-closed workspace allowlist and higher-precedence subfolder denylist using cross-platform segment-boundary path matching, while recording an inspectable omission summary and discovering distinct workspace paths. Allowed sessions are compacted locally (dropping `EventKind.OTHER` noise, bounding bulky tool outputs and per-session character budgets while preserving user prompts, assistant decisions, edited file paths, and UTC timestamps) and scrubbed by a deterministic, ordered secret redaction engine covering PEM private keys, connection strings, bearer/basic auth headers, JWTs, provider API keys, and credential assignments. Settings persist atomically in `%APPDATA%\standup-from-ai-sessions\config.json` on Windows (and XDG config on POSIX) with anti-secret validation.

## Technical Context

**Language/Version**: Python 3.11+ (matching Spec 001 `pyproject.toml`)

**Primary Dependencies**: Python 3.11+ standard library only (`re`, `json`, `os`, `pathlib`, `dataclasses`, `collections`, `tempfile`); reuses existing `standup_ai` Spec 001 models and path utilities (`PyYAML`, `tzdata`, `tzlocal` already installed). Zero new runtime dependencies.

**Storage**: Local JSON configuration file (`%APPDATA%\standup-from-ai-sessions\config.json` on Windows; `$XDG_CONFIG_HOME/standup-from-ai-sessions/config.json` or `~/.config/standup-from-ai-sessions/config.json` on macOS/Linux) with atomic temp-file replacement. No secrets persisted in plain-text config.

**Testing**: `pytest>=8.0` with unit tests, integration tests, synthetic secret-leak fixtures (`tests/fixtures/privacy/`), and a 100-session performance benchmark.

**Target Platform**: Windows-first (`%APPDATA%`, backslashes, drive letters, case-insensitive path matching) with cross-platform POSIX support (XDG config, case-sensitive paths).

**Project Type**: Local Python library package (`src/standup_ai/`) consumed by downstream specs (`003`–`007`).

**Performance Goals**: End-to-end privacy filtering, compaction, and secret redaction over 100 synthetic sessions in `< 2.0s` (`SC-005`), and `>= 70%` payload size reduction on sessions with 50 KB+ tool outputs (`SC-004`).

**Constraints**: Offline-only, zero external calls, zero full transcript reads for excluded workspaces (`FR-005`), fail-closed on missing or corrupted config (`FR-009`), zero raw secrets in outputs/warnings/summaries (`FR-014`).

**Scale/Scope**: Personal developer machine scale (tens to hundreds of local session files, megabytes of raw JSONL compacted to kilobytes of redacted payload).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Principle I — Private by Default**: **PASS** (Pre- & Post-Design). Allowlist defaults to empty (fail-closed); denylist overrides allowlist; missing workspace paths are excluded by default; exclusion runs via Spec 001's `workspace_filter` *before* full transcript parsing so unapproved folders are never opened; local compaction + secret redaction run before any payload leaves the pipeline; plain-text config rejects secrets; no telemetry or network calls.
- **Principle II — Human in the Loop**: **PASS** (Pre- & Post-Design). Produces an inspectable `PrivacyPipelineResult` (`CompactedSession` list, `OmissionSummary`, `RedactionSummary`, `CompactionStats`) specifically designed for mandatory human preview in Spec 006; performs no posting or external submission.
- **Principle III — Honest, Evidence-Backed Output**: **PASS** (Pre- & Post-Design). Compaction preserves UTC event timestamps, `tool_name`, `target_paths`/`edited_files`, user prompts, and assistant decisions without fabricating or altering provenance.
- **Principle IV — Local AI Sessions as Core, Everything Else Optional**: **PASS** (Pre- & Post-Design). Operates strictly on local Claude Code and Copilot CLI sessions from Spec 001; degrades gracefully with structured warnings on missing/corrupted config or missing workspace metadata.
- **Principle V — Windows-First, Install in Under 5 Minutes**: **PASS** (Pre- & Post-Design). Zero new dependencies, pure Python stdlib, resolves `%APPDATA%\standup-from-ai-sessions\config.json` on Windows and handles Windows path normalization (`C:\...`, UNC paths, mixed separators, case-insensitivity).
- **Principle VI — Spec-First, AI-Generated Code**: **PASS** (Pre- & Post-Design). Follows `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement` → `/speckit-converge` and aligns with ADR-001 and ADR-004.
- **Principle VII — Tested with Synthetic Data Only**: **PASS** (Pre- & Post-Design). Dedicated synthetic secret-leak and bulky-transcript fixtures under `tests/fixtures/privacy/`; zero real user session logs or real credentials committed.

## Project Structure

### Documentation (this feature)

```text
specs/002-workspace-privacy-and-redaction/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── privacy-api.md   # Phase 1 public API contract
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/standup_ai/
├── __init__.py                  # Export Spec 001 + Spec 002 public APIs
├── models.py                    # Add WarningCode.INVALID_CONFIG_FILE & SECRET_REJECTED_IN_CONFIG
├── state.py                     # Reuse default_config_dir() from config.py
├── config.py                    # default_config_dir, PrivacySettings, load/save with atomic write & secret rejection
└── privacy/
    ├── __init__.py              # Public exports for privacy subpackage
    ├── models.py                # OmissionReason, WorkspaceStatus, SecretCategory, summaries, CompactedSession, PrivacyPipelineResult
    ├── workspace.py             # path_is_within, evaluate_workspace, discover_workspaces
    ├── redactor.py              # Compiled ordered regex redactor, redact_text, contains_secret
    ├── compactor.py             # compact_session (noise drop, tool-output & session budget bounding, full-field redaction)
    └── pipeline.py              # run_privacy_pipeline (pre-parse filtering + omission tracking + compaction + redaction)

tests/
├── fixtures/
│   └── privacy/
│       ├── secret_leaks_claude.jsonl        # Synthetic Claude Code session with all 6 secret categories
│       ├── bulky_tool_output_claude.jsonl   # Synthetic session with 50 KB+ tool output & noise events
│       └── clean_engineering_claude.jsonl   # Synthetic non-secret technical text (0% false-positive check)
├── unit/
│   ├── test_config.py
│   ├── test_workspace_privacy.py
│   ├── test_redactor.py
│   └── test_compactor.py
└── integration/
    └── test_privacy_pipeline.py
```

**Structure Decision**: Extends the existing `src/standup_ai/` single-package layout established in Spec 001 by adding `config.py` (sharing `default_config_dir()` with `state.py`) and a focused `privacy/` subpackage (`models.py`, `workspace.py`, `redactor.py`, `compactor.py`, `pipeline.py`), keeping every privacy concern modular, independently testable, and free of external dependencies.

## Complexity Tracking

No Constitution Check violations. Zero extra runtime dependencies and no architectural deviations from ADR-001 or ADR-004.

