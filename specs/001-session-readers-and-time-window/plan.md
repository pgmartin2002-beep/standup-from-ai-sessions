# Implementation Plan: Session Readers and Time Window

**Branch**: `001-session-readers-and-time-window` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Implement the foundational Python ingestion and time-window layer (`src/standup_ai/`) that discovers and reads local Claude Code and GitHub Copilot CLI session transcripts using versioned parsers, computes accurate standup time windows (defaulting to `00:00:00` of the previous working day through `23:59:59.999999` of the day before today, with timezone, working-day, holiday, and manual override support), attributes work strictly by individual event timestamp, emits structured non-fatal warnings on unknown or malformed inputs, and ships with anonymized synthetic fixtures for automated testing.

## Technical Context

**Language/Version**: Python `>=3.11` (compatible with 3.11–3.15+, per accepted ADR-001)  
**Primary Dependencies**: Python standard library (`dataclasses`, `sqlite3`, `json`, `zoneinfo`, `pathlib`), `PyYAML>=6.0` (for `workspace.yaml`), `tzdata>=2024.1` (Windows IANA timezone support), `tzlocal>=5.0` (host timezone name, including Windows)  
**Storage**: Read-only access to local session files (`*.jsonl`, `workspace.yaml`, `plan.md`, `session-store.db`); single lightweight local timestamp metadata file (`%APPDATA%\standup-from-ai-sessions\state.json` on Windows, `$XDG_CONFIG_HOME/standup-from-ai-sessions/state.json` on POSIX) storing only `last_generated_at`  
**Testing**: `pytest>=8.0` with anonymized synthetic fixtures under `tests/fixtures/`  
**Target Platform**: Windows first (backslashes, `%USERPROFILE%`, `%APPDATA%`, `COPILOT_HOME`), cross-platform POSIX compatible  
**Project Type**: Local Python package (`src/` layout) providing core ingestion & time-window modules for downstream CLI/FastAPI specs  
**Performance Goals**: Scan and normalize 100 local session files in `< 3 seconds` (`SC-005`), supporting the overall `< 30 seconds` standup target  
**Constraints**: Zero native C++ compilation on Windows; read-only SQLite URI access (`mode=ro`); zero network calls; never store standup content or secrets  
**Scale/Scope**: Single developer workstation (tens to hundreds of local session files, multi-day transcripts up to several MB each)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Research Check | Post-Design Check | Notes |
|---|---|---|---|
| **I. Private by Default** | PASS | PASS | Spec 001 makes zero network/LLM calls, never stores secrets, exposes `workspace_filter` hook so Spec 002 blocks disallowed folders before reading transcripts, and preserves `workspace_path = None` + warning so Spec 002 excludes unknown-origin sessions by default. |
| **II. Human in the Loop** | PASS | PASS | Read-only local ingestion; no posting or automated output actions. |
| **III. Honest, Evidence-Backed Output** | PASS | PASS | Attributes strictly by individual event timestamp (`FR-009`), preserves `tool_name`, `target_paths`, and `plan.md` checklist items for Spec 003 deterministic heuristics. |
| **IV. Local AI Sessions as Core, Everything Else Optional** | PASS | PASS | Reads Claude Code and Copilot CLI via versioned per-agent parsers (`ClaudeCodeV1Parser`, `CopilotCliV1Parser`); missing agent dirs, missing companions, malformed lines, and unknown versions emit structured warnings instead of failing. |
| **V. Windows-First, Install in Under 5 Minutes** | PASS | PASS | Pure-Python/stdlib core (`sqlite3`, `zoneinfo` + `tzdata`, `PyYAML`) with zero C++ build requirements on Windows; resolves `%USERPROFILE%`, `%APPDATA%`, `COPILOT_HOME`, and Windows drive-letter/backslash paths cleanly. |
| **VI. Spec-First, AI-Generated Code** | PASS | PASS | Follows accepted ADR-001–004 and Spec Kit workflow (`specify` → `clarify` → `plan`). |
| **VII. Tested with Synthetic Data Only** | PASS | PASS | All fixtures in `tests/fixtures/` are anonymized synthetic data covering each known format version and error mode; real session logs are never used. |

## Project Structure

### Documentation (this feature)

```text
specs/001-session-readers-and-time-window/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── ingestion-api.md # Phase 1 public Python module contracts
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
pyproject.toml
src/
└── standup_ai/
    ├── __init__.py
    ├── models.py                    # AgentType, TimeWindow, NormalizedSession, SessionEvent, IngestionWarning, etc.
    ├── time_window.py               # WorkingSchedule, compute_time_window (working days, holidays, DST, overrides)
    ├── state.py                     # Local last_generated_at timestamp load/save (%APPDATA% / XDG)
    └── ingestion/
        ├── __init__.py
        ├── paths.py                 # Windows-first cross-platform path resolution & normalization
        ├── scanner.py               # Discovery, versioned parser dispatch, event timestamp filtering
        └── parsers/
            ├── __init__.py          # ParserRegistry
            ├── base.py              # SessionParser protocol & shared JSONL / timestamp helpers
            ├── claude_v1.py         # Claude Code JSONL v1 parser
            └── copilot_v1.py        # Copilot CLI v1 parser (events.jsonl primary + workspace.yaml, plan.md, session-store.db)

tests/
├── fixtures/
│   ├── claude_code/
│   │   ├── v1/                      # Synthetic valid, multi-day, midnight, malformed-line, missing-cwd fixtures
│   │   └── unknown_version/         # Synthetic unrecognized format fixture
│   └── copilot_cli/
│       ├── v1/                      # Synthetic events.jsonl + workspace.yaml + plan.md + SQLite generator helper
│       └── unknown_version/         # Synthetic unrecognized format fixture
├── unit/
│   ├── test_time_window.py          # Weekdays, Mondays, holidays, custom schedules, DST, overrides, fallbacks
│   ├── test_paths_and_state.py      # Windows/POSIX paths, COPILOT_HOME, state.json load/save
│   ├── test_claude_v1_parser.py     # Claude Code v1 normalization & resilience
│   └── test_copilot_v1_parser.py    # Copilot CLI v1 normalization, metadata enrichment & SQLite fallback
└── integration/
    └── test_session_scanner.py      # End-to-end scan across both agents, event filtering, warnings, 100-file perf check
```

**Structure Decision**: Single Python package using standard `src/standup_ai/` layout so Specs `002`–`011` can add sibling subpackages (`privacy/`, `signals/`, `providers/`, `standup/`, `web/`, `integrations/`) cleanly under `src/standup_ai/` without restructuring.

## Complexity Tracking

No Constitution Check violations. All principles I–VII pass without exception.
