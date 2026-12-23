# Implementation Plan: Pluggable LLM Provider Adapters

**Branch**: `004-llm-provider-adapters` | **Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/004-llm-provider-adapters/spec.md`

## Summary

Implement a pluggable, vendor-agnostic LLM provider layer under `src/standup_ai/providers/` supporting three selectable categories—(1) authenticated local coding agent CLIs (`copilot` and `claude`) in non-interactive, tool-disabled mode with dual-layer session self-exclusion, (2) user-supplied direct API key providers (OpenAI, Anthropic, GitHub Models, and OpenAI-compatible endpoints) with OS credential storage via `keyring`, and (3) local loopback-only Ollama for zero external egress. All providers share a single request/response contract, enforce a strict privacy boundary (hard-blocking unredacted raw transcripts and masking any residual secrets/passwords with `****`), fail fast on malformed structured output without automatic retries, enforce configurable timeouts (default 30 seconds) with clean Windows process-tree termination, and report elapsed generation duration against the 30-second budget.

## Technical Context

**Language/Version**: Python 3.11+ (matches `pyproject.toml`: `requires-python = ">=3.11"`)

**Primary Dependencies**: Python standard library (`dataclasses`, `subprocess`, `shutil`, `urllib.request`, `urllib.parse`, `json`, `time`, `tempfile`, `pathlib`) + `keyring>=25.0` (OS credential store for Windows Credential Manager, macOS Keychain, Linux SecretService) + existing `PyYAML>=6.0` for non-secret provider config persistence.

**Storage**: Non-secret provider configuration persisted in local `config.yaml` via `standup_ai.config`; API keys persisted exclusively in the OS credential store via `CredentialStore` (`OsKeyringCredentialStore`). No database.

**Testing**: `pytest>=8.0` with synthetic fixtures, mocked subprocess runners, mocked HTTP/local endpoints, and `InMemoryCredentialStore`.

**Target Platform**: Windows 10/11 first (`%USERPROFILE%`, `%APPDATA%`, `.exe`/`.cmd` CLI shims, `taskkill /F /T /PID` process-tree cleanup), cross-platform compatible on macOS/Linux.

**Project Type**: Python library package (`src/standup_ai/`) consumed by Spec 005 (`standup-draft-and-formatting`) and Spec 006 (`local-web-ui`).

**Performance Goals**: Local provider auto-detection `< 3s` (`SC-001`); generation wall-clock budget `<= 30s` (`SC-006`, `FR-010`); timed-out child process cleanup `< 2s` (`SC-006`).

**Constraints**: Zero external network egress for Ollama (strict loopback `127.0.0.1`/`localhost`/`::1`); zero plain-text secret persistence; zero tool execution in agent CLIs; 0% self-pollution of discovered user sessions; fail-fast validation with no automatic retries.

**Scale/Scope**: Single-developer local workstation; 7 concrete provider IDs across 3 categories; 1 shared `LLMProvider` protocol.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Research Gate | Post-Design Re-Check | Evidence / Notes |
|---|---|---|---|
| **I. Private by Default** | PASS | PASS | Hard-blocks unredacted raw transcripts (`PRIVACY_VIOLATION`); masks residual secrets/passwords with `****` (`FR-004`); API keys stored exclusively in OS credential store via `keyring` (`FR-008`); Ollama locked to loopback (`FR-012`); zero telemetry. |
| **II. Human in the Loop** | PASS | PASS | Providers return only a structured `StandupSynthesisDraft` consumed downstream; zero external posting or side effects. |
| **III. Honest, Evidence-Backed Output** | PASS | PASS | `StandupSynthesisDraft` enforces the exact 4-block structure and `evidence_category` / `inferred` metadata across all providers (`FR-006`, ADR-002). |
| **IV. Local AI Sessions as Core, Everything Else Optional** | PASS | PASS | No optional integration required; provider detection cleanly degrades when local CLIs or Ollama are absent (`FR-003`). |
| **V. Windows-First, Install in Under 5 Minutes** | PASS | PASS | Adds only 1 lightweight dependency (`keyring>=25.0`), uses stdlib `urllib.request` for HTTP, resolves Windows `.exe`/`.cmd` shims with `shutil.which`, avoids `shell=True`, and cleans up process trees with `taskkill /F /T /PID` (`FR-011`). |
| **VI. Spec-First, AI-Generated Code** | PASS | PASS | Follows Spec Kit workflow (`specify` → `clarify` → `plan`), adheres strictly to ADR-002 and ADR-004. |
| **VII. Tested with Synthetic Data Only** | PASS | PASS | All tests use synthetic payloads (including prompt-injection and secret-leak fixtures), mocked CLI processes, mocked HTTP responses, and `InMemoryCredentialStore`. |

No Constitution violations exist.

## Project Structure

### Documentation (this feature)

```text
specs/004-llm-provider-adapters/
├── plan.md                             # This file (/speckit-plan output)
├── research.md                         # Phase 0 research & technical decisions
├── data-model.md                       # Phase 1 entity & state definitions
├── quickstart.md                       # Phase 1 runnable validation guide
├── contracts/
│   └── llm-provider-api.md             # Phase 1 protocol & JSON schema contract
└── checklists/
    └── requirements.md                 # Spec quality checklist
```

### Source Code (repository root)

```text
pyproject.toml                          # Add keyring>=25.0 runtime dependency
src/standup_ai/
├── __init__.py                         # Re-export public providers API
├── config.py                           # Add load/save_provider_config (rejecting raw secrets)
├── ingestion/
│   └── scanner.py                      # Add self-exclusion filter for internal synthesis sessions
└── providers/
    ├── __init__.py                     # Public exports (create_provider, detect_local_providers, models)
    ├── constants.py                    # INTERNAL_SYNTHESIS_MARKER, INTERNAL_SYNTHESIS_CWD_NAME, BUDGET_SECONDS
    ├── models.py                       # Enums, ProviderConfig, SynthesisRequest/Response, Draft, ProviderError
    ├── contract.py                     # LLMProvider protocol, CredentialStore protocol
    ├── credentials.py                  # OsKeyringCredentialStore, InMemoryCredentialStore
    ├── guardrails.py                   # Privacy boundary gate, **** residual masking, prompt builder, JSON validator, error sanitizer
    ├── subprocess_runner.py            # Windows-first safe subprocess execution + process-tree timeout cleanup
    ├── agent_cli.py                    # CopilotCliProvider & ClaudeCliProvider (tools disabled, self-exclusion)
    ├── direct_api.py                   # OpenAiCompatibleProvider (OpenAI/GitHub Models/custom) & AnthropicProvider
    ├── ollama.py                       # OllamaProvider (strict loopback validation, /api/tags, /api/chat)
    ├── detection.py                    # detect_local_providers() & first-run recommendation logic
    └── factory.py                      # create_provider() registry/factory

tests/
├── unit/
│   ├── test_provider_models.py         # Config validation, loopback enforcement, budget telemetry
│   ├── test_provider_guardrails.py     # Privacy gate, **** masking, untrusted prompt framing, fail-fast JSON validation
│   ├── test_credentials.py             # OS keyring wrapper, unavailable keyring failure, no plain-text config persistence
│   ├── test_provider_detection.py      # 0/1/2+ CLI detection, explicit-choice rule, Ollama fallback
│   ├── test_agent_cli_providers.py     # Copilot & Claude flags, tools disabled, Windows shims, timeout cleanup, self-exclusion
│   ├── test_direct_api_providers.py    # OpenAI, Anthropic, GitHub Models, 401/429/timeout, secret-free errors
│   └── test_ollama_provider.py         # Loopback check, /api/tags, /api/chat, unreachable/missing-model errors
└── integration/
    └── test_provider_contract_conformance.py  # Shared contract suite across all 3 categories + scan_sessions self-exclusion
```

**Structure Decision**: Single-project layout under existing `src/standup_ai/` package (`src/standup_ai/providers/`), mirroring `src/standup_ai/privacy/` and `src/standup_ai/signals/`. Only minimal, surgical integration touches `src/standup_ai/ingestion/scanner.py` (self-exclusion filter), `src/standup_ai/config.py` (non-secret provider config persistence), `src/standup_ai/__init__.py` (re-exports), and `pyproject.toml` (`keyring>=25.0`).

## Complexity Tracking

No Constitution violations to justify.
