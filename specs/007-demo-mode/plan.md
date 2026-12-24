# Implementation Plan: Demo Mode

**Branch**: `007-demo-mode` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

Add a `--demo` mode to `standup-ai` powered by a bundled, strictly anonymized synthetic dataset (`src/standup_ai/demo/data/`) containing synthetic Claude Code and Copilot CLI sessions, synthetic local Git snapshots, and synthetic GitHub/Jira/calendar context. Demo mode runs completely isolated in memory with zero reads or writes to real host files, provides a deterministic offline `DemoOfflineProvider` (`demo_mock`) as the default synthesizer (while still allowing optional live provider selection), exposes a clear Demo Mode banner and one-click Reset in the local web UI, and reuses the exact bundled dataset as the single source of truth for the automated offline end-to-end verification suite.

## Technical Context

**Language/Version**: Python 3.11+ (Windows-first, cross-platform paths)
**Primary Dependencies**: FastAPI, Uvicorn, PyYAML, tzdata, tzlocal, keyring (existing project dependencies — zero new runtime dependencies)
**Storage**: Bundled read-only package data (`src/standup_ai/demo/data/`); ephemeral in-memory state only during `--demo` runs (zero disk writes)
**Testing**: pytest + FastAPI/httpx `TestClient` (existing dev dependencies)
**Target Platform**: Windows 10/11 primary (cross-platform compatible)
**Project Type**: Local CLI + loopback (`127.0.0.1`) web UI package (`standup-from-ai-sessions`)
**Performance Goals**: Full `--demo` preview + offline generation cycle in < 5 seconds; interactive user trial in < 60 seconds
**Constraints**: Zero real filesystem reads/writes outside bundled demo package data; zero network calls in default offline demo mode; zero new third-party dependencies; zero CDN assets
**Scale/Scope**: 6 synthetic sessions (Claude Code + Copilot CLI) across 2 allowed work workspaces, 1 denylisted subfolder, and 1 non-allowlisted personal workspace, plus synthetic Git/GitHub/Jira/calendar context

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Principle I (Private by Default)**: PASS — Demo mode enforces the exact allowlist/denylist/redaction/preview pipeline on synthetic data, never opens real host session directories, never runs `git` against real host repos, and never reads/writes real user config or credentials by default.
- **Principle II (Human in the Loop)**: PASS — Demo mode produces an editable draft copied by the user, with explicit-only generation and zero auto-posting or draft persistence.
- **Principle III (Honest, Evidence-Backed Output)**: PASS — Synthetic Git snapshots and PR merge signals exercise deterministic `applied_validated`, `applied_pending_review`, `proposed_research`, and `prose_only` (`[inferred]`) classifications; 4-block format with <= 6 lines per block and Slack/Teams formatting are enforced via the real Spec 005 pipeline.
- **Principle IV (Local AI Sessions as Core, Everything Else Optional)**: PASS — Real `ClaudeV1Parser` and `CopilotV1Parser` parse the bundled synthetic sessions; synthetic Git, GitHub, Jira, and calendar context plug in as optional enrichment sources.
- **Principle V (Windows-First, Install in Under 5 Minutes)**: PASS — `standup-ai --demo` works with zero setup on Windows paths (`C:\demo-workspace\...`), strictly bound to `127.0.0.1`.
- **Principle VI (Spec-First, AI-Generated Code)**: PASS — Follows Spec Kit flow (`specify` → `plan` → `tasks` → `analyze` → `implement` → `converge`) and aligns with ADRs 001–005.
- **Principle VII (Tested with Synthetic Data Only)**: PASS — 100% anonymized synthetic fixtures bundled once and reused by the automated E2E verification suite, including synthetic secret-leak redaction tests.

*Post-Design Re-Check*: All Phase 1 design decisions (`research.md`, `data-model.md`, `contracts/demo-api.md`) preserve full compliance with Principles I–VII with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/007-demo-mode/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── demo-api.md
├── checklists/
│   └── requirements.md
└── tasks.md             # Created by /speckit-tasks
```

### Source Code (repository root)

```text
src/standup_ai/
├── cli.py                           # Add --demo flag and demo launch banner
├── demo/                            # NEW: Bundled demo dataset, loader, models, offline provider
│   ├── __init__.py
│   ├── models.py                    # DemoDataset, DemoOptionalContext, GitHub/Jira/Calendar items
│   ├── loader.py                    # load_demo_dataset() via importlib.resources
│   ├── provider.py                  # DemoOfflineProvider (deterministic offline LLMProvider)
│   └── data/
│       ├── demo_context.json        # Reference clock, allowlist/denylist, Git snapshots, GitHub/Jira/Calendar
│       ├── claude_projects/         # Synthetic Claude Code JSONL sessions (work, denylisted, personal, secret leak)
│       └── copilot_home/
│           └── session-state/       # Synthetic Copilot CLI session folders (workspace.yaml + events.jsonl)
├── providers/
│   ├── models.py                    # Add ProviderId.DEMO_MOCK and ProviderCategory.DEMO
│   └── factory.py                   # Support creating DemoOfflineProvider for ProviderId.DEMO_MOCK
├── signals/
│   └── pipeline.py                  # Allow optional git_snapshots_override to avoid host git calls in demo mode
└── web/
    ├── schemas.py                   # Add demo_mode flag to Bootstrap/Preview DTOs
    ├── service.py                   # Add demo_mode=True in-memory isolation, synthetic context, reset_demo()
    ├── app.py                       # Add POST /api/demo/reset route
    └── static/
        ├── index.html               # Add Demo Mode banner + Reset Demo button
        ├── styles.css               # Style Demo Mode banner
        └── app.js                   # Render Demo Mode banner, Demo provider option, Reset action

tests/
├── unit/
│   ├── test_demo_dataset.py         # Bundled dataset loading, synthetic-only checks, reference clock
│   └── test_demo_provider.py        # DemoOfflineProvider determinism, session responsiveness, en/es/fallback
└── e2e/
    └── test_demo_mode_e2e.py        # Full offline E2E verification suite reusing bundled demo dataset + isolation tests
```

**Structure Decision**: Extend the existing single-package `src/standup_ai/` layout with a dedicated `standup_ai.demo` subpackage that bundles read-only synthetic data via `pyproject.toml` package-data and plugs cleanly into `signals/pipeline.py`, `providers/`, `web/`, and `cli.py`.

## Complexity Tracking

No constitution violations or complexity exemptions required.
