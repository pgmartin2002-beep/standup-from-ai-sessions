# Feature Specification: Demo Mode

**Feature Branch**: `007-demo-mode`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Add a --demo mode that runs the full standup workflow end to end using bundled, anonymized synthetic data (Claude Code and Copilot CLI sessions, synthetic local Git state, and synthetic GitHub/Jira/calendar context) with zero user setup and without reading any real files from the user's machine. In demo mode, users can still interact with the workspace allowlist view, toggle individual synthetic sessions on or off, inspect the compacted and redacted payload, switch between Slack and Teams formatting and output languages, and generate/edit/copy a realistic 4-block standup (working offline with a deterministic mock response when no LLM provider is configured, or with the user's selected provider). Reuse the demo fixtures as the automated end-to-end verification suite."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Zero-Setup End-to-End Demo Launch & Isolation (Priority: P1)

A first-time user or evaluator launches the application with the `--demo` flag to experience the complete standup workflow in under a minute without configuring workspace paths, AI session locations, integrations, or LLM credentials. The application opens directly into the active standup workflow pre-loaded with bundled, anonymized synthetic data (Claude Code sessions, GitHub Copilot CLI sessions, synthetic local Git state, and synthetic GitHub, Jira, and calendar context), clearly indicates that it is running in Demo Mode, and never reads or modifies any real user files, real Git repositories, real credentials, or real persisted configuration on the host machine.

**Why this priority**: Zero-friction evaluation is the primary purpose of `--demo` mode (Constitution Principle V) and strict isolation from real user data is essential to uphold privacy guarantees (Constitution Principle I).

**Independent Test**: Launch the app with `--demo` on a machine with no configuration (and on a machine with existing real config and real sessions), verify the UI opens directly into the populated preview screen with a visible Demo Mode banner, confirm synthetic sessions and optional-source context are loaded, and verify no real user directories or config files are read or written.

**Acceptance Scenarios**:

1. **Given** a user with no prior setup or configuration, **When** they launch the application with `--demo`, **Then** the application starts locally, skips the first-run onboarding wizard, displays a visible Demo Mode indicator, and immediately presents synthetic workspaces, synthetic Claude Code and Copilot CLI sessions, synthetic local Git evidence, and synthetic GitHub/Jira/calendar context.
2. **Given** a user who already has real AI sessions, real Git repositories, and a real configuration file on their machine, **When** they launch with `--demo` and interact with settings or toggles, **Then** zero real session files, real Git repositories, or real credentials are read, and the user's real configuration file on disk is neither modified nor overwritten.
3. **Given** a machine with no internet connectivity and no LLM provider configured, **When** the user launches with `--demo` and completes the workflow, **Then** every step succeeds locally with zero external network requests.

---

### User Story 2 - Interactive Workspace Allowlist, Session Toggling & Redacted Payload Inspection (Priority: P1)

While in demo mode, the user explores the core privacy controls interactively: they view the synthetic workspace allowlist and denylist (observing how an excluded personal workspace or denylisted subfolder is kept out of the active session list), toggle individual synthetic sessions on or off, and inspect the exact compacted and redacted payload that would be sent to a synthesizer. The bundled synthetic sessions include synthetic secret-like values so the user can visibly verify local redaction in the payload inspector.

**Why this priority**: Letting evaluators experience the allowlist, session checkboxes, and redacted payload preview firsthand demonstrates the product's Private by Default differentiator without risking real data.

**Independent Test**: In demo mode, inspect the workspace allowlist view, toggle a synthetic session off and confirm the compacted redacted payload immediately omits that session's content, verify synthetic secret strings are replaced with redaction placeholders in the payload preview, and confirm excluded synthetic workspaces do not appear in the payload.

**Acceptance Scenarios**:

1. **Given** demo mode is loaded with synthetic workspaces (including allowed work workspaces, a denylisted subfolder, and a non-allowlisted personal workspace), **When** the user views the workspace and session preview, **Then** only sessions belonging to allowed workspaces (and not denylisted subfolders) are included in the active selection, and the user can see and adjust the synthetic allowlist/denylist in memory during the demo session.
2. **Given** multiple synthetic Claude Code and Copilot CLI sessions are listed in demo mode, **When** the user unchecks one or more sessions, **Then** the compacted and redacted payload preview updates to exclude the unchecked sessions while retaining the remaining checked sessions.
3. **Given** at least one bundled synthetic session contains a synthetic secret-like token or credential string, **When** the user opens the payload preview inspector, **Then** the secret-like string is replaced with a redaction marker and the redaction count is visible, demonstrating local scrubbing before generation.

---

### User Story 3 - Offline Deterministic Standup Generation, Editing, Formatting & Copy (Priority: P1)

In demo mode, the user clicks Generate to produce a realistic 4-block standup (`Completed yesterday`, `Planned today`, `Blockers / approvals / decisions`, `AI-specific note`) without needing any LLM provider configured. By default, demo mode uses a deterministic offline mock synthesizer whose output reflects the currently checked synthetic sessions, deterministic evidence classifications (applied & validated, applied pending human review, proposed/research, and `[inferred]` where applicable), and the selected output language. The user can switch between Slack `mrkdwn` and Teams Markdown formatting without re-invoking generation, switch output languages and regenerate, edit the generated text directly, and copy it with one click.

**Why this priority**: The complete generate → inspect → switch format → edit → copy loop is the core user value shown in under-a-minute trials and the demo video.

**Independent Test**: In demo mode with no LLM provider configured, click Generate, verify a realistic 4-block standup appears with grounded `AI-specific note` classifications and at most 6 lines per block, toggle Slack ↔ Teams formatting without triggering a new generation call, uncheck a session and regenerate to confirm the draft updates accordingly, edit the text, and copy it.

**Acceptance Scenarios**:

1. **Given** demo mode is running with default settings and no LLM provider configured, **When** the user explicitly triggers standup generation, **Then** the offline deterministic demo synthesizer produces a realistic 4-block standup grounded in the currently checked synthetic sessions and synthetic Git/GitHub/Jira/calendar context, obeying the maximum 6-lines-per-block rule and marking evidence classifications accurately.
2. **Given** a standup draft has been generated in demo mode, **When** the user unchecks a synthetic session and triggers generation again, **Then** the updated draft omits items originating solely from the unchecked session.
3. **Given** a standup draft has been generated in demo mode, **When** the user toggles the output format between Slack and Teams, **Then** the draft re-renders immediately in the chosen format without triggering a new LLM or mock generation call.
4. **Given** demo mode is active, **When** the user changes the output language (for example from English to Spanish) and generates the standup, **Then** the offline deterministic demo synthesizer produces the 4-block standup in the selected language.
5. **Given** a generated standup in demo mode, **When** the user edits the text and activates Copy, **Then** the edited text is copied cleanly and no standup draft is persisted to disk.

---

### User Story 4 - Optional Live LLM Provider Synthesis in Demo Mode (Priority: P2)

An evaluator who already has an LLM provider available (such as an authenticated agent CLI, a local Ollama model, or a configured API key) can switch from the default offline demo provider to their chosen live provider while staying in demo mode, sending only the compacted, redacted synthetic payload to test real provider synthesis without exposing real work transcripts.

**Why this priority**: Evaluators often want to verify real LLM quality with their own provider safely before pointing the tool at real company sessions, while still having the zero-setup offline mock as the default.

**Independent Test**: In demo mode, switch the selected provider from the offline demo provider to a configured provider (or simulated provider adapter), confirm generation invokes that provider with the compacted redacted synthetic payload, and confirm switching back to the offline demo provider works seamlessly.

**Acceptance Scenarios**:

1. **Given** demo mode is running with the offline deterministic demo provider selected by default, **When** the user opens provider settings in demo mode, **Then** they can keep the offline demo provider or select any available configured provider for the current demo session.
2. **Given** the user selects a live LLM provider in demo mode and triggers generation, **Then** the application sends only the exact compacted and redacted synthetic payload (matching the preview) to that provider and renders the returned 4-block standup.
3. **Given** the user selects a live provider in demo mode that is unavailable or fails, **When** generation fails, **Then** the application displays a clear actionable error and allows switching back to the offline deterministic demo provider without losing the demo session state.

---

### User Story 5 - Reusable Demo Fixtures for Automated End-to-End Verification (Priority: P2)

Maintainers and automated CI runs execute an end-to-end verification suite powered directly by the same bundled synthetic demo dataset used by `--demo` mode, ensuring that the interactive demo experience and the real application pipeline stay continuously verified and never drift apart.

**Why this priority**: Reusing the demo fixtures as the automated end-to-end suite prevents demo rot, validates the full pipeline across Specs 001–007 in CI, and honors Constitution Principle VII (synthetic data only).

**Independent Test**: Run the automated end-to-end test suite offline with no external services or real user files, and confirm it exercises the bundled demo fixtures through session discovery/parsing, workspace filtering, secret redaction, deterministic signal classification, payload preview, offline standup generation, format switching, and isolation guarantees.

**Acceptance Scenarios**:

1. **Given** the bundled synthetic demo dataset shipped with the application, **When** the automated end-to-end verification suite runs, **Then** it loads the exact same demo dataset used by `--demo` mode rather than a separate duplicated fixture set.
2. **Given** the automated end-to-end verification suite runs in an isolated environment without real user sessions or network access, **When** all end-to-end checks execute, **Then** they verify session parsing (both Claude Code and Copilot CLI), allowlist/denylist filtering, local secret redaction, deterministic Git/GitHub/Jira/calendar signal enrichment, session toggling, offline 4-block generation, Slack/Teams formatting, and zero writes to real user config paths.

---

### Edge Cases

- **All synthetic sessions unchecked**: When the user unchecks every synthetic session in demo mode, the preview shows an explicit empty-selection state explaining that no sessions are selected and prevents generating an empty standup until at least one session is re-checked.
- **All synthetic workspaces removed from allowlist**: When the user clears the synthetic workspace allowlist in demo mode, the app displays the actionable empty-allowlist state and allows restoring or adding synthetic demo workspaces in memory (including a one-click reset/restore option or adding a synthetic root) without touching real disk config.
- **Existing real user environment present**: Even if real `~/.claude`, `~/.copilot`, `COPILOT_HOME`, real Git repositories, or a real app config file exist on the host machine, `--demo` mode completely ignores them for reading and never writes to them.
- **Unsupported or uncommon language code in offline demo mode**: If the user enters a language code outside the built-in localized offline demo templates (e.g., `ja` or `pt`), the offline demo provider still returns a valid, non-empty 4-block standup (falling back gracefully to English with a clear note or localized fallback) instead of failing.
- **Repeated demo launches**: Launching `--demo` multiple times always starts from a clean, deterministic synthetic state (never carrying over mutated demo toggles or settings from a previous demo run).
- **No accidental LLM call on startup or toggle**: Launching `--demo`, toggling sessions, changing workspaces, or switching Slack/Teams format never triggers an LLM call automatically; generation occurs only on explicit user action.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The CLI MUST support a `--demo` flag that launches the full local standup workflow using bundled, anonymized synthetic data with zero user setup.
- **FR-002**: In `--demo` mode, the application MUST NOT read any real user session files, real local Git repositories, real user configuration files, or real OS credential stores from the host machine.
- **FR-003**: In `--demo` mode, the application MUST NOT write to or overwrite the user's real configuration file, last-generation timestamp, or any draft files on disk; all edits to allowlist, denylist, working schedule, language, format, or provider settings during a demo run MUST remain in memory for that run only.
- **FR-004**: The bundled synthetic demo dataset MUST be packaged inside the application distribution so `--demo` works from any working directory and any installation without external downloads, and MUST contain strictly anonymized synthetic data with zero real personal, company, or credential data.
- **FR-005**: The bundled synthetic demo dataset MUST include:
  - Multiple synthetic Claude Code and GitHub Copilot CLI sessions spanning at least two allowed work workspaces, a denylisted subfolder, and a non-allowlisted personal workspace.
  - At least one synthetic secret-like string inside a synthetic session so local secret redaction is demonstrably exercised and visible in the payload preview.
  - Synthetic local Git state (e.g., branch, commits, working-tree/diff status) sufficient to produce deterministic `AI-specific note` classifications (including applied & validated, applied pending human review, and proposed/research, plus at least one `[inferred]` item).
  - Synthetic optional-source context representing GitHub (PRs/reviews), Jira (tickets), and calendar (meetings/schedule) data.
- **FR-006**: When launched in `--demo` mode, the UI MUST bypass the first-run onboarding wizard, immediately display the populated preview workspace, and show a clear, persistent visual indicator that Demo Mode is active with synthetic data.
- **FR-007**: In `--demo` mode, users MUST be able to view and modify the synthetic workspace allowlist and denylist in memory, toggle individual synthetic sessions on or off, and immediately inspect the exact compacted and redacted payload reflecting those selections.
- **FR-008**: In `--demo` mode, the application MUST provide a built-in deterministic offline demo synthesizer as the default provider so users can generate a realistic 4-block standup (`Completed yesterday`, `Planned today`, `Blockers / approvals / decisions`, `AI-specific note`) with zero API keys, zero CLI authentication, and zero network access.
- **FR-009**: The deterministic offline demo synthesizer MUST derive its output from the currently selected synthetic sessions, active deterministic signals, and synthetic GitHub/Jira/calendar context so that unchecking sessions or changing the allowlist visibly changes the generated standup, while adhering to the 4-block structure, at most 6 lines per block, ticket grouping, and honest evidence classification (`[inferred]` for prose-only items).
- **FR-010**: In `--demo` mode, users MUST be able to switch output format between Slack `mrkdwn` and Teams Markdown without triggering regeneration, switch output languages (with localized offline deterministic output for at least English and Spanish, and graceful fallback for other language codes), edit the generated standup text, and copy the edited text to the clipboard.
- **FR-011**: In `--demo` mode, users MUST also be able to optionally select an available configured LLM provider to synthesize the standup from the compacted, redacted synthetic payload, with clear error handling and seamless fallback back to the offline deterministic demo provider.
- **FR-012**: In `--demo` mode, generation MUST still occur only upon explicit user action (never automatically on startup, session toggle, or format switch), and no standup draft content may be persisted to disk.
- **FR-013**: The bundled synthetic demo dataset MUST serve as the single source of truth reused by an automated end-to-end verification test suite that exercises the full workflow offline (session reading, workspace filtering, redaction, deterministic signal enrichment, payload preview, session toggling, offline standup generation, Slack/Teams formatting, and filesystem isolation).

### Key Entities

- **Demo Dataset**: The bundled, read-only package of anonymized synthetic fixtures containing synthetic Claude Code and Copilot CLI session files, synthetic workspace definitions (allowed, denylisted, and excluded), synthetic local Git state, and synthetic GitHub, Jira, and calendar context items.
- **Demo Session State**: The ephemeral, in-memory runtime state for a single `--demo` launch, holding the active synthetic workspace allowlist/denylist, checked/unchecked session IDs, working schedule, selected output format and language, selected synthesizer (offline demo provider by default or optional live provider), and the current in-memory draft.
- **Offline Demo Synthesizer**: A deterministic local provider available in demo mode that transforms the compacted, redacted synthetic payload and active context into a structured 4-block standup in the requested language without external network calls or credentials.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user with zero prior setup can launch `--demo`, inspect the workspace allowlist and redacted payload, generate a 4-block standup, switch Slack/Teams format, and copy the draft in under 60 seconds.
- **SC-002**: Launching `--demo` and completing a full preview-and-generate cycle completes in under 5 seconds locally without internet access or external LLM credentials.
- **SC-003**: 100% of synthetic secret-like strings embedded in the bundled demo sessions are redacted in the payload preview and never appear unredacted in the generated standup or any outbound provider payload.
- **SC-004**: 0 real user files, real Git repositories, or real configuration files outside the bundled demo dataset are read or written during a `--demo` run (verified by automated isolation tests).
- **SC-005**: The automated end-to-end verification suite reuses the exact bundled demo dataset and passes 100% offline with zero external network dependencies.

## Assumptions

- Spec 006's local web UI, security model (`127.0.0.1`, per-launch token, origin/host checks, zero-CDN static assets), and explicit-only generation flow remain active in `--demo` mode unchanged.
- Synthetic GitHub, Jira, and calendar context in Spec 007 are represented using structured synthetic context data bundled with the demo dataset, because optional live integrations (Specs 009–012) are not yet implemented; when those specs land later, they can plug into the same context representation.
- The offline deterministic demo synthesizer provides native localized output for English (`en`) and Spanish (`es`) out of the box and gracefully falls back to English for any other custom language code when running offline (while live providers handle arbitrary languages directly).
- Demo mode uses a deterministic reference "now" timestamp aligned with the bundled synthetic session timestamps so the default time window always matches the synthetic sessions regardless of the calendar date on which the user runs `--demo`.
