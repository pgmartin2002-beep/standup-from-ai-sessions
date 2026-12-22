# Implementation Plan: Local Git Inspection and Deterministic Signals

**Branch**: `003-local-git-and-deterministic-signals` | **Date**: 2026-12-22 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Enrich Spec 002's compacted, secret-redacted AI sessions with zero-auth, zero-network local Git inspection (scoped strictly to allowed session workspaces), deterministic 4-category evidence classification (`applied_validated`, `applied_pending_review`, `proposed_research`, `prose_inferred` with `[inferred]`), ticket-key extraction and multi-agent de-duplication into unified `WorkItem` records, and a reusable shared optional-source contract (`OptionalSourceResult`, `SourceStatus`) that local Git and future optional plugins (GitHub, Jira, Outlook 365, Google Calendar) implement.

## Technical Context

**Language/Version**: Python 3.11+ (matching Specs 001 & 002 and ADR-001)  
**Primary Dependencies**: Python standard library only (`subprocess`, `shutil`, `re`, `dataclasses`, `enum`, `pathlib`, `datetime`, `typing`); reuses existing `standup_ai.models`, `standup_ai.privacy.models`, `standup_ai.privacy.redactor`, and `standup_ai.privacy.workspace`  
**Storage**: N/A (stateless in-memory enrichment over Spec 002 `PrivacyPipelineResult` and read-only local Git inspection)  
**Testing**: `pytest` with unit tests, integration tests using ephemeral `tmp_path` synthetic Git repositories, and a 10-workspace Windows performance test  
**Target Platform**: Windows-first (handling backslashes, drive-letter casing, `GIT_OPTIONAL_LOCKS=0`, `GIT_TERMINAL_PROMPT=0`), cross-platform compatible  
**Project Type**: Local Python library/CLI package (`src/standup_ai/`)  
**Performance Goals**: Local Git inspection + deterministic enrichment across up to 10 allowed workspaces in `< 3.0s` on Windows (SC-004), keeping total standup generation well under the 30-second budget  
**Constraints**: Zero-auth and zero-network local Git; never open workspaces outside the Spec 002 allowlist; never emit `applied_validated` without verifiable merge evidence; scrub extracted Git text through local secret redaction  
**Scale/Scope**: Typical daily developer workload of 1–10 allowed workspaces, 1–50 sessions, and 0–100 local commits within the active time window

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Private by Default**: **PASS** — Local Git inspection runs strictly on `CompactedSession.workspace_path` values already filtered by Spec 002's allowlist/denylist. Extracted commit subjects and branch names pass through `redact_text()` before entering `EnrichmentReport`. Zero network calls, zero telemetry.
- **II. Human in the Loop**: **PASS** — Produces structured deterministic evidence for downstream preview and editable drafting; performs zero write operations to Git or external channels.
- **III. Honest, Evidence-Backed Output**: **PASS** — Implements the exact 4 deterministic evidence categories, enforces `inferred=True` on `prose_inferred`, enforces timestamp-bounded attribution, merges multi-session/multi-agent/commit work into unified ticket-grouped `WorkItem`s, and guarantees `applied_validated` is never emitted without merge verification.
- **IV. Local AI Sessions as Core, Everything Else Optional**: **PASS** — Local Git is implemented as an optional zero-auth source conforming to the shared `OptionalSourceResult` contract; disabled/missing/non-Git/corrupted repos degrade gracefully with explicit `skip_reason` and warnings.
- **V. Windows-First, Install in Under 5 Minutes**: **PASS** — Zero new third-party dependencies (stdlib `subprocess` only), Windows path normalization, `GIT_OPTIONAL_LOCKS=0`, and `< 3s` 10-workspace benchmark.
- **VI. Spec-First, AI-Generated Code**: **PASS** — Follows `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement` → `/speckit-converge`; aligns with accepted ADRs 001–004.
- **VII. Tested with Synthetic Data Only**: **PASS** — All unit and integration tests use anonymized synthetic sessions and ephemeral temporary Git repositories created in `tmp_path`; zero real user logs or credentials.

*Post-Phase 1 Re-Check*: **PASS** — Data model (`data-model.md`) and contracts (`contracts/signals-and-sources-api.md`) preserve every invariant with zero new dependencies and zero constitution violations.

## Project Structure

### Documentation (this feature)

```text
specs/003-local-git-and-deterministic-signals/
├── plan.md                                 # This file (/speckit-plan output)
├── research.md                             # Phase 0 research decisions
├── data-model.md                           # Phase 1 immutable domain models
├── quickstart.md                           # Phase 1 validation guide
├── contracts/
│   └── signals-and-sources-api.md          # Phase 1 shared source & signals API contract
├── checklists/
│   └── requirements.md                     # Spec quality checklist (16/16)
└── tasks.md                                # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
src/standup_ai/
├── __init__.py                             # Re-export Spec 003 public API
├── sources/
│   ├── __init__.py
│   └── contract.py                         # SourceStatus, OptionalSourceResult, OptionalSource
└── signals/
    ├── __init__.py
    ├── models.py                           # EvidenceCategory, GitCommitInfo, LocalGitWorkspaceSnapshot, ExternalMergeSignal, EvidenceItem, WorkItem, EnrichmentReport
    ├── local_git.py                        # Zero-auth, zero-network local Git workspace inspector
    ├── classifier.py                       # Deterministic 4-category evidence classifier
    ├── tickets.py                          # Ticket key extraction and precedence rules
    ├── deduplicator.py                     # Multi-session, multi-agent, and commit WorkItem grouping
    └── pipeline.py                         # enrich_sessions() orchestrator

tests/
├── unit/
│   ├── test_source_contract.py
│   ├── test_local_git.py
│   ├── test_classifier.py
│   └── test_tickets_and_dedup.py
└── integration/
    └── test_signals_pipeline.py            # End-to-end tests with ephemeral Git repos + 10-workspace benchmark
```

**Structure Decision**: Extend the existing single-package `src/standup_ai/` layout established in Specs 001 and 002 by adding `src/standup_ai/sources/` for the cross-cutting optional-source contract (reused by Specs 009–012) and `src/standup_ai/signals/` for local Git inspection, classification, ticket matching, and de-duplication.

## Complexity Tracking

No Constitution Check violations; table not required.

