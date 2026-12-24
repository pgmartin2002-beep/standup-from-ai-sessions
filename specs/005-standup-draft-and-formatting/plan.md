# Implementation Plan: Standup Draft Generation and Formatting

**Branch**: `005-standup-draft-and-formatting` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

**Note**: This plan builds directly on Specs 001–004 (`standup_ai.ingestion`, `standup_ai.privacy`, `standup_ai.signals`, `standup_ai.providers`, `standup_ai.config`, `standup_ai.state`).

## Summary

Implement the standup draft generation, deterministic honesty post-processing, localization, custom template management, and copy-ready Slack `mrkdwn` / Microsoft Teams Markdown formatting layer under `src/standup_ai/draft/`. The layer builds a strict generation prompt for the Spec 004 `LLMProvider` contract, enforces deterministic evidence ceilings, `[inferred]` marking, ticket grouping, 6-line block caps, and empty-block guiding questions locally after synthesis, renders instantaneously between Slack and Teams formats without re-calling the LLM, persists only `last_generated_at` (never draft text), and never auto-posts to any external channel.

## Technical Context

**Language/Version**: Python 3.11+ (matching `pyproject.toml` and Specs 001–004)

**Primary Dependencies**: Python standard library (`dataclasses`, `enum`, `json`, `re`, `urllib.parse`, `datetime`, `pathlib`) + existing internal packages (`standup_ai.providers`, `standup_ai.signals`, `standup_ai.config`, `standup_ai.state`). Zero new third-party dependencies required.

**Storage**: Local JSON files in `%APPDATA%\standup-from-ai-sessions\` (Windows) / XDG config dir:
- `standup_preferences.json`: user output language, preferred copy format (`slack`/`teams`), and optional custom `StandupTemplate` (non-secret).
- `state.json` (existing `standup_ai.state`): `last_generated_at` UTC timestamp only. Generated draft text is NEVER persisted to disk.

**Testing**: `pytest>=8.0` with synthetic fixtures in `tests/` (unit tests + end-to-end contract tests with stubbed `LLMProvider` implementations).

**Target Platform**: Windows-first (Python 3.11+), cross-platform compatible (macOS/Linux).

**Project Type**: Python library package (`src/standup_ai/draft/`) consumed by the upcoming Spec 006 local web UI and CLI.

**Performance Goals**:
- Deterministic format switching (Slack ↔ Teams) and template rendering: < 50 ms (target < 5 ms, pure in-memory string formatting, zero LLM calls).
- Post-processing and honesty validation: < 10 ms.
- End-to-end generation remains within the 30-second budget established in Spec 004.

**Constraints**:
- Zero network calls to Slack, Microsoft Teams, or any external messaging API (human-in-the-loop editable draft only).
- Hard cap of 6 lines per block across all 4 blocks.
- Deterministic evidence labels cannot be upgraded by LLM output; prose-only deductions and local-session-only blockers MUST carry `[inferred]`.
- Output language independent of input session language; `[inferred]` marker kept literal.

**Scale/Scope**: Single developer's daily standup (typically 1–50 redacted work items per generation window, producing 4 blocks of 0–6 lines each).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Private by Default**: PASS — Accepts only `RedactedPayload` (`redacted=True`) and passes it to Spec 004 `LLMProvider` (which enforces privacy boundaries and residual secret masking). Preferences storage rejects any secret keys/values. No telemetry or external servers.
- **II. Human in the Loop**: PASS — Always returns an editable `StandupDraft` with copy-ready text; zero auto-posting code or messaging API clients exist anywhere in the codebase.
- **III. Honest, Evidence-Backed Output**: PASS — Deterministic post-processing enforces certainty ceilings (`applied_validated` > `applied_pending_review` > `proposed_research` > `prose_only`), forces `[inferred]` on prose-only deductions and local-session-only blockers, groups by ticket, caps at 6 lines per block, leaves evidence-free blocks empty with a guiding question, and uses a strict prompt + JSON schema contract.
- **IV. Local AI Sessions as Core, Everything Else Optional**: PASS — Explicit sparse-source rules handle local-sessions-only payloads cleanly (deriving Planned today from unchecked plan items / unfinished branches and Blockers only from explicit statements marked `[inferred]`).
- **V. Windows-First, Install in Under 5 Minutes**: PASS — Pure Python 3.11+ with zero new dependencies; uses `default_config_dir()` (`%APPDATA%` on Windows) via `pathlib.Path`.
- **VI. Spec-First, AI-Generated Code**: PASS — Follows `docs/intent.md`, ADR-002, ADR-004, and Spec Kit artifacts under `specs/005-standup-draft-and-formatting/`.
- **VII. Tested with Synthetic Data Only**: PASS — All unit and integration tests use anonymized synthetic payloads and stubbed providers.

*Post-Design Re-Check (after Phase 1)*: All seven principles remain satisfied with zero violations. No Complexity Tracking waivers needed.

## Project Structure

### Documentation (this feature)

```text
specs/005-standup-draft-and-formatting/
├── spec.md              # Feature specification
├── plan.md              # This file
├── research.md          # Phase 0 design decisions
├── data-model.md        # Phase 1 domain entities and validation rules
├── quickstart.md        # Phase 1 validation guide
├── contracts/
│   └── draft-contract.md # Public Python API and rendering contract
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
src/standup_ai/
├── config.py                    # Extended with StandupPreferences load/save
├── state.py                     # Existing last_generated_at persistence (reused)
├── providers/                   # Existing Spec 004 LLMProvider & guardrails (reused)
├── signals/                     # Existing Spec 003 WorkItem & EvidenceCategory (reused)
└── draft/
    ├── __init__.py              # Public API exports
    ├── models.py                # BlockKey, OutputFormat, DraftLink, FormattedDraftItem, DraftBlock, StandupTemplate, GenerationOptions, StandupDraft
    ├── localization.py          # Localized headings, empty-block guiding questions, evidence labels (en, es, custom fallback)
    ├── prompt_builder.py        # Strict honesty prompt instructions + WorkItem-to-RedactedPayload adapter
    ├── postprocess.py           # Deterministic certainty ceiling, [inferred] enforcement, ticket grouping, 6-line cap, empty-block questions
    ├── formatter.py             # Instantaneous Slack mrkdwn & Teams Markdown renderer with safe link formatting
    └── generator.py             # End-to-end generate_standup_draft() orchestrator

tests/
├── unit/
│   ├── test_draft_models_and_template.py
│   ├── test_draft_localization.py
│   ├── test_draft_postprocess.py
│   ├── test_draft_formatter.py
│   └── test_standup_preferences.py
└── integration/
    └── test_standup_draft_generation.py
```

**Structure Decision**: Single-project Python package layout extending `src/standup_ai/` with a dedicated `draft/` subpackage, mirroring the existing `ingestion/`, `privacy/`, `signals/`, and `providers/` subpackages.

## Complexity Tracking

No constitution violations; no complexity waivers required.
