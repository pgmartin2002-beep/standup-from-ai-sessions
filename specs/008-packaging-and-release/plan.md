# Implementation Plan: Packaging, Community README, and Release

**Branch**: `008-packaging-and-release` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

**Note**: This plan was generated via `/speckit-plan` following `.specify/memory/constitution.md` and `docs/adr/001-windows-packaging-and-ui.md`.

## Summary

Make `standup-from-ai-sessions` installable and usable on a clean Windows machine in under 5 minutes using only `README.md`. This plan adds complete PEP 621 package metadata, CLI version inspection (`--version`) and runtime prerequisite checking, a `python -m standup_ai` fallback entrypoint, a comprehensive newcomer-friendly `README.md` with anonymized `--demo` screenshots, `CHANGELOG.md`, Windows CI (`.github/workflows/ci.yml`), versioned release automation (`.github/workflows/release.yml`), a literal clean-Windows release verification protocol (`docs/release-verification.md`), and automated packaging/documentation verification tests.

## Technical Context

**Language/Version**: Python 3.11+ (Windows-first per ADR-001)

**Primary Dependencies**: `fastapi`, `uvicorn`, `keyring`, `PyYAML`, `tzdata`, `tzlocal` (all pure-Python or prebuilt Windows wheels; zero C++ build steps); `setuptools>=68` build backend; GitHub Actions (`windows-latest`) for CI and releases.

**Storage**: Local user config/state in `%APPDATA%\standup-from-ai-sessions`; optional credentials in Windows Credential Manager under service `standup-from-ai-sessions`. Demo mode uses zero disk/keyring storage.

**Testing**: `pytest` (unit, integration, packaging/wheel-asset checks, README/changelog/workflow contract tests).

**Target Platform**: Windows 10 / Windows 11 (primary v1 target per ADR-001 and Constitution Principle V).

**Project Type**: Local Python CLI + `127.0.0.1` FastAPI static Web UI package.

**Performance Goals**: Clean Windows install + launch + copied demo draft in < 5 minutes; standup run in < 30 seconds.

**Constraints**: Zero telemetry; zero real user data or credentials in screenshots/fixtures/docs; single documented install command and single launch command; clean uninstall docs covering `%APPDATA%\standup-from-ai-sessions` and Windows Credential Manager.

**Scale/Scope**: Single-user local developer tool distributed via GitHub Releases / direct GitHub archive install.

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-evaluated after Phase 1 design.*

| Principle | Status | Verification |
|---|---|---|
| I. Private by Default | PASS | README prominently documents workspace allowlist, local secret redaction, mandatory payload preview, `127.0.0.1`-only binding, Windows Credential Manager, and zero telemetry; uninstall docs explain exact cleanup of config and credentials. |
| II. Human in the Loop | PASS | README and screenshots depict editable draft + manual copy workflow; never auto-posts. |
| III. Honest, Evidence-Backed Output | PASS | README explains deterministic evidence signals and `[inferred]` tagging accurately. |
| IV. Local AI Sessions as Core, Everything Else Optional | PASS | README presents Claude Code & Copilot CLI as core, local Git as active optional source, and GitHub/Jira/Outlook/Google Calendar as upcoming optional sources with graceful degradation. |
| V. Windows-First, Install in Under 5 Minutes | PASS | Single Windows install command (`python -m pip install --user --upgrade ...`), single launch command (`standup-ai` / `standup-ai --demo`), `python -m standup_ai` fallback, missing-runtime guidance, and clean-Windows verification checklist. |
| VI. Spec-First, AI-Generated Code | PASS | Full Spec Kit flow (`specify` → `plan` → `tasks` → `analyze` → `implement` → `converge`) aligned with ADR-001. |
| VII. Tested with Synthetic Data Only | PASS | Screenshots captured exclusively from `--demo` mode; automated tests use synthetic data and verify packaging/README/CI contracts. |

*Post-Design Re-Check*: All 7 principles remain PASS with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/008-packaging-and-release/
├── plan.md              # This file (/speckit-plan output)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   └── packaging-and-release-contract.md
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 output (/speckit-tasks)
```

### Source Code & Repository Artifacts (repository root)

```text
.github/
└── workflows/
    ├── ci.yml                     # Windows CI on every PR & push to main
    └── release.yml                # Versioned GitHub Releases on v*.*.* tags

docs/
├── release-verification.md        # Literal clean-Windows verification checklist
└── screenshots/                   # Anonymized --demo UI screenshots for README
    ├── demo-sessions-preview.png
    └── demo-standup-draft.png

src/standup_ai/
├── __init__.py                    # Re-export __version__
├── __main__.py                    # python -m standup_ai fallback entrypoint
├── version.py                     # Canonical version helper & release-notes parser helper
└── cli.py                         # Add --version/-V and check_runtime_version()

tests/
└── test_packaging_and_release.py  # Automated tests for version, runtime guard, assets, README, changelog, workflows

CHANGELOG.md                       # Concise versioned release notes
README.md                          # Complete community-facing Windows-first README
pyproject.toml                     # Enriched PEP 621 metadata & verified package-data
```

**Structure Decision**: Reuse the existing single-package `src/standup_ai/` + `tests/` layout from Specs 001–007 and add standard repository-root packaging/release artifacts (`README.md`, `CHANGELOG.md`, `.github/workflows/`, `docs/screenshots/`, `docs/release-verification.md`).

## Complexity Tracking

No constitution violations; no extra complexity justifications required.
