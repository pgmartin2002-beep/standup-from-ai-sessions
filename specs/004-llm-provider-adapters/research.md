# Research: Pluggable LLM Provider Adapters (`004-llm-provider-adapters`)

**Date**: 2026-12-23 | **Spec**: [spec.md](./spec.md)

## 1. Local Agent CLI Invocation (Non-Interactive, Tools Disabled, Self-Exclusion)

### Decision
Invoke local coding agent CLIs via `subprocess.Popen` (`shell=False`) with UTF-8 `stdin` prompt delivery, explicit tool-disabling flags, and dual-layer session self-exclusion:
- **GitHub Copilot CLI (`copilot`)**:
  - Command: `[copilot_bin, "-p", prompt_or_stdin_arg, "--silent", "--available-tools", "--disable-builtin-mcps", "--no-custom-instructions", "--no-ask-user", "--no-auto-update", "--no-color", "--sync-session=off"]` (plus `--model <model>` when configured).
  - Note on Windows command-line limits: When prompt length exceeds safe Windows arg length (or by default via stdin/temp prompt handling), keep invocation free of shell interpolation (`shell=False`), resolving `.exe`/`.cmd` shims with `shutil.which`.
- **Claude Code (`claude`)**:
  - Command: `[claude_bin, "-p", "--tools", "", "--no-session-persistence", "--output-format", "text"]` (plus `--model <model>` when configured), passing the prompt via UTF-8 `stdin`.
- **Dual-layer session self-exclusion (FR-007)**:
  1. Disable persistence where supported (`claude --no-session-persistence`, `copilot --sync-session=off`).
  2. Run every CLI synthesis subprocess with `cwd` set to an isolated app-owned temporary directory (`<temp>/standup-ai-synthesis`) outside any user workspace allowlist, AND prefix the system prompt with a deterministic marker (`[standup-ai-internal-synthesis]`).
  3. Extend `scan_sessions` in `src/standup_ai/ingestion/scanner.py` to skip any session whose `cwd` points to the internal synthesis directory or whose first user/system prompt contains `[standup-ai-internal-synthesis]`.

### Rationale
- Verified directly against the installed `copilot --help` binary on Windows (`--available-tools`, `--disable-builtin-mcps`, `--no-custom-instructions`, `--no-ask-user`, `--silent`, `--sync-session=off`).
- Claude Code's `-p --tools "" --no-session-persistence` disables all tool execution and suppresses disk persistence natively.
- Running in an isolated temp `cwd` + marker guarantees 0% self-pollution even if a CLI writes a session log anyway or changes flags in a future version.

### Alternatives Considered
- Running CLIs through `cmd.exe /c` (`shell=True`): Rejected due to Windows quoting corruption with Unicode/newlines and command-injection risk from untrusted payload content.
- Relying only on workspace allowlist to exclude synthesis sessions: Rejected because if a user ever ran from an allowlisted `cwd`, the synthesis session would leak into tomorrow's standup.

---

## 2. Direct API Key Providers & Local Ollama HTTP Transport

### Decision
Use Python standard library `urllib.request` (zero new HTTP runtime dependencies) with explicit per-request `timeout` and strict JSON serialization for:
- **OpenAI-compatible wire adapter** covering:
  - `openai` (default base URL `https://api.openai.com/v1`)
  - `github_models` (default base URL `https://models.inference.ai.azure.com`)
  - `openai_compatible` (user-supplied `base_url`)
  - Endpoint: `POST {base_url}/chat/completions` with `Authorization: Bearer <key>`, `response_format={"type": "json_object"}` where supported.
- **Anthropic Messages wire adapter** (`anthropic`):
  - Default base URL `https://api.anthropic.com/v1`
  - Endpoint: `POST {base_url}/messages` with `x-api-key: <key>` and `anthropic-version: 2023-06-01`.
- **Ollama local adapter** (`ollama`):
  - Default base URL `http://127.0.0.1:11434`.
  - Strict loopback validation (`FR-012`): parse URL with `urllib.parse.urlparse`, require `scheme in {"http", "https"}` and `hostname in {"127.0.0.1", "localhost", "::1"}`, rejecting any non-loopback host before opening a socket.
  - Availability & model discovery: `GET {base_url}/api/tags` (short probe timeout, e.g., 1.5s) to list installed models.
  - Synthesis: `POST {base_url}/api/chat` with `stream: false`, `format: "json"`.

### Rationale
- Keeps `pyproject.toml` lean and fast to install on Windows (<5 min setup, Principle V).
- Two wire formats (OpenAI-compatible + Anthropic) cover all major direct API key providers without vendor SDK bloat.
- Strict loopback hostname check on Ollama guarantees zero external egress even if misconfigured.

### Alternatives Considered
- Adding `httpx`, `openai`, and `anthropic` SDKs: Rejected to avoid heavy transitive dependencies and version churn when all providers only need one JSON POST endpoint and one GET probe.

---

## 3. OS Credential Storage (`FR-008`)

### Decision
Add `keyring>=25.0` as a runtime dependency and wrap it in a minimal `CredentialStore` protocol (`get_secret`, `set_secret`, `delete_secret`) under `src/standup_ai/providers/credentials.py`:
- Service name: `"standup-from-ai-sessions"`.
- Account key: `"llm-api-key:<provider_id>"` (e.g., `"llm-api-key:openai"`).
- On Windows, `keyring` natively uses Windows Credential Manager (`WinVaultKeyring`); on macOS, Keychain; on Linux, SecretService.
- If the active keyring backend is a `fail`/`null` backend or raises `KeyringError`, raise `ProviderError(code=ProviderErrorCode.CREDENTIAL_STORE_ERROR)` with actionable remediation—never fall back to plain-text files.
- Unit and integration tests inject an `InMemoryCredentialStore` implementing the same protocol so tests never touch the developer's real OS Credential Manager.

### Rationale
- Directly fulfills Constitution Principle I and `FR-008` with a well-maintained, Windows-first standard library in the Python ecosystem.
- Clean protocol boundary makes secret-handling tests 100% deterministic and offline.

### Alternatives Considered
- Calling Windows `CredWriteW`/`CredReadW` via `ctypes` directly: Rejected because `keyring` already wraps `CredWriteW`/Keychain/libsecret cleanly and is trivial to mock via protocol injection.

---

## 4. Privacy Boundary & Residual Secret Masking (`FR-004`)

### Decision
Enforce a two-stage privacy boundary inside a shared `prepare_request_payload()` helper called by every provider adapter before any CLI or network call:
1. **Contract Gate**: `SynthesisRequest.payload` MUST be an attested `RedactedPayload` (constructed from Spec 002's `CompactedSession` / `PrivacyPipelineResult` or explicitly marked `redacted=True` with compacted items—never raw `NormalizedSession` or raw JSONL transcript strings). Passing an unattested or raw transcript raises `ProviderError(code=ProviderErrorCode.PRIVACY_VIOLATION)` immediately.
2. **Residual Secret Masking (Clarification Q4)**: Run a final pass over all text fields in the serialized payload using Spec 002's secret-detection rules (`standup_ai.privacy.redactor._RULES`), automatically replacing any remaining detected secret or password values with `****` before transmission without blocking the user.
3. **Secret-Safe Error Sanitization**: Wrap all error messages (stderr, HTTP error bodies, exception text) through a sanitizer that masks any secret patterns and any configured API key value with `****` before surfacing `ProviderError`.

### Rationale
- Guarantees unredacted raw transcripts are hard-blocked while manual preview edits that accidentally include a password or token are safely masked with `****` without interrupting the user's standup flow.
- Reuses Spec 002's battle-tested regex rules rather than duplicating secret patterns.

### Alternatives Considered
- Blocking on residual secrets: Rejected per Clarification Q4 in favor of frictionless `****` masking on attested payloads while still hard-blocking unattested raw transcripts.

---

## 5. Structured Output Contract & Fail-Fast Validation (`FR-006`)

### Decision
Define a strict, versioned JSON output contract (`StandupSynthesisDraft`) shared across all providers and consumed directly by Spec 005 (`standup-draft-and-formatting`):
- Required top-level fields:
  - `completed_yesterday`: list of `DraftItem`
  - `planned_today`: list of `DraftItem`
  - `blockers_approvals_decisions`: list of `DraftItem`
  - `ai_specific_notes`: list of `AiNoteItem`
- Deterministic JSON extraction & validation:
  1. Strip optional leading/trailing whitespace and a single outer markdown code fence (````json ... ```` or ```` ... ````) if present.
  2. Parse with `json.loads`.
  3. Validate all required top-level keys, list types, item fields, and allowed `evidence_category` / `inferred` values.
  4. On any parse or schema error, **fail fast immediately** (`ProviderErrorCode.INVALID_OUTPUT`, no automatic retry per Clarification Q1).

### Rationale
- Satisfies Constitution Principle III (4-block standup structure + evidence/inferred metadata) and ADR-002 (consistent structured output across providers).
- Clean handoff to Spec 005 so formatting into Slack `mrkdwn` / Teams Markdown needs zero provider-specific logic.

---

## 6. Windows Process Termination & Timeout Budget (`FR-009`, `FR-010`, `FR-011`)

### Decision
- Default `timeout_seconds = 30.0`, performance budget constant `GENERATION_BUDGET_SECONDS = 30.0`.
- Measure wall-clock elapsed time with `time.perf_counter()` around every synthesis invocation, returning `elapsed_ms: int` and `within_budget: bool` (`elapsed_ms <= 30_000`) in `SynthesisResponse`.
- On subprocess timeout on Windows (`sys.platform == "win32"`): terminate the full process tree using `taskkill /F /T /PID <pid>` (with fallback to `proc.kill()`), then `proc.wait(timeout=2)` so no orphaned child processes (e.g., Node/shim grandchildren of `copilot.cmd` or `claude.cmd`) remain alive.
- On POSIX: start in a new process group (`start_new_session=True`) and send `SIGKILL` to the process group on timeout.

### Rationale
- On Windows, `proc.kill()` alone only kills `cmd.exe` when invoking `.cmd` shims, leaving child Node processes orphaned. `taskkill /F /T /PID` ensures clean tree termination within the 2-second grace window (`SC-006`).
