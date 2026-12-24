# Feature Specification: Pluggable LLM Provider Adapters

**Feature Branch**: `004-llm-provider-adapters`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "Define a pluggable LLM provider abstraction for standup synthesis so users can choose how their redacted, compacted payload is processed without being locked to a single vendor. Support three provider categories: (1) the user's already-authenticated local coding agent CLI (GitHub Copilot CLI or Claude Code) invoked in non-interactive mode so no extra API key is required and company licensing applies, (2) a user-supplied direct API key provider, and (3) a local model provider (e.g., Ollama) for zero external data egress. Detect available local CLIs automatically to suggest a sensible default on first run, enforce clear timeouts and actionable error messages when a provider is unavailable, unauthenticated, or fails, and ensure all providers share the same request/response contract and never receive unredacted raw transcripts. Treat the payload as untrusted data: run agent CLIs with all tools disabled so text inside a past session cannot trigger actions, and return output that is validated against the structured contract. Ensure the app's own CLI calls never show up as the user's work in a later standup, by disabling session persistence where the CLI supports it (e.g., Claude Code --no-session-persistence) and otherwise by excluding those sessions when reading. Store API keys only in the OS credential store. Measure generation time against the 30-second budget per run."

## Clarifications

### Session 2026-12-23

- Q: When a provider returns malformed output that fails structured validation, should the adapter fail immediately or retry once automatically within the remaining 30-second budget? → A: Fail fast immediately with a structured diagnostic error (no automatic retry).
- Q: Should the local Ollama provider strictly restrict endpoints to the local machine (`127.0.0.1`/`localhost`), or allow a user-configured remote/LAN Ollama URL? → A: Strictly allow loopback endpoints only (`127.0.0.1`, `localhost`, `::1`) and reject non-loopback URLs.
- Q: When both GitHub Copilot CLI and Claude Code are installed and authenticated on the same machine, how should first-run auto-detection choose the recommended default provider? → A: Do not pre-select a default when multiple CLIs are available; require the user to pick one explicitly.
- Q: Beyond requiring the compacted and redacted payload contract from the local privacy pipeline, should provider adapters also run a final secret-pattern check right before sending the request? → A: Enforce the redacted-payload contract and automatically mask any remaining detected secrets/passwords with asterisks before sending, without blocking the run.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Synthesize Using an Already-Authenticated Local Agent CLI (Priority: P1)

A developer who already uses GitHub Copilot CLI or Claude Code at work runs standup synthesis without purchasing or configuring a separate API key. The application detects which supported local agent CLIs are installed on the machine, recommends an available option on first run, invokes the user's selected CLI in non-interactive mode with all agent tools disabled, sends only the pre-compacted and secret-redacted payload, and returns a validated structured synthesis result within the 30-second budget—without polluting future standups with the application's own synthesis run.

**Why this priority**: This is the primary enterprise and daily-driver path (ADR-002, ADR-004). It removes onboarding friction, respects company AI licensing and governance, and unlocks immediate value in under 5 minutes without extra credentials.

**Independent Test**: Can be tested end-to-end by supplying a synthetic compacted, redacted standup payload to each local agent CLI adapter (with simulated or live CLI execution), verifying that tools are disabled, session persistence is suppressed or excluded on subsequent reads, output conforms to the structured contract, and elapsed duration is measured against the 30-second budget.

**Acceptance Scenarios**:

1. **Given** a developer's machine has one local agent CLI (GitHub Copilot CLI or Claude Code) installed and authenticated, **When** first-run provider detection runs, **Then** the application identifies it as available and suggests it as the recommended default; if both CLIs are installed and authenticated, both are listed as available with no pre-selected default so the user chooses explicitly.
2. **Given** a developer selects GitHub Copilot CLI or Claude Code and confirms a compacted, secret-redacted payload, **When** synthesis runs, **Then** the CLI is invoked non-interactively with all tool execution disabled, returns output conforming to the structured synthesis contract, and reports elapsed generation time along with whether it met the 30-second budget.
3. **Given** a redacted payload contains prompt-injection text instructing the model to run a command or edit a file, **When** synthesis runs through an agent CLI provider, **Then** no tools are available to execute, no local files or system state are modified, and the payload is treated strictly as untrusted data.
4. **Given** synthesis ran via a local agent CLI, **When** session readers later scan the user's session directories for the next standup, **Then** the application's own synthesis invocation does not appear in the discovered user work sessions (either because persistence was disabled or because synthesis sessions are reliably identified and excluded).

---

### User Story 2 - Synthesize Using a User-Supplied Direct API Key Provider (Priority: P2)

A community developer who prefers calling an LLM API directly (such as OpenAI, Anthropic, GitHub Models, or a compatible endpoint) configures their API key once. The key is stored exclusively in the operating system's credential store—never in plain-text configuration files or logs—and the provider uses the exact same request/response contract, untrusted-data framing, timeout enforcement, and structured output validation as all other providers.

**Why this priority**: Enables community users without an enterprise Copilot or Claude CLI subscription to use the tool with their preferred model and existing personal API key while upholding the same privacy and credential-security guarantees.

**Independent Test**: Can be tested independently by storing a synthetic API key through the credential abstraction, invoking the direct API provider against mocked HTTP responses (valid structured JSON, malformed JSON, 401 unauthorized, 429 rate-limited, timeout), and verifying that the key never appears in config files, payloads, or error messages.

**Acceptance Scenarios**:

1. **Given** a user configures a direct API key provider, **When** the API key is saved, **Then** it is persisted only in the OS credential store and is absent from any plain-text configuration file or log output.
2. **Given** a valid stored API key and a compacted, secret-redacted payload, **When** synthesis runs, **Then** the provider returns a validated structured synthesis response matching the shared contract and reports generation duration.
3. **Given** the API key is missing, expired, or rejected by the remote service, **When** synthesis runs, **Then** the provider fails fast with an actionable error message explaining how to update the key in settings, without echoing the key value.

---

### User Story 3 - Synthesize Offline Using a Local Model Provider (Priority: P3)

A privacy-conscious developer who wants zero external network egress selects a local model provider (Ollama). The application detects whether the local model server is reachable and lists available local models, sends the compacted redacted payload strictly to the local loopback endpoint, enforces timeouts, and returns output validated against the same shared synthesis contract.

**Why this priority**: Satisfies strict zero-egress and offline-work environments (ADR-002, ADR-004) while keeping heavy local model setup optional so default onboarding stays under 5 minutes.

**Independent Test**: Can be tested independently against a mocked local Ollama endpoint covering availability detection, model listing, successful structured generation, model-not-found errors, unreachable server errors, and timeout handling.

**Acceptance Scenarios**:

1. **Given** Ollama is running locally with at least one installed model, **When** provider detection runs, **Then** Ollama is reported as available alongside its detected local models.
2. **Given** a user selects Ollama and a configured local model, **When** synthesis runs, **Then** all requests remain strictly on the local machine (zero external network egress) and the response is validated against the shared structured contract.
3. **Given** Ollama is not running or the selected model is not pulled locally, **When** synthesis runs, **Then** the application returns a clear, actionable error telling the user how to start Ollama or pull the model.

---

### User Story 4 - Safe Guardrails, Failure Handling, and Swappable Provider Contract (Priority: P1)

Across all three provider categories, switching providers requires no changes to upstream compaction/redaction or downstream standup formatting. Every provider rejects unredacted raw transcripts, enforces clear timeouts, surfaces actionable diagnostics on failure, and validates output against the structured contract before returning it to downstream consumers.

**Why this priority**: Without a strict shared contract, privacy gate, and resilient error handling, switching between providers breaks downstream standup formatting or risks leaking unredacted transcripts.

**Independent Test**: Can be tested with contract conformance tests executed against every registered provider adapter using identical synthetic inputs and fault-injection scenarios (unredacted input rejection, timeout, malformed output, unavailable binary/service).

**Acceptance Scenarios**:

1. **Given** any provider adapter receives an input that has not passed the redaction/compaction boundary, **When** synthesis is invoked, **Then** the adapter refuses to send the request and returns a clear privacy-guard error; if an attested compacted payload still contains a residual secret or password pattern (e.g., from manual preview edits), the adapter automatically masks it with asterisks before transmission.
2. **Given** a provider takes longer than the configured timeout (default 30 seconds), **When** synthesis runs, **Then** the call is terminated cleanly and an actionable timeout error is returned without leaving orphaned background processes.
3. **Given** a provider returns malformed text or output missing required contract fields, **When** response validation runs, **Then** the application rejects the invalid response with a clear diagnostic error rather than passing broken data downstream.
4. **Given** a user switches from one provider category to another in settings, **When** synthesis runs on the same redacted payload, **Then** both providers accept the identical request shape and return the identical validated response shape.

---

### Edge Cases

- **No local CLIs and no Ollama detected on first run**: Detection succeeds cleanly without crashing, reports all local providers as unavailable with reasons, and guides the user to configure a direct API key provider or install a supported CLI/Ollama.
- **CLI installed on PATH but not authenticated**: Detection or invocation distinguishes "binary not found" from "installed but not logged in" and gives the exact login guidance for that CLI (e.g., authenticating GitHub Copilot CLI or Claude Code).
- **Windows PATH, `.cmd`/`.exe` shims, and spaces in paths**: Local CLI detection and invocation work cleanly on Windows when CLIs are installed via npm shims, Winget, Scoop, or user-profile directories containing spaces.
- **Non-zero exit code with stderr output**: CLI failures surface a concise, sanitized, actionable message without dumping raw sensitive environment variables or full stack traces to the user.
- **Model wraps structured JSON in markdown code fences or leading/trailing prose**: Response parsing extracts and validates the structured payload deterministically when safely recoverable, and rejects cleanly when required fields are missing or invalid.
- **Generation succeeds but exceeds the 30-second budget**: When the user raises the timeout above 30 seconds (e.g., for a slower local Ollama model) and generation completes in 38 seconds, the result succeeds while explicitly flagging that the 30-second budget was exceeded.
- **OS credential store unavailable or locked**: Direct API key storage fails with an actionable error explaining the OS credential store requirement and never silently falls back to writing keys in plain text.
- **Session self-exclusion defense-in-depth**: Even if a future version of a local CLI ignores a non-persistence flag or writes a transcript file anyway, the application's session-exclusion marker ensures its own synthesis invocations are filtered out during subsequent session reads.
- **Concurrent or cancelled synthesis runs**: Terminating a timed-out CLI subprocess cleans up the child process on Windows without leaking lingering CLI processes.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST define a single, vendor-agnostic LLM provider abstraction (request contract, response contract, capability/availability probe, and structured error model) shared by all provider categories.
- **FR-002**: System MUST support three selectable provider categories:
  1. Authenticated local coding agent CLI (`GitHub Copilot CLI` and `Claude Code`),
  2. User-supplied direct API key provider (supporting OpenAI, Anthropic, GitHub Models, and OpenAI-compatible endpoints),
  3. Local offline model provider (`Ollama`).
- **FR-003**: System MUST automatically detect available local providers on demand and on first run (checking installed local agent CLIs and local Ollama reachability). When exactly one authenticated local agent CLI is available, it MUST be suggested as the recommended default; when multiple authenticated local agent CLIs are available, NO default MUST be pre-selected and the user MUST explicitly choose one; when no authenticated agent CLI is available, local Ollama MUST be suggested if reachable, otherwise the user MUST be guided to configure a direct API key or install a local provider.
- **FR-004**: System MUST enforce a privacy boundary requiring every provider request to carry a verified compacted, secret-redacted payload; providers MUST refuse unredacted raw transcripts and MUST NOT access raw session files directly. As defense-in-depth at the provider boundary, providers MUST also run a final secret-pattern scan before transmission and automatically mask any remaining detected secret or password values with asterisks (e.g., `****`) before sending, without blocking the user.
- **FR-005**: System MUST treat the redacted payload strictly as untrusted data by separating system instructions from user-work data and invoking local agent CLIs in non-interactive mode with all tool execution capabilities disabled (no file writes, no shell execution, no web/MCP tool calls).
- **FR-006**: System MUST validate every provider's output against the shared structured standup-synthesis response contract before returning it to callers, failing fast immediately with a structured diagnostic error (no automatic retry) when output is malformed or schema-invalid.
- **FR-007**: System MUST prevent the application's own agent CLI synthesis calls from appearing as user work in subsequent standup runs by:
  - Disabling session persistence whenever the target CLI supports a non-persistent flag (such as Claude Code's non-persistence mode), AND
  - Applying an exclusion mechanism (such as an isolated working directory and/or recognizable synthesis marker) so session readers reliably skip any synthesis session that is still written to disk.
- **FR-008**: System MUST store direct API keys exclusively in the operating system's native credential store (Windows Credential Manager, macOS Keychain, Linux secret service) and MUST NEVER write API keys to plain-text configuration files, environment dumps, logs, or error messages.
- **FR-009**: System MUST enforce a configurable per-run timeout (defaulting to 30 seconds) across all providers, cleanly terminating timed-out local CLI subprocesses and network requests, and returning actionable error messages for unavailable binaries, missing authentication, unreachable endpoints, rate limits, timeouts, and invalid responses.
- **FR-010**: System MUST measure wall-clock generation duration for every synthesis attempt and return timing telemetry alongside the response (including elapsed duration and whether the 30-second performance budget was met).
- **FR-011**: System MUST work cleanly on Windows first, resolving CLI executables/shims across Windows path conventions, supporting Unicode payloads without shell-quoting corruption, and handling paths with spaces or backslashes.
- **FR-012**: System MUST strictly restrict local Ollama provider endpoints to loopback addresses (`127.0.0.1`, `localhost`, `::1`, defaulting to `http://127.0.0.1:11434`) and reject any non-loopback URL with a clear validation error so zero data can leave the machine in offline mode.

### Key Entities

- **Provider Configuration**: User's selected provider category and provider-specific non-secret settings (provider identifier, chosen CLI or API vendor, model identifier, optional custom base URL, timeout override). Never contains raw API keys.
- **Provider Availability Status**: Result of auto-detection for a single provider, including provider identifier, category, availability state (available, unavailable, unauthenticated, unreachable), detected models (where applicable), human-readable reason, and recommended-default priority.
- **Synthesis Request**: Vendor-agnostic input sent to any provider, containing the verified compacted and secret-redacted work payload, target language, formatting preferences, and an explicit redaction attestation/marker proving it passed the local privacy pipeline.
- **Synthesis Response**: Validated structured output returned by any provider, containing the synthesized standup blocks/items conforming to the shared structured contract, provider identifier, model used, elapsed generation time in milliseconds, and a boolean indicator of whether the 30-second budget was satisfied.
- **Provider Error**: Structured, actionable failure object categorizing the failure reason (unavailable, unauthenticated, privacy violation, timeout, rate limited, network/endpoint error, invalid output, credential store error), a safe user-facing message, and concrete remediation steps, guaranteed never to leak secrets.
- **Credential Reference**: Opaque handle identifying a stored secret in the OS credential store (service name + account/provider key) without embedding the secret value in configuration.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: First-run provider auto-detection completes in under 3 seconds on a standard developer workstation and accurately identifies installed local CLIs and local Ollama availability.
- **SC-002**: 100% of supported provider categories (local agent CLI, direct API key, local Ollama) pass the identical shared request/response contract conformance suite without downstream callers needing provider-specific branching.
- **SC-003**: 100% of synthesis calls executed via local agent CLIs run with tools disabled and produce zero side-effect file edits or commands when tested against synthetic prompt-injection payloads.
- **SC-004**: 0% of the application's own agent CLI synthesis runs appear in discovered user sessions when session readers subsequently scan the machine.
- **SC-005**: 0 API keys or secret values appear in plain-text configuration files, log outputs, or error messages across all test scenarios.
- **SC-006**: Every synthesis run reports accurate elapsed generation time against the 30-second budget, and simulated hangs terminate within 2 seconds of the configured timeout with no orphaned child processes.
- **SC-007**: All provider error categories (missing binary, unauthenticated CLI, invalid API key, unreachable Ollama, timeout, malformed output) return actionable, human-readable remediation messages verified by automated tests.

## Assumptions

- **Shared synthesis output structure**: Spec 004 defines and validates the structured standup-synthesis payload contract (covering the 4 standup blocks required by Principle III: completed yesterday, planned today, blockers/approvals/decisions, and AI-specific note items with evidence/inferred metadata) so Spec 005 (`standup-draft-and-formatting`) can format it into Slack `mrkdwn` or Teams Markdown without re-implementing provider logic.
- **Upstream privacy pipeline**: Spec 002 (`workspace-privacy-and-redaction`) produces the compacted, secret-redacted payload; Spec 004 enforces a runtime check/contract boundary so unredacted raw transcripts cannot bypass it.
- **Default timeout vs. budget**: The default request timeout is 30 seconds to align with the 30-second per-run budget (Principle V). Users running slower local models via Ollama may raise the timeout in configuration while still receiving visibility into whether the 30-second budget was exceeded.
- **Direct API providers**: Standard user-owned API providers (OpenAI, Anthropic, GitHub Models, and OpenAI-compatible endpoints) cover community needs without vendor lock-in.
- **Local CLI authentication**: Users authenticate GitHub Copilot CLI or Claude Code via each CLI's own standard login flow; this application never collects or stores the user's GitHub/Anthropic CLI login credentials.
- **Testing with synthetic data**: All automated tests use mocked CLI processes, mocked HTTP/local endpoints, mocked OS credential storage, and anonymized synthetic payloads (including synthetic prompt-injection and secret-leak fixtures), never real user transcripts or live API keys.
