# Feature Specification: Local Web UI & CLI Launch

**Feature Branch**: `006-local-web-ui`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Provide a Windows-first local CLI command that starts a localhost-only (127.0.0.1) web application and opens it in the user's default browser for the complete human-in-the-loop standup workflow. On first run, guide the user through selecting their workspace allowlist (from discovered local session roots), denylist exclusions, time window settings (working days, timezone, holidays), and LLM provider. Before every generation, display the matched sessions with per-session checkboxes so the user can uncheck any session, show which optional sources are active or skipped, and provide an expandable inspector showing the exact compacted and redacted payload that will be sent to the LLM. After generation, display the 4-block standup in an editable view with a Slack/Teams format toggle, language selector, one-click Copy to clipboard, and clear explanatory empty states (showing searched paths, window, and allowlist with in-place fixes whenever no sessions are found). Update the local last-generated timestamp only when the user generates a draft. Protect the local server from other web pages open in the same browser: require a random per-launch token, validate the Host and Origin headers, and send no permissive CORS headers. A full run, from loading sessions to showing the draft, must complete in under 30 seconds on a realistic set of sessions."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Launch Local App & First-Run Guided Onboarding (Priority: P1)

A developer installs the tool on Windows and runs a single local CLI command from their terminal. The command starts a local-only web application bound strictly to `127.0.0.1` and opens it in their default browser with a freshly generated per-launch access token. Because this is their first run (no workspace allowlist configured yet), the web application guides them step-by-step through selecting allowed workspace folders (pre-populated from discovered local AI session roots without exposing transcript contents), optional denylist exclusions, time window preferences (working days, timezone, and holidays), and their preferred LLM provider. Completing onboarding saves their non-secret preferences locally and transitions directly into the main standup workspace.

**Why this priority**: Without a working local launch and privacy-first onboarding, a new user cannot safely configure their workspace allowlist or start the standup workflow in under 5 minutes.

**Independent Test**: Can be fully tested by launching the CLI against an empty configuration directory with synthetic local session roots, completing the onboarding wizard in the browser, and verifying that preferences are saved without secrets and the main workspace loads with only allowlisted sessions.

**Acceptance Scenarios**:

1. **Given** a fresh installation with no existing configuration, **When** the user runs the local CLI command, **Then** a local-only server starts bound exclusively to `127.0.0.1`, prints the local launch URL to the terminal, and opens the default browser to the onboarding flow.
2. **Given** the user is in the first-run onboarding flow and local AI session folders exist on disk, **When** the workspace step loads, **Then** the UI lists discovered candidate workspace roots so the user can check roots to allowlist, manually add custom paths, and optionally add denylist exclusion paths.
3. **Given** the user completes the time window settings (working days, timezone, holidays) and LLM provider selection steps, **When** they finish onboarding, **Then** their configuration is persisted locally (with no secrets written to plain-text config) and the UI transitions to the main standup preview screen.
4. **Given** the user has already completed onboarding on a previous run, **When** they launch the CLI again, **Then** the web application skips onboarding and opens directly to the main standup preview screen, while keeping a Settings control accessible to modify any preference later.

---

### User Story 2 - Pre-Generation Preview, Session Checkboxes & Payload Inspector (Priority: P1)

Before generating a standup, the user sees the active time window (defaulting to the previous working day, with quick manual overrides such as 24h, 48h, 72h, or since last generated standup), the list of matched AI sessions with per-session checkboxes, the status of each optional source (active, skipped, or warning with reason), and an expandable inspector showing the exact compacted and secret-redacted payload that will be sent to the LLM. The user can uncheck any sensitive or irrelevant session and immediately see the payload inspector update before clicking Generate.

**Why this priority**: Showing the exact redacted payload and letting the user exclude individual sessions before any LLM call is a non-negotiable privacy principle.

**Independent Test**: Can be fully tested by loading a synthetic set of sessions containing both normal work and synthetic secrets, unchecking one session, expanding the payload inspector, and verifying that the unchecked session disappears from the payload, secrets are visibly redacted, optional source statuses are shown, and no LLM call or timestamp update occurs during preview.

**Acceptance Scenarios**:

1. **Given** the user has an active workspace allowlist and matched sessions in the selected time window, **When** the main workspace loads, **Then** each matched session is displayed with a checked checkbox, its agent source, workspace path, activity timestamp/count, and brief summary, and no LLM call is made automatically.
2. **Given** matched sessions are displayed, **When** the user unchecks one or more sessions, **Then** the expandable payload inspector updates to exclude those sessions and shows the exact compacted, secret-redacted payload that will be sent to the LLM, along with a summary of any redacted secret occurrences.
3. **Given** optional sources (such as local Git) are enabled, unavailable, or encounter warnings, **When** the preview loads, **Then** the UI clearly lists each source's status (active, skipped, or warning) and the reason (for example, repository not found or unknown transcript format skipped).
4. **Given** the user changes the time window override (e.g., 24h, 48h, 72h, or since last generated standup), **When** the window changes, **Then** the matched session list, source statuses, and payload inspector refresh for the new window without modifying the stored `last_generated_at` timestamp.

---

### User Story 3 - Generate, Edit, Format Toggle & Copy 4-Block Standup (Priority: P1)

Once satisfied with the previewed payload, the user selects their desired output language and clicks Generate. The application invokes the configured LLM provider with the exact previewed payload and displays the resulting 4-block standup (Completed yesterday, Planned today, Blockers/approvals/decisions, AI-specific note) in an editable view. The user can edit any block inline, toggle instantaneously between Slack and Microsoft Teams formatting without re-calling the LLM, and click Copy to place the formatted standup on their clipboard. Only when a draft is generated does the app update the local `last_generated_at` timestamp, and it never saves the draft text to disk or posts it automatically.

**Why this priority**: Generating, editing, formatting, and copying the 4-block standup is the core end-to-end user value of the application.

**Independent Test**: Can be fully tested using a mock/stub LLM provider: clicking Generate produces the 4-block editable draft, updates `last_generated_at`, allows inline edits, switches between Slack and Teams formatting with zero additional LLM calls, and copies the edited formatted output to the clipboard.

**Acceptance Scenarios**:

1. **Given** the user has at least one checked session in the preview and clicks Generate, **When** the LLM provider returns a draft, **Then** the 4-block standup is displayed in an editable view (preserving `[inferred]` labels and evidence notes) and the local `last_generated_at` timestamp is updated.
2. **Given** a generated draft is displayed, **When** the user edits text in any block and toggles between Slack and Microsoft Teams format, **Then** the formatted preview updates instantaneously with the user's edits and zero additional LLM calls.
3. **Given** a generated and optionally edited draft is displayed, **When** the user clicks Copy, **Then** the formatted standup text is copied to the clipboard and a clear confirmation indicator is shown (with a manual fallback if browser clipboard access is restricted).
4. **Given** the user changes the output language selector and clicks Regenerate, **When** generation completes, **Then** the draft is regenerated in the newly selected language and `last_generated_at` is updated.
5. **Given** a draft has been generated and edited, **When** the user inspects local application storage on disk, **Then** only `last_generated_at` and non-secret preferences are stored; the standup draft text itself is never persisted to disk and nothing is posted to Slack or Teams.

---

### User Story 4 - Local Server Protection Against Same-Browser Attacks (Priority: P1)

While the local web application is running on `127.0.0.1`, the user may have untrusted websites open in other tabs of the same browser. The local server protects all user data and actions by requiring a cryptographically random per-launch token, validating incoming `Host` and `Origin` headers against the bound loopback address and port, and omitting permissive CORS headers.

**Why this priority**: Because the local server can read local developer session transcripts and invoke LLM providers, preventing cross-site request forgery, DNS rebinding, and cross-origin data theft from other browser tabs is a mandatory security boundary.

**Independent Test**: Can be fully tested with automated HTTP security tests sending requests with missing/invalid tokens, forged `Host` headers (DNS rebinding), foreign `Origin` headers, and CORS preflight requests, verifying that all unauthorized requests are rejected and no permissive CORS headers are returned.

**Acceptance Scenarios**:

1. **Given** the local server is running, **When** any API request is made without the current launch's random token or with an incorrect token, **Then** the server rejects the request with an unauthorized error and returns no session data or configuration.
2. **Given** the local server is running on `127.0.0.1:<port>`, **When** a request arrives with a non-loopback or mismatched `Host` header (e.g., `evil.example:8000`), **Then** the server rejects the request before processing it.
3. **Given** the local server is running, **When** a request arrives with an `Origin` header from another site (e.g., `https://evil.example` or a different local port), **Then** the server rejects the request and includes no `Access-Control-Allow-Origin` header permitting foreign origins.
4. **Given** the server is restarted in a new CLI launch, **When** a client presents the previous launch's token, **Then** the server rejects it because every launch generates a new random token.

---

### User Story 5 - Actionable Empty States & In-Place Recovery (Priority: P2)

Whenever no sessions match the current query—whether because the allowlist is empty, no sessions fall within the selected time window, no local AI session directories exist on the machine, or the user unchecked all sessions—the UI shows a clear explanatory empty state rather than a blank screen or generic error. The empty state lists the exact searched paths, the active time window, and the active workspace allowlist, and offers direct in-place controls to resolve the issue (such as widening the window to 48h/72h, adding a workspace folder, or opening Settings).

**Why this priority**: Developers frequently hit empty states on Mondays, after holidays, or when they haven't allowlisted a new repository yet; clear diagnostics with one-click fixes prevent abandonment.

**Independent Test**: Can be fully tested by launching the app against an allowlist with no matching sessions in the default window and verifying that searched paths, window bounds, and allowlist are displayed alongside working in-place actions to widen the window or update the allowlist.

**Acceptance Scenarios**:

1. **Given** no sessions match the current time window, **When** the preview loads, **Then** the empty state displays the searched session paths, the active time window (start, end, timezone), and the configured allowlist, along with in-place buttons to widen the window (48h / 72h) or edit the allowlist.
2. **Given** the user clicks an in-place fix in the empty state (such as widening the window to 72h or adding a workspace folder), **When** the change is applied, **Then** the preview immediately re-scans and displays any newly matched sessions without requiring a server restart.
3. **Given** the user has unchecked every matched session, **When** they view the Generate control, **Then** generation is prevented with a clear explanation prompting them to select at least one session.
4. **Given** an LLM provider call fails (e.g., missing credentials, unreachable local model, or timeout), **When** the failure occurs, **Then** the UI displays a clear, actionable error message without clearing the user's checked sessions or settings, and lets them switch provider or retry.

---

### Edge Cases

- **Port already in use**: If the requested or default local port is occupied, the CLI either binds to an available ephemeral port automatically (when using default port selection) or exits with a clear message suggesting an alternative port (when the user explicitly specified a port).
- **Headless / browser launch failure**: If opening the default browser fails (or the user passes `--no-browser`), the CLI continues running and prints the full local URL (including the one-time launch token) to the terminal so the user can open it manually.
- **Windows paths and environment variables**: Paths with backslashes, drive letters, spaces, `%USERPROFILE%`, and `COPILOT_HOME` are displayed, validated, and matched cleanly without escaping glitches.
- **No prior `last_generated_at`**: When the user has never generated a standup before, the "Since last generated standup" window override is either clearly marked unavailable or falls back with an explanation to the default working-day window.
- **Token handling in browser URL**: When the browser opens the initial launch URL containing the per-launch token, the web app stores the token in memory/session context and strips it from the visible browser address bar (`history.replaceState`) so accidental screenshots or URL sharing do not leak it.
- **Large realistic session sets**: Loading, compacting, redacting, and previewing a realistic workday of sessions (e.g., 20–50 sessions across multiple workspaces) completes swiftly so the full run from loading sessions to displaying the generated draft stays under 30 seconds.
- **Malformed or unknown transcript versions**: Unparseable or unknown-version session files do not crash the preview; they are skipped and surfaced as warnings in the source status area.
- **Graceful shutdown**: Pressing `Ctrl+C` in the terminal (or triggering shutdown) stops the local server cleanly within a few seconds without corrupting config or state files.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a local CLI command that starts a local web server bound strictly to `127.0.0.1` (never `0.0.0.0` or external network interfaces) and opens the user's default web browser to the application URL.
- **FR-002**: The CLI MUST support optional flags to specify a custom local port and to suppress automatic browser opening (`--no-browser`), and MUST print the local launch URL to the terminal.
- **FR-003**: On every server launch, the system MUST generate a fresh, cryptographically random per-launch access token and require that token on all application API requests; requests with missing or invalid tokens MUST be rejected.
- **FR-004**: The local server MUST validate the `Host` header on every request (permitting only `127.0.0.1:<port>` or `localhost:<port>` matching the bound port) and reject mismatched hosts to defend against DNS rebinding.
- **FR-005**: The local server MUST validate the `Origin` header (when present) and `Referer` header (on state-changing requests when `Origin` is absent) against the exact bound local origin, rejecting foreign origins, and MUST NOT send permissive CORS headers (`Access-Control-Allow-Origin: *` or reflected untrusted origins).
- **FR-006**: On first run (when no workspace allowlist is configured), the web UI MUST present a guided onboarding flow covering: (a) workspace allowlist selection from discovered local session roots plus manual path entry, (b) optional denylist exclusions, (c) time window settings (working days, timezone, holidays), and (d) LLM provider selection and non-secret configuration.
- **FR-007**: Users MUST be able to reopen and edit all onboarding settings (allowlist, denylist, time window, LLM provider, default format, language, and template) at any time from the main UI without restarting the CLI.
- **FR-008**: Before every standup generation, the UI MUST display all matched sessions within the active time window and allowlist with individual per-session checkboxes (checked by default) so the user can exclude any session before generation.
- **FR-009**: Before every standup generation, the UI MUST display the status of optional sources (e.g., Local Git) indicating whether each source is active, skipped, or produced warnings, together with a clear human-readable reason.
- **FR-010**: Before every standup generation, the UI MUST provide an expandable payload inspector showing the exact compacted and secret-redacted payload that will be sent to the LLM, updating dynamically when sessions are checked/unchecked or the time window changes, and indicating how many secret occurrences were redacted.
- **FR-011**: The UI MUST allow switching the active time window between the default previous working day and manual overrides (`24h`, `48h`, `72h`, `since last generated standup`, and custom start/end) and refreshing the preview accordingly.
- **FR-012**: The system MUST NOT invoke the LLM automatically on page load or preview refresh; LLM synthesis MUST occur only upon explicit user action (clicking Generate or Regenerate) and MUST send only the exact previewed, redacted payload for the currently checked sessions.
- **FR-013**: After generation, the UI MUST display the 4-block standup (Completed yesterday, Planned today, Blockers/approvals/decisions, AI-specific note) in an editable view where the user can freely modify the content.
- **FR-014**: The UI MUST provide a Slack (`mrkdwn`) / Microsoft Teams (Markdown) format toggle that re-renders the standup (preserving user edits) instantaneously without calling the LLM again.
- **FR-015**: The UI MUST provide a language selector (supporting at least English, Spanish, and custom language input) used when generating or regenerating the standup draft.
- **FR-016**: The UI MUST provide a one-click Copy to clipboard action for the currently formatted (and edited) standup with clear visual feedback, plus a fallback for environments where clipboard permissions are restricted, and MUST NOT auto-post to Slack, Teams, or any external messaging service.
- **FR-017**: The system MUST update the local `last_generated_at` timestamp ONLY when the user successfully generates a standup draft (never on preview, settings save, or copy) and MUST NEVER persist generated standup draft text to disk.
- **FR-018**: Whenever no sessions are found for the current configuration and window, the UI MUST render an explanatory empty state displaying the searched local paths, the active time window, and the active workspace allowlist, along with in-place actions to widen the time window or modify the allowlist/settings.
- **FR-019**: All Windows path conventions (`%USERPROFILE%`, backslashes, drive letters, `COPILOT_HOME`) MUST be handled cleanly across CLI launch, onboarding discovery, session display, and settings persistence.
- **FR-020**: All UI interactions, configuration saves, and error messages MUST uphold privacy-by-default rules: no secrets written to plain-text config files, no telemetry, and no network requests outside `127.0.0.1` except to the user-selected LLM provider during explicit draft generation.

### Key Entities

- **Launch Session**: Represents a single CLI server run, holding the bound loopback host (`127.0.0.1`), assigned port, and cryptographically random per-launch access token valid only for that process lifetime.
- **Onboarding & User Configuration**: Represents persisted non-secret user preferences including workspace allowlist roots, denylist exclusions, working days, timezone, holidays, selected LLM provider settings, default output format, language, and optional custom template.
- **Standup Preview Snapshot**: Represents the pre-generation state for a chosen time window: resolved window bounds, searched session paths, matched sessions (with selection flags and metadata), optional source statuses/warnings, redaction summary, and the exact compacted & redacted LLM payload.
- **Editable Standup Draft**: Represents the in-memory 4-block standup returned by generation (Completed yesterday, Planned today, Blockers/approvals/decisions, AI-specific note), current user edits, selected output format (Slack or Teams), and selected language; never persisted to disk.
- **Empty State Diagnostic**: Represents the structured explanation shown when zero sessions match, containing searched paths, active time window, active allowlist/denylist summary, and actionable recovery options.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A new user on Windows can launch the CLI, complete first-run onboarding (allowlist, time window, LLM provider), preview sessions, and generate their first standup draft in under 5 minutes.
- **SC-002**: A full standup run—from loading and compacting/redacting a realistic set of local sessions (20–50 sessions across multiple workspaces) through preview and displaying the generated draft—completes in under 30 seconds (excluding external network latency spikes outside local control, with local loading/preview completing in under 3 seconds).
- **SC-003**: Toggling between Slack and Microsoft Teams formats re-renders the editable draft in under 100 milliseconds with zero LLM calls.
- **SC-004**: 100% of unauthorized local server requests (missing/invalid per-launch token, mismatched `Host` header, foreign `Origin` header, or cross-origin preflight) are rejected, and 0% of responses contain permissive CORS headers.
- **SC-005**: 100% of sessions unchecked by the user before generation are excluded from both the payload inspector and the payload transmitted to the LLM provider.
- **SC-006**: 0 bytes of generated standup draft text and 0 plain-text secrets are written to disk during onboarding, preview, generation, editing, or copying; `last_generated_at` is updated exclusively upon draft generation.
- **SC-007**: In every empty-state scenario (empty allowlist, no sessions in window, missing session directories, or all sessions unchecked), the user is presented with the searched paths, active time window, active allowlist, and at least one working in-place recovery action.

## Assumptions

- Specs 001–005 (`session-readers-and-time-window`, `workspace-privacy-and-redaction`, `local-git-and-deterministic-signals`, `llm-provider-adapters`, and `standup-draft-and-formatting`) are already implemented and provide the underlying local session readers, time window calculation, allowlist/denylist filtering, compaction, secret redaction, local Git signals, LLM provider adapters, and 4-block draft generation/formatting.
- Optional remote integrations (GitHub, Jira, Outlook 365 Calendar, Google Calendar) are delivered in later specs (009–012); in Spec 006, the source status display supports Local Git as an active/skippable optional source and cleanly accommodates future optional sources.
- Demo mode (`--demo`) with bundled synthetic sessions is delivered in Spec 007; Spec 006 focuses on the real local CLI and web UI workflow while keeping the launch entry point extensible for `--demo`.
- Users run the CLI on a desktop operating system (Windows-first, with macOS/Linux path compatibility) with a modern web browser available locally.
- The local web UI is single-user per CLI launch and does not require multi-user authentication accounts beyond the per-launch local security token.
