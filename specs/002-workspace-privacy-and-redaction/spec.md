# Feature Specification: Workspace Privacy, Local Compaction, and Secret Redaction

**Feature Branch**: `002-workspace-privacy-and-redaction`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Enforce local-first privacy controls over discovered AI coding sessions before any summarization or external call. Discover distinct workspace paths (cwd) from local sessions and filter sessions using a user-configured workspace allowlist by default (personal folders outside the allowlist and sessions with missing/unknown workspace paths are excluded by default) plus a subfolder denylist to exclude specific paths inside an allowed root. Return a clear summary of omitted sessions and excluded workspace paths so the user can review what was skipped and easily add missed work paths to the allowlist. Persist settings in the user's local application config directory (%APPDATA%\standup-from-ai-sessions\ on Windows, XDG config on macOS/Linux) without ever storing secrets in plain-text config. Perform local pre-filtering and compaction of raw session transcripts to strip bulky tool outputs and noise while preserving user prompts, key assistant decisions, file edits, and timestamps. Automatically detect and redact common secret patterns (API keys, bearer tokens, passwords, private keys, connection strings) locally before any LLM payload is built, and produce an inspectable redacted summary showing what was excluded or redacted."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Workspace Discovery and Allowlist/Denylist Filtering (Priority: P1)

A developer whose machine holds both work repositories and personal projects runs the standup tool. Before reading or summarizing any full session transcript, the system discovers distinct workspace paths present in local sessions and filters sessions strictly against the user's configured workspace allowlist and subfolder denylist. Sessions outside the allowlist, sessions inside a denied subfolder of an allowed root, and sessions with missing or unknown workspace paths are excluded by default, and the user receives a clear summary of what was omitted so they can add any missed work folder to their allowlist.

**Why this priority**: Enforcing the "Private by default" boundary (Constitution Principle I) is the foundational security guarantee. No personal project or unapproved folder may ever enter the summarization pipeline.

**Independent Test**: Can be fully tested against synthetic session directories containing work folders, personal folders, a denied subfolder inside an allowed work root, and a session without a workspace path, verifying that only allowed non-denied sessions are admitted, excluded transcripts are not opened for full parsing, and the omission summary lists all excluded workspace paths and counts by reason.

**Acceptance Scenarios**:

1. **Given** a user has configured an allowlist containing `C:\workspace\work` and a denylist containing `C:\workspace\work\secret-poc`, **When** local sessions span `C:\workspace\work\api`, `C:\workspace\work\secret-poc\notes`, `C:\Users\dev\personal-blog`, and one session with no workspace path, **Then** only sessions under `C:\workspace\work\api` are included; the other three categories are excluded without opening their full transcripts, and the omission summary reports each excluded count by reason and lists the distinct excluded workspace paths.
2. **Given** a user has an empty allowlist (first run or unconfigured state), **When** the privacy filter runs, **Then** zero sessions are included (fail-closed) and the system returns all distinct discovered workspace paths from local session metadata so the user can review and approve work folders.
3. **Given** workspace paths with varying Windows casing, trailing slashes, or separator styles (e.g., `c:/Workspace/Work/` vs `C:\workspace\work\repo`), **When** allowlist and denylist matching runs, **Then** matching normalizes paths consistently for the host platform and does not falsely match sibling prefixes (e.g., `C:\workspace\work` does not match `C:\workspace\work-personal`).

---

### User Story 2 - Local Application Settings Persistence (Priority: P1)

A developer configures their allowed workspace roots, denied subfolders, and privacy preferences once and expects those settings to persist across runs in the standard local application configuration directory for their operating system, without ever storing credentials or secrets in plain-text configuration files.

**Why this priority**: Privacy rules are only practical if allowlist and denylist choices persist reliably across daily runs and fail safely if the configuration file is missing or corrupted.

**Independent Test**: Can be fully tested using a temporary configuration directory override to save, reload, update, and recover from missing or malformed configuration files, while verifying that secret-bearing fields are rejected from plain-text persistence.

**Acceptance Scenarios**:

1. **Given** a Windows environment with `%APPDATA%` set (or macOS/Linux with XDG config paths), **When** settings are saved without a custom path override, **Then** they are persisted under `%APPDATA%\standup-from-ai-sessions\` on Windows (or `$XDG_CONFIG_HOME/standup-from-ai-sessions/` / `~/.config/standup-from-ai-sessions/` on macOS/Linux) and reloaded identically on the next run.
2. **Given** the configuration file does not exist yet, **When** settings are loaded, **Then** the system returns safe privacy-first defaults (empty allowlist, empty denylist) without error.
3. **Given** the configuration file is corrupted or contains invalid syntax, **When** settings are loaded, **Then** the system falls back to safe privacy-first defaults (empty allowlist, fail-closed) and emits a structured warning instead of crashing or allowing all workspaces.
4. **Given** an attempt to persist configuration data containing secret fields or credential values, **When** settings are validated for storage, **Then** the system rejects or strips secret data so no credentials are written to plain-text configuration files.

---

### User Story 3 - Local Secret Detection and Redaction (Priority: P1)

Before any session data is assembled into a preview or LLM payload, the system automatically scans all retained text fields (user prompts, assistant messages, summaries, tool arguments/outputs, and metadata) locally for common secret patterns and replaces each detected secret with a typed redaction placeholder, while recording an inspectable redaction report without exposing the original secret values.

**Why this priority**: Developer AI sessions frequently contain accidental API keys, bearer tokens, passwords, connection strings, or private keys. Redacting them locally before any external call is non-negotiable under Constitution Principle I and ADR-004.

**Independent Test**: Can be fully tested using synthetic secret-leak fixtures containing API keys, bearer tokens, JWTs, passwords, PEM private keys, and connection strings alongside normal code and paths, verifying 100% of synthetic secrets are replaced by typed placeholders, normal engineering text remains readable, and the redaction summary counts each category without echoing any raw secret value.

**Acceptance Scenarios**:

1. **Given** compacted session text containing synthetic secrets (provider API keys, GitHub tokens, AWS keys, HTTP `Bearer` tokens, JWTs, `password=`/`token=` assignments, database connection strings with credentials, and PEM private key blocks), **When** local redaction runs, **Then** every secret is replaced with a clear typed placeholder (e.g., `[REDACTED:API_KEY]`, `[REDACTED:BEARER_TOKEN]`, `[REDACTED:PRIVATE_KEY]`, `[REDACTED:CONNECTION_STRING]`, `[REDACTED:PASSWORD]`), and zero raw secret substrings remain in the output payload or redaction summary.
2. **Given** session text containing normal technical content (file paths, commit SHAs, ticket IDs like `PROJ-123`, public URLs without credentials, and standard error messages), **When** local redaction runs, **Then** non-secret technical context is preserved intact without breaking readability.
3. **Given** redaction has processed one or more sessions, **When** the inspectable privacy summary is returned, **Then** it lists total redactions, counts grouped by secret category, and per-session redaction counts so the user can audit what was scrubbed before approving the payload.

---

### User Story 4 - Local Transcript Pre-Filtering and Compaction (Priority: P2)

Raw AI coding session transcripts often contain large command dumps, repetitive tool outputs, and low-signal internal events that bloat payloads and risk leaking noise. The system locally filters and compacts each allowed session into a concise, structured payload that strips bulky tool outputs and noise while preserving user prompts, key assistant decisions, file edits, tool outcomes, and UTC event timestamps.

**Why this priority**: Compaction both reduces privacy surface area (by dropping raw command dumps) and keeps downstream LLM prompts fast, focused, and well within token and latency budgets (under 30 seconds end-to-end).

**Independent Test**: Can be fully tested using synthetic multi-event sessions containing large tool output dumps, boilerplate internal events, user prompts, assistant conclusions, and file-editing tool calls, verifying that compacted output preserves prompts, decisions, file edits, and timestamps while capping bulky outputs and reducing payload size substantially.

**Acceptance Scenarios**:

1. **Given** an allowed session with 50 KB of raw command/test output inside tool results alongside user prompts, assistant decisions, and file-editing tool calls, **When** local compaction runs, **Then** bulky tool results are stripped or truncated to a concise bounded summary, low-signal noise events are dropped, and user prompts, assistant decisions, tool names, edited file paths, and UTC timestamps are preserved.
2. **Given** a very long session with many events, **When** local compaction runs with a configured character budget, **Then** the compacted session respects the per-session size cap while prioritizing user prompts, file edits, and the most recent assistant decisions, and records in the summary that compaction/truncation occurred.
3. **Given** compaction and redaction run in sequence, **When** a secret appears inside a retained user prompt, assistant response, summary, or tool snippet, **Then** redaction is guaranteed to run on every field present in the final inspectable payload before it is returned.

---

### Edge Cases

- **Sibling path prefix collision**: An allowlist entry `C:\work\app` MUST NOT match `C:\work\app-private` or `C:\work\app2`.
- **Denylist precedence over allowlist**: When a path matches both an allowlist root and a denylist entry (including exact match or nested subfolder), the denylist MUST win and exclude the session.
- **Relative, redundant, or symlink-like path forms**: Paths containing `..`, `.`, mixed `/` and `\`, or trailing slashes MUST be normalized before prefix comparison so traversal cannot bypass the allowlist or denylist.
- **Nested allowlist/denylist entries**: Overlapping allowlist roots (e.g., `C:\work` and `C:\work\sub`) MUST deduplicate cleanly without duplicating sessions in the output.
- **Missing or unknown workspace path**: Sessions whose workspace path cannot be resolved MUST be excluded by default and reported under a dedicated omission reason (`missing_workspace_path`) rather than silently dropped.
- **Multi-line secrets**: Multi-line PEM private keys (`-----BEGIN ... PRIVATE KEY-----` through `-----END ... PRIVATE KEY-----`) MUST be redacted in full, including header, body, and footer.
- **Secrets across fields**: Secrets embedded inside session summaries, file path query strings, or tool arguments/results MUST be scrubbed just like message text, and redacted values MUST NEVER appear in logs, warnings, or summary reports.
- **Empty or all-excluded scan**: When no sessions survive filtering (e.g., empty allowlist or all sessions denied), the pipeline MUST still return a valid, structured privacy report with zero compacted sessions and the full omission summary.
- **Corrupted or unreadable config file**: Invalid syntax, wrong schema types, or unreadable permissions MUST fall back to fail-closed defaults (empty allowlist) and emit a structured warning.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST discover distinct normalized workspace paths (`cwd`) from available local session sources without loading or exposing full transcript contents of unapproved sessions.
- **FR-002**: System MUST filter sessions using a user-configured workspace allowlist by default, excluding any session whose workspace path is not equal to or a descendant of an allowed root.
- **FR-003**: System MUST support a workspace denylist that excludes any session whose workspace path matches or descends from a denied path, even when that path resides inside an allowed root.
- **FR-004**: System MUST exclude sessions with missing or unknown workspace paths by default.
- **FR-005**: System MUST enforce allowlist and denylist checks before full transcript parsing so excluded sessions are never opened for full content extraction.
- **FR-006**: System MUST normalize workspace paths cross-platform before comparison (resolving redundant segments, trailing separators, separator style, and case-insensitive matching on Windows) and MUST match on path-segment boundaries to prevent sibling-prefix collisions.
- **FR-007**: System MUST return a structured omission summary listing counts of excluded sessions by reason (outside allowlist, matched denylist, missing workspace path) and the distinct excluded workspace paths so users can review skipped folders and add missed work roots to the allowlist.
- **FR-008**: System MUST persist workspace privacy settings (allowlist, denylist, and compaction/redaction preferences) in the user's local application configuration directory (`%APPDATA%\standup-from-ai-sessions\` on Windows; `$XDG_CONFIG_HOME/standup-from-ai-sessions/` or `~/.config/standup-from-ai-sessions/` on macOS/Linux), supporting a configurable override path for testing.
- **FR-009**: System MUST default to an empty allowlist (fail-closed) when no configuration file exists or when the configuration file is malformed or unreadable, emitting a structured warning on corruption.
- **FR-010**: System MUST NEVER write credentials, API keys, or secrets to the plain-text configuration file, and MUST validate settings on load and save to prevent accidental secret persistence.
- **FR-011**: System MUST locally pre-filter and compact allowed session transcripts by dropping low-signal noise events and stripping or bounding bulky tool outputs while preserving user prompts, key assistant responses/decisions, tool names, edited file paths, and UTC timestamps.
- **FR-012**: System MUST enforce configurable or sensible default size bounds per tool output and per compacted session, recording whether truncation occurred in the inspectable summary.
- **FR-013**: System MUST locally detect and redact common secret patterns across all retained fields of compacted sessions before any payload is exposed for preview or LLM submission, covering at minimum:
  - Provider and service API keys/tokens (e.g., GitHub, OpenAI, Anthropic, AWS access keys, Slack, Google/generic high-signal key prefixes)
  - Authorization headers and bearer tokens (`Bearer ...`, `Basic ...`)
  - JSON Web Tokens (JWTs)
  - Key-value credential assignments (`password`, `passwd`, `secret`, `api_key`, `access_token`, `client_secret`, etc.)
  - Multi-line private key blocks (`-----BEGIN ... PRIVATE KEY-----`)
  - Database and service connection strings containing embedded credentials (e.g., `protocol://user:pass@host`)
- **FR-014**: System MUST replace each detected secret with a typed, non-sensitive placeholder indicating the secret category (e.g., `[REDACTED:API_KEY]`, `[REDACTED:PRIVATE_KEY]`) and MUST NEVER include raw secret values in the compacted payload, warnings, or privacy report.
- **FR-015**: System MUST produce an inspectable redacted payload and privacy summary containing: included compacted sessions, omission counts and excluded workspace paths, redaction counts (total, by category, and per session), and compaction statistics (original vs. compacted event/character counts).

### Key Entities

- **PrivacySettings**: User-configured local privacy policy persisted in the application config directory; includes `workspace_allowlist`, `workspace_denylist`, and compaction limits (maximum tool output length, maximum session character budget), with strict validation excluding credential fields.
- **WorkspaceDiscoveryResult**: Inventory of distinct normalized workspace paths discovered across local session metadata, along with session counts per workspace and whether each workspace is currently allowed, denied, or unapproved.
- **OmissionSummary**: Structured report of sessions excluded by the privacy gate, containing counts by omission reason (`outside_allowlist`, `matched_denylist`, `missing_workspace_path`) and the sorted list of distinct excluded workspace paths.
- **CompactedSession**: Local, size-bounded representation of an allowed session after noise removal, tool-output compaction, and secret redaction; retains session metadata (`session_id`, `agent`, `workspace_path`, `summary`), compacted timeline items (user prompts, assistant decisions, tool outcomes, UTC timestamps), aggregated edited file paths, and per-session compaction/redaction stats.
- **RedactionSummary**: Inspectable audit record of all local secret redactions performed across the run, including total redactions, counts grouped by secret category, and per-session redaction counts—never containing raw secret text.
- **PrivacyPipelineResult**: Top-level inspectable output handed to downstream stages (deterministic signal correlation, UI preview, and LLM synthesis); bundles the `CompactedSession` list, `OmissionSummary`, `RedactionSummary`, compaction stats, and any structured warnings.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of synthetic test sessions outside the configured allowlist, inside a denied subfolder, or missing a workspace path are excluded by default, with zero excluded transcripts opened for full parsing.
- **SC-002**: 100% of synthetic secrets across all supported secret categories (API keys, bearer tokens, JWTs, passwords, private keys, connection strings) in the synthetic secret-leak test suite are redacted from every field of the output payload and privacy summary, with zero raw secret substrings remaining.
- **SC-003**: 0% false-positive redaction on standard non-secret engineering fixtures (Windows/POSIX file paths, git commit SHAs, Jira-style ticket keys, public HTTPS URLs without credentials, and typical standup prose).
- **SC-004**: Local compaction reduces payload size by at least 70% on synthetic sessions containing bulky (50 KB+) raw tool outputs while retaining 100% of user prompts, file-edit target paths, and UTC timestamps.
- **SC-005**: End-to-end privacy filtering, compaction, and secret redaction over 100 synthetic sessions completes in under 2 seconds on a standard developer laptop, preserving ample headroom within the 30-second V1 end-to-end target.
- **SC-006**: Settings persistence works cleanly on Windows (`%APPDATA%\standup-from-ai-sessions\`) and POSIX XDG paths, recovering fail-closed with a visible warning on missing or corrupted config files.

## Assumptions

- **Integration with Spec 001**: This feature consumes the normalized session models, time-window filtering, workspace pre-filtering hook (`workspace_filter`), and structured warnings introduced in `001-session-readers-and-time-window`.
- **No external calls or UI rendering in this spec**: Spec 002 builds the local privacy, settings, compaction, and redaction engine and its inspectable data structures; interactive UI checkboxes, onboarding flows, and payload preview rendering are delivered in `006-local-web-ui`.
- **No credential storage in this spec**: Plain-text config strictly forbids storing secrets; OS credential store integration for optional integrations and direct LLM API keys is introduced in `004-llm-provider-adapters` and reused in `009`–`011`.
- **Deterministic pattern-based redaction**: Secret detection uses deterministic local rules and pattern matching (no external DLP service or LLM-based redaction) so redaction is fast, offline, reproducible, and auditable.
- **Cross-platform path semantics**: On Windows, workspace path comparisons are case-insensitive and normalize `/` and `\`; on POSIX systems, path comparisons preserve filesystem case sensitivity while still normalizing separators and relative segments.
