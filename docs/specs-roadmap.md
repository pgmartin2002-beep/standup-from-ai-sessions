# V1 Specs Roadmap (`standup-from-ai-sessions`)

This document tracks the V1 feature breakdown and draft input prompts for GitHub Spec Kit (`/speckit-specify`).

> **Spec Kit rule:** Do **not** pre-create directories under `specs/`. The `.specify/scripts/powershell/create-new-feature.ps1` script scans `specs/` for the highest numeric prefix and creates each `specs/NNN-<short-name>/` directory automatically when `/speckit-specify` runs.

## Workflow Per Spec

Run the full Spec Kit cycle for **one spec at a time** before starting the next:

```text
/speckit-specify  ->  /speckit-clarify  ->  /speckit-plan  ->  /speckit-tasks  ->  /speckit-analyze  ->  /speckit-implement  ->  /speckit-converge
```

### ADR Prerequisites
- **ADRs `001`–`004`:** Accepted (`Python` + `FastAPI` + lightweight static HTML/JS UI confirmed in ADR-001). Ready to start Spec 001.
- **Before `/speckit-plan` on Spec 011 or 012:** Accept ADR-005 (proposed). Outlook 365 and Google Calendar both ship in v1 as two independent specs, because their sign-in, API and consent rules differ.

### Delivery Order
1. **Thin end-to-end version first (001–006):** real sessions in, editable draft out, with one LLM provider (the user's authenticated agent CLI). Direct API key and Ollama adapters come after this works.
2. **Then make it installable and easy to try (007–008):** demo mode, packaging, and README.
3. **Then optional sources (009–012):** GitHub, Jira, Outlook 365 Calendar, Google Calendar. The app is complete without them.

Spec 004 has no dependencies, so it can be developed in parallel with 001–002.

### Cross-Cutting Acceptance Criteria
- **Speed:** a run on a realistic set of sessions completes in under 30 seconds, including the LLM call. Specs 004 and 006 must measure it.
- **Shared source contract:** Spec 003 defines the plugin contract that local Git, GitHub, Jira and calendar implement (results, status, skip reason), so later sources plug in without changing 005 or 006.
- **Shared credential storage:** Spec 004 introduces the OS credential store wrapper (needed for direct API keys); 009–012 reuse it.
- **Shared Microsoft Graph connection:** Spec 011 builds sign-in, token storage and consent status as a reusable module. The post-v1 Teams source reuses it and only adds its own permission.

---

## V1 Overview

**Progress (2027-01-01):** 7 of 12 specs are implemented and merged to `main`; 008 `packaging-and-release` is implemented (PR pending); 4 remain pending. Next: 009 `optional-github-integration`.

"Implemented and merged" means the code and its tests are in `main`. It does not mean the app was verified from a clean install, which is part of Spec 008.

| # | Target Spec Name | Scope | Depends On | Status |
|---|---|---|---|---|
| 001 | `session-readers-and-time-window` | Claude Code & Copilot CLI parsers + time window calculation | — | Implemented and merged (PR #3) |
| 002 | `workspace-privacy-and-redaction` | Workspace allowlist/denylist, local JSONL compaction, secret redaction | 001 | Implemented and merged (PR #7) |
| 003 | `local-git-and-deterministic-signals` | Local Git reader, applied vs. pending-review heuristics, ticket matching, de-duplication | 001, 002 | Implemented and merged (PR #8) |
| 004 | `llm-provider-adapters` | Pluggable LLM provider contract + Copilot CLI, Claude CLI, API key, Ollama adapters | — | Implemented and merged (PR #10) |
| 005 | `standup-draft-and-formatting` | 4-block draft generation, `[inferred]` tagging, Slack/Teams formatting, language & template | 003, 004 | Implemented and merged (PR #12) |
| 006 | `local-web-ui` | Local CLI + `127.0.0.1` web UI (onboarding, session checkboxes, payload preview, editor, copy, empty states) | 001–005 | Implemented and merged (PR #13) |
| 007 | `demo-mode` | `--demo` mode with bundled synthetic sessions and data + end-to-end verification | 006 | Implemented and merged (PR #14) |
| 008 | `packaging-and-release` | One-command Windows install, README, CI and clean-machine verification | 006, 007 | Implemented (PR pending) |
| 009 | `optional-github-integration` | Optional GitHub source (pushed commits, PRs, pending reviews) via `gh` or PAT | 003, 006 | Pending |
| 010 | `optional-jira-integration` | Optional Jira source (tickets moved/assigned/blocked) via API Token + OS credential storage | 003, 006 | Pending |
| 011 | `optional-outlook-calendar-integration` | Optional Outlook 365 calendar source + reusable Microsoft Graph connection | 005, 006, ADR-005 | Pending |
| 012 | `optional-google-calendar-integration` | Optional Google Calendar source with its own OAuth 2.0 flow | 005, 006, ADR-005 | Pending |

Post-v1 work is listed at the end of this document.

---

## Draft Inputs for `/speckit-specify`

### 001 — `session-readers-and-time-window`
**Goal:** Read local AI coding sessions cleanly on Windows (and cross-platform paths) and attribute events accurately to the configured standup time window.

**Draft `/speckit-specify` input:**
```text
Read local AI coding session transcripts from Claude Code (%USERPROFILE%\.claude\projects\<project>\<session-id>.jsonl, configurable path) and GitHub Copilot CLI (%USERPROFILE%\.copilot\session-state\<session-id>\events.jsonl alongside workspace.yaml, plan.md, and session-store.db, respecting COPILOT_HOME), normalizing them into a common internal session/event representation. Use versioned parsers per agent so unknown schema versions, missing optional files, or unrecognized fields are skipped with a clear warning rather than failing the run. Compute the standup time window defaulting to the start of the previous working day until the start of today, so weekend and holiday work is kept (handling weekends, configurable working days, user timezone, and an optional holiday list so Mondays and post-holiday mornings cover the last working day), with manual overrides for last 24h, 48h, 72h, or "since last generated standup" (storing only the last generation timestamp locally). Attribute work by individual message and tool-call timestamps—not session start time—so multi-day or midnight-spanning sessions only contribute activity inside the active window. Include anonymized synthetic fixtures for known Claude Code and Copilot CLI transcript formats.
```

---

### 002 — `workspace-privacy-and-redaction`
**Goal:** Enforce the "Private by default" principle locally before any data reaches an LLM or UI preview.

**Draft `/speckit-specify` input:**
```text
Enforce local-first privacy controls over discovered AI coding sessions before any summarization or external call. Discover distinct workspace paths (cwd) from local sessions and filter sessions using a user-configured workspace allowlist by default (personal folders outside the allowlist and sessions with missing/unknown workspace paths are excluded by default) plus a subfolder denylist to exclude specific paths inside an allowed root. Return a clear summary of omitted sessions and excluded workspace paths so the user can review what was skipped and easily add missed work paths to the allowlist. Persist settings in the user's local application config directory (%APPDATA%\standup-from-ai-sessions\ on Windows, XDG config on macOS/Linux) without ever storing secrets in plain-text config. Perform local pre-filtering and compaction of raw session transcripts to strip bulky tool outputs and noise while preserving user prompts, key assistant decisions, file edits, and timestamps. Automatically detect and redact common secret patterns (API keys, bearer tokens, passwords, private keys, connection strings) locally before any LLM payload is built, and produce an inspectable redacted summary showing what was excluded or redacted.
```

---

### 003 — `local-git-and-deterministic-signals`
**Goal:** Extract objective, verifiable signals from session tool calls and local Git repos so the `AI-specific note` is grounded in evidence rather than guesswork.

**Draft `/speckit-specify` input:**
```text
Enrich compacted AI sessions with deterministic local signals and zero-auth local Git inspection for each allowed session workspace. Inspect local Git repositories to detect active branch names, dirty working trees, uncommitted edits, and unpushed local commits within the time window, gracefully handling non-Git folders or missing git metadata. Classify agent activity into deterministic evidence categories: (1) applied & validated (file-editing tool calls such as edit/create/apply_patch/Write whose changes are merged: already on the remote default branch, or in a merged PR when GitHub is connected), (2) applied, pending human review (agent-edited files remain uncommitted, in unpushed local commits, or on a pushed branch that is not merged), (3) proposed or research not applied (read/search/analysis-only sessions or plan/task lists with unchecked items), and (4) prose-only suggestions that must be flagged [inferred]. Match sessions and local commits to ticket keys using branch names, ticket key patterns in prompts/commits, workspace/repo, and timestamps, and de-duplicate overlapping work across multiple sessions or agents (e.g., Claude Code and Copilot CLI on the same branch) into unified ticket-grouped work items. Local Git is optional: when it is disabled or unavailable, never claim that work was validated. Define the shared contract that every optional source implements (results, status, and skip reason).
```

---

### 004 — `llm-provider-adapters`
**Goal:** Provide a clean, selectable LLM provider layer so users can use their company-approved agent CLI, their own API key, or a local offline model.

**Draft `/speckit-specify` input:**
```text
Define a pluggable LLM provider abstraction for standup synthesis so users can choose how their redacted, compacted payload is processed without being locked to a single vendor. Support three provider categories: (1) the user's already-authenticated local coding agent CLI (GitHub Copilot CLI or Claude Code) invoked in non-interactive mode so no extra API key is required and company licensing applies, (2) a user-supplied direct API key provider, and (3) a local model provider (e.g., Ollama) for zero external data egress. Detect available local CLIs automatically to suggest a sensible default on first run, enforce clear timeouts and actionable error messages when a provider is unavailable, unauthenticated, or fails, and ensure all providers share the same request/response contract and never receive unredacted raw transcripts. Treat the payload as untrusted data: run agent CLIs with all tools disabled so text inside a past session cannot trigger actions, and return output that is validated against the structured contract. Ensure the app's own CLI calls never show up as the user's work in a later standup, by disabling session persistence where the CLI supports it (e.g., Claude Code --no-session-persistence) and otherwise by excluding those sessions when reading. Store API keys only in the OS credential store. Measure generation time against the 30-second budget per run.
```

---

### 005 — `standup-draft-and-formatting`
**Goal:** Generate the concise, honest 4-block standup draft ready to paste into Slack or Microsoft Teams.

**Draft `/speckit-specify` input:**
```text
Generate a concise, scannable daily standup draft structured into four blocks: (1) Completed yesterday, (2) Planned today, (3) Blockers, approvals or decisions needed within engineering mgmt, and (4) AI-specific note splitting what agents applied vs. what is pending human review (including ticketless investigations and discarded options). With only AI sessions available, propose "Planned today" from unchecked plan items and unfinished branches, and "Blockers" only from explicit statements in the sessions, marked [inferred]; when there is no evidence for a block, leave it empty with a short question for the user instead of inventing content. Enforce formatting and honesty rules: maximum 5–6 lines per block, group work by ticket rather than individual commits, preserve deterministic evidence labels, and mark any prose-only deduction with [inferred]. Support a configurable output language (e.g., English or Spanish) independent of the language used inside the AI sessions, a customizable block template, and two copy-ready output formats: Slack mrkdwn (*bold*, <url|label>) and Microsoft Teams Markdown (**bold**, [label](url)). Never auto-post; always return an editable draft.
```

---

### 006 — `local-web-ui`
**Goal:** Deliver the Windows-first <5 minute setup experience via a local CLI that launches a `127.0.0.1` interactive web UI.

**Draft `/speckit-specify` input:**
```text
Provide a Windows-first local CLI command that starts a localhost-only (127.0.0.1) web application and opens it in the user's default browser for the complete human-in-the-loop standup workflow. On first run, guide the user through selecting their workspace allowlist (from discovered local session roots), denylist exclusions, time window settings (working days, timezone, holidays), and LLM provider. Before every generation, display the matched sessions with per-session checkboxes so the user can uncheck any session, show which optional sources are active or skipped, and provide an expandable inspector showing the exact compacted and redacted payload that will be sent to the LLM. After generation, display the 4-block standup in an editable view with a Slack/Teams format toggle, language selector, one-click Copy to clipboard, and clear explanatory empty states (showing searched paths, window, and allowlist with in-place fixes whenever no sessions are found). Update the local last-generated timestamp only when the user generates a draft. Protect the local server from other web pages open in the same browser: require a random per-launch token, validate the Host and Origin headers, and send no permissive CORS headers. A full run, from loading sessions to showing the draft, must complete in under 30 seconds on a realistic set of sessions.
```

---

### 007 — `demo-mode`
**Goal:** Let anyone try the full app in under a minute with zero setup, power the demo video, and serve as an end-to-end test fixture.

**Draft `/speckit-specify` input:**
```text
Add a --demo mode that runs the full standup workflow end to end using bundled, anonymized synthetic data (Claude Code and Copilot CLI sessions, synthetic local Git state, and synthetic GitHub/Jira/calendar context) with zero user setup and without reading any real files from the user's machine. In demo mode, users can still interact with the workspace allowlist view, toggle individual synthetic sessions on or off, inspect the compacted and redacted payload, switch between Slack and Teams formatting and output languages, and generate/edit/copy a realistic 4-block standup (working offline with a deterministic mock response when no LLM provider is configured, or with the user's selected provider). Reuse the demo fixtures as the automated end-to-end verification suite.
```

---

### 008 — `packaging-and-release`
**Goal:** Let any community member install and use the app on Windows from the README alone, in under 5 minutes.

**Draft `/speckit-specify` input:**
```text
Make the app installable by a community member on a clean Windows machine in under 5 minutes using only the README. Provide a single documented install command and a single launch command, with clear guidance when the required runtime is missing, plus documented update and uninstall steps that also explain how to delete local settings and stored credentials. Write the README for people who do not know the project: what the app does and replaces, screenshots, install steps, how to try the demo mode without any sessions, how privacy works, how to connect each optional source, and troubleshooting. Publish versioned releases with short release notes, and run the automated tests on Windows for every pull request. Verify the release by following the README literally on a clean Windows environment, from install to a copied demo draft and then to a draft from real sessions.
```

---

### 009 — `optional-github-integration`
**Goal:** Optionally enrich the standup and deterministic heuristics with GitHub commits, PRs, and pending code reviews.

**Draft `/speckit-specify` input:**
```text
Add an optional GitHub data source plugin that enriches the standup within the active time window with pushed commits, opened/draft/merged pull requests, and pending PR reviews. Authenticate using the official simplest path: reuse an existing authenticated GitHub CLI (gh) session when available, or accept a user-supplied Personal Access Token stored securely in the OS credential store (Windows Credential Manager, macOS Keychain, or libsecret). Feed PR state (merged vs. open/draft) back into the deterministic heuristics so agent file edits in a merged PR are classified as "applied & validated" and edits in an open/draft PR as "applied, pending human review", and attach PR links to ticket-grouped items. Follow graceful degradation: if GitHub is not configured, unreachable, rate-limited, or has an expired token, generate the standup from available sources and clearly report that GitHub was skipped and why.
```

---

### 010 — `optional-jira-integration`
**Goal:** Optionally enrich ticket context, statuses, and blockers from Jira without ever storing credentials in plain text.

**Draft `/speckit-specify` input:**
```text
Add an optional Jira data source plugin that enriches the standup within the active time window with the user's moved, assigned, in-progress, and blocked tickets (including ticket titles, statuses, and direct links). Authenticate using Jira's official email + API Token mechanism, storing credentials strictly in the OS credential store (Windows Credential Manager, macOS Keychain, or libsecret) and providing a clear setup/test-connection flow in the local UI. Correlate Jira tickets with session and Git work items by ticket key so completed tickets inform "Completed yesterday", active tickets inform "Planned today", and flagged/blocked tickets inform "Blockers". Follow graceful degradation: if Jira is not configured or fails (e.g., expired token or network error), continue generating the standup from available sources and clearly show that Jira was skipped and why.
```

---

### 011 — `optional-outlook-calendar-integration`
**Relation to Teams:** this spec does not need the Teams integration. Both use Microsoft Graph and can share the sign-in, but the calendar needs only the per-user permission `Calendars.ReadBasic`, so it is the simpler first step and Teams builds on it.

**Check before planning (ADR-005):** in organizations that use Microsoft's default consent policy, users cannot approve calendar (or chat) permissions themselves, so an administrator must approve the app once. Check this in a real tenant before planning. Personal Microsoft accounts are supported by the calendar API.

**Goal:** Optionally enrich "Planned today" (and relevant yesterday context) with Outlook 365 meetings via Microsoft Graph (contingent on calendar consent in the user's tenant, not on Teams).

**Draft `/speckit-specify` input:**
```text
Add an optional Outlook 365 Calendar data source plugin using Microsoft Graph and official OAuth 2.0 authentication (Device Code Flow or PKCE with 127.0.0.1 redirect), storing tokens strictly in the OS credential store. Fetch the user's meetings for today (to enrich "Planned today" with key commitments) and the previous working day (as optional context), filtering out declined or all-day noise events where appropriate and keeping private/personal event titles safe by default. Request only the least-privileged calendar permission. Keep the Microsoft Graph connection (sign-in, token refresh, consent status) separate from the calendar logic so a later Teams source can reuse it. Provide a clear connect/disconnect and permission-status experience in the local UI, including what to ask an administrator when approval is required. Follow graceful degradation: if Outlook 365 is not configured, if tenant admin consent blocks Microsoft Graph scopes, or if the OAuth token expires, continue generating the standup without Outlook calendar data and explain clearly why the source was skipped.
```

---

### 012 — `optional-google-calendar-integration`
**Check before planning (ADR-005):** while a Google OAuth app is in testing status it is limited to 100 test users and their authorization expires after 7 days; leaving testing with calendar scopes shows an "unverified app" warning until Google verifies the app.

**Goal:** Optionally enrich "Planned today" (and relevant yesterday context) with Google Calendar meetings as an independent optional plugin.

**Draft `/speckit-specify` input:**
```text
Add an optional Google Calendar data source plugin using the Google Calendar API and official OAuth 2.0 PKCE authentication with a localhost (127.0.0.1) redirect, storing tokens strictly in the OS credential store. Fetch the user's meetings for today (to enrich "Planned today" with key commitments) and the previous working day (as optional context), filtering out declined or all-day noise events where appropriate and keeping private/personal event titles safe by default. Provide a clear connect/disconnect and setup guide in the local UI. If the same meeting also comes from another connected calendar, show it once. Follow graceful degradation: if Google Calendar is not configured, unreachable, or has an expired/revoked OAuth token, continue generating the standup without Google Calendar data and explain clearly why the source was skipped.
```

---

## Post-V1 (v2 Candidates)

Not to be specified until v1 ships. Listed in priority order.

| Target Spec Name | Scope | To validate first |
|---|---|---|
| `teams-unscheduled-calls` | Detect the user's ad-hoc Teams calls that were not in the calendar, ask what each was about, and suggest a line only if the user confirms | Microsoft Graph call records have no delegated (per-user) permission, only the tenant-wide application permission `CallRecords.Read.All`. Check whether "call ended" system messages in the user's chats (duration, participants) cover one-to-one calls when read with the delegated permission `Chat.Read`, which also needs administrator approval under Microsoft's default consent policy. Reuses the Microsoft Graph connection from Spec 011 |
| `standup-coaching` | Point out gaps or vague items in the draft and ask questions to improve it | Depends on real use of v1 drafts |

Other post-v1 items (macOS/Linux packaging, IDE agents, history, templates, opt-in posting) stay in `docs/intent.md`.
