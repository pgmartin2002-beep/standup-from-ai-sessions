# Quickstart Validation Guide: Pluggable LLM Provider Adapters (`004-llm-provider-adapters`)

**Spec**: [spec.md](./spec.md) | **Data Model**: [data-model.md](./data-model.md) | **Contracts**: [contracts/llm-provider-api.md](./contracts/llm-provider-api.md)

## Prerequisites

- Python 3.11+ on Windows (or macOS/Linux)
- Repository installed in editable mode with dev dependencies:
  ```powershell
  pip install -e ".[dev]"
  ```

## Automated Validation Scenarios

1. **Run the full Spec 004 unit, contract, and integration test suite** (uses mocked CLIs, mocked HTTP endpoints, in-memory credential store, and synthetic payloads only—no live API keys or real transcripts):
   ```powershell
   pytest tests/unit/test_provider_models.py tests/unit/test_provider_guardrails.py tests/unit/test_provider_detection.py tests/unit/test_agent_cli_providers.py tests/unit/test_direct_api_providers.py tests/unit/test_ollama_provider.py tests/unit/test_credentials.py tests/integration/test_provider_contract_conformance.py
   ```
   - **Expected**: All tests pass, verifying:
     - Shared contract conformance across all 3 provider categories (`SC-002`).
     - Prompt-injection payload causes zero tool calls / zero file mutations (`SC-003`).
     - App synthesis sessions are excluded by `scan_sessions` (`SC-004`).
     - Zero API keys or secret values appear in config, logs, or `ProviderError` messages, and residual passwords/secrets in attested payloads are masked with `****` (`SC-005`, `FR-004`).
     - Timeout enforcement terminates child processes within 2 seconds and reports `elapsed_ms` / `within_budget` accurately (`SC-006`).
     - Fail-fast `INVALID_OUTPUT` with zero automatic retries on malformed responses (`FR-006`).
     - Strict loopback enforcement rejecting non-loopback Ollama URLs (`FR-012`).
     - First-run detection recommends single CLI, leaves recommendation unset when ≥2 CLIs are available, and falls back to Ollama (`FR-003`).

2. **Run full repository regression suite** (ensures Specs 001, 002, 003 remain green, including Spec 001 self-exclusion integration):
   ```powershell
   pytest
   ```
   - **Expected**: All existing and new tests pass with zero warnings/regressions.

3. **Optional live local smoke check (Windows developer machine)**:
   ```powershell
   python -c "from standup_ai.providers import detect_local_providers; print(detect_local_providers())"
   ```
   - **Expected**: Completes in under 3 seconds (`SC-001`), lists `copilot_cli`, `claude_cli`, and `ollama` statuses accurately, and sets `requires_explicit_choice=True` if both CLIs are detected and authenticated.
