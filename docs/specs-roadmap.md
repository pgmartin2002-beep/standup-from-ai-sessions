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
- **Before `/speckit-plan` on Spec 010 / 011:** Create and accept ADR-005 for Calendar integration strategy (Outlook 365 via Microsoft Graph depends on validating Teams/Graph tenant access; Google Calendar is a separate optional plugin with its own OAuth flow).

---

## V1 Overview

| # | Target Spec Name | Scope | Depends On | Status |
|---|---|---|---|---|
| 001 | `session-readers-and-time-window` | Claude Code & Copilot CLI parsers + time window calculation | — | Tasks Ready |
| 002 | `workspace-privacy-and-redaction` | Workspace allowlist/denylist, local JSONL compaction, secret redaction | 001 | Pending |
| 003 | `local-git-and-deterministic-signals` | Local Git reader, applied vs. pending-review heuristics, ticket matching, de-duplication | 001, 002 | Pending |
| 004 | `llm-provider-adapters` | Pluggable LLM provider contract + Copilot CLI, Claude CLI, API key, Ollama adapters | — | Pending |
| 005 | `standup-draft-and-formatting` | 4-block draft generation, `[inferred]` tagging, Slack/Teams formatting, language & template | 003, 004 | Pending |
| 006 | `local-web-ui` | Local CLI + `127.0.0.1` web UI (onboarding, session checkboxes, payload preview, editor, copy, empty states) | 001–005 | Pending |
| 007 | `demo-mode` | `--demo` mode with bundled synthetic sessions and data + end-to-end verification | 006 | Pending |
| 008 | `optional-github-integration` | Optional GitHub source (pushed commits, PRs, pending reviews) via `gh` or PAT | 003, 006 | Pending |
| 009 | `optional-jira-integration` | Optional Jira source (tickets moved/assigned/blocked) via API Token + OS credential storage | 003, 006 | Pending |
| 010 | `optional-outlook-calendar-integration` | Optional Outlook 365 / Microsoft Graph calendar source (dependent on Teams/Graph access validation) | 005, 006, 009 | Pending |
| 011 | `optional-google-calendar-integration` | Optional Google Calendar source (independent OAuth 2.0 plugin) | 005, 006, 009 | Pending |

---

## Draft Inputs for `/speckit-specify`

### 001 — `session-readers-and-time-window`
**Goal:** Read local AI coding sessions cleanly on Windows (and cross-platform paths) and attribute events accurately to the configured standup time window.
**Status:** Implemented and validated on `001-session-readers-and-time-window` (2026-12-22).

**Draft `/speckit-specify` input:**
```text
Read local AI coding session transcripts from Claude Code (%USERPROFILE%\.claude\projects\<project>\<session-id>.jsonl, configurable path) and GitHub Copilot CLI (%USERPROFILE%\.copilot\session-state\<session-id>\events.jsonl alongside workspace.yaml, plan.md, and session-store.db, respecting COPILOT_HOME), normalizing them into a common internal session/event representation. Use versioned parsers per agent so unknown schema versions, missing optional files, or unrecognized fields are skipped with a clear warning rather than failing the run. Compute the standup time window defaulting to the previous working day (handling weekends, configurable working days, user timezone, and an optional holiday list so Mondays and post-holiday mornings cover the last working day), with manual overrides for last 24h, 48h, 72h, or "since last generated standup" (storing only the last generation timestamp locally). Attribute work by individual message and tool-call timestamps—not session start time—so multi-day or midnight-spanning sessions only contribute activity inside the active window. Include anonymized synthetic fixtures for known Claude Code and Copilot CLI transcript formats.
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
Enrich compacted AI sessions with deterministic local signals and zero-auth local Git inspection for each allowed session workspace. Inspect local Git repositories to detect active branch names, dirty working trees, uncommitted edits, and unpushed local commits within the time window, gracefully handling non-Git folders or missing git metadata. Classify agent activity into deterministic evidence categories: (1) applied & validated (file-editing tool calls such as edit/create/apply_patch/Write reflected in pushed/committed work), (2) applied, pending human review (agent-edited files remain uncommitted or on an unpushed local branch), (3) proposed or research not applied (read/search/analysis-only sessions or plan/task lists with unchecked items), and (4) prose-only suggestions that must be flagged [inferred]. Match sessions and local commits to ticket keys using branch names, ticket key patterns in prompts/commits, workspace/repo, and timestamps, and de-duplicate overlapping work across multiple sessions or agents (e.g., Claude Code and Copilot CLI on the same branch) into unified ticket-grouped work items.
```

---

### 004 — `llm-provider-adapters`
**Goal:** Provide a clean, selectable LLM provider layer so users can use their company-approved agent CLI, their own API key, or a local offline model.

**Draft `/speckit-specify` input:**
```text
Define a pluggable LLM provider abstraction for standup synthesis so users can choose how their redacted, compacted payload is processed without being locked to a single vendor. Support three provider categories: (1) the user's already-authenticated local coding agent CLI (GitHub Copilot CLI or Claude Code) invoked in non-interactive mode so no extra API key is required and company licensing applies, (2) a user-supplied direct API key provider, and (3) a local model provider (e.g., Ollama) for zero external data egress. Detect available local CLIs automatically to suggest a sensible default on first run, enforce clear timeouts and actionable error messages when a provider is unavailable, unauthenticated, or fails, and ensure all providers share the same request/response contract and never receive unredacted raw transcripts.
```

---

### 005 — `standup-draft-and-formatting`
**Goal:** Generate the concise, honest 4-block standup draft ready to paste into Slack or Microsoft Teams.

**Draft `/speckit-specify` input:**
```text
Generate a concise, scannable daily standup draft structured into four blocks: (1) Completed yesterday, (2) Planned today, (3) Blockers, approvals or decisions needed within engineering mgmt, and (4) AI-specific note splitting what agents applied vs. what is pending human review (including ticketless investigations and discarded options). Enforce formatting and honesty rules: maximum 5–6 lines per block, group work by ticket rather than individual commits, preserve deterministic evidence labels, and mark any prose-only deduction with [inferred]. Support a configurable output language (e.g., English or Spanish) independent of the language used inside the AI sessions, a customizable block template, and two copy-ready output formats: Slack mrkdwn (*bold*, <url|label>) and Microsoft Teams Markdown (**bold**, [label](url)). Never auto-post; always return an editable draft.
```

---

### 006 — `local-web-ui`
**Goal:** Deliver the Windows-first <5 minute setup experience via a local CLI that launches a `127.0.0.1` interactive web UI.

**Draft `/speckit-specify` input:**
```text
Provide a Windows-first local CLI command that starts a localhost-only (127.0.0.1) web application and opens it in the user's default browser for the complete human-in-the-loop standup workflow. On first run, guide the user through selecting their workspace allowlist (from discovered local session roots), denylist exclusions, time window settings (working days, timezone, holidays), and LLM provider. Before every generation, display the matched sessions with per-session checkboxes so the user can uncheck any session, show which optional sources are active or skipped, and provide an expandable inspector showing the exact compacted and redacted payload that will be sent to the LLM. After generation, display the 4-block standup in an editable view with a Slack/Teams format toggle, language selector, one-click Copy to clipboard, and clear explanatory empty states (showing searched paths, window, and allowlist with in-place fixes whenever no sessions are found). Update the local last-generated timestamp only when the user generates a draft.
```

---

### 007 — `demo-mode`
**Goal:** Let anyone try the full app in under a minute with zero setup, power the demo video, and serve as an end-to-end test fixture.

**Draft `/speckit-specify` input:**
```text
Add a --demo mode that runs the full standup workflow end to end using bundled, anonymized synthetic data (Claude Code and Copilot CLI sessions, synthetic local Git state, and synthetic GitHub/Jira/calendar context) with zero user setup and without reading any real files from the user's machine. In demo mode, users can still interact with the workspace allowlist view, toggle individual synthetic sessions on or off, inspect the compacted and redacted payload, switch between Slack and Teams formatting and output languages, and generate/edit/copy a realistic 4-block standup (working offline with a deterministic mock response when no LLM provider is configured, or with the user's selected provider). Reuse the demo fixtures as the automated end-to-end verification suite.
```

---

### 008 — `optional-github-integration`
**Goal:** Optionally enrich the standup and deterministic heuristics with GitHub commits, PRs, and pending code reviews.

**Draft `/speckit-specify` input:**
```text
Add an optional GitHub data source plugin that enriches the standup within the active time window with pushed commits, opened/draft/merged pull requests, and pending PR reviews. Authenticate using the official simplest path: reuse an existing authenticated GitHub CLI (gh) session when available, or accept a user-supplied Personal Access Token stored securely in the OS credential store (Windows Credential Manager, macOS Keychain, or libsecret). Feed PR state (merged vs. open/draft) back into the deterministic heuristics so agent file edits in a merged PR are classified as "applied & validated" and edits in an open/draft PR as "applied, pending human review", and attach PR links to ticket-grouped items. Follow graceful degradation: if GitHub is not configured, unreachable, rate-limited, or has an expired token, generate the standup from available sources and clearly report that GitHub was skipped and why.
```

---

### 009 — `optional-jira-integration`
**Goal:** Optionally enrich ticket context, statuses, and blockers from Jira without ever storing credentials in plain text.

**Draft `/speckit-specify` input:**
```text
Add an optional Jira data source plugin that enriches the standup within the active time window with the user's moved, assigned, in-progress, and blocked tickets (including ticket titles, statuses, and direct links). Authenticate using Jira's official email + API Token mechanism, storing credentials strictly in the OS credential store (Windows Credential Manager, macOS Keychain, or libsecret) and providing a clear setup/test-connection flow in the local UI. Correlate Jira tickets with session and Git work items by ticket key so completed tickets inform "Completed yesterday", active tickets inform "Planned today", and flagged/blocked tickets inform "Blockers". Follow graceful degradation: if Jira is not configured or fails (e.g., expired token or network error), continue generating the standup from available sources and clearly show that Jira was skipped and why.
```

---

### 010 — `optional-outlook-calendar-integration`
**Goal:** Optionally enrich "Planned today" (and relevant yesterday context) with Outlook 365 meetings via Microsoft Graph (contingent on validating Microsoft Graph / Teams tenant access).

**Draft `/speckit-specify` input:**
```text
Add an optional Outlook 365 Calendar data source plugin using Microsoft Graph and official OAuth 2.0 authentication (Device Code Flow or PKCE with 127.0.0.1 redirect), storing tokens strictly in the OS credential store. Fetch the user's meetings for today (to enrich "Planned today" with key commitments) and the previous working day (as optional context), filtering out declined or all-day noise events where appropriate and keeping private/personal event titles safe by default. Provide a clear connect/disconnect and permission-status experience in the local UI. Follow graceful degradation: if Outlook 365 is not configured, if tenant admin consent blocks Microsoft Graph scopes, or if the OAuth token expires, continue generating the standup without Outlook calendar data and explain clearly why the source was skipped.
```

---

### 011 — `optional-google-calendar-integration`
**Goal:** Optionally enrich "Planned today" (and relevant yesterday context) with Google Calendar meetings as an independent optional plugin.

**Draft `/speckit-specify` input:**
```text
Add an optional Google Calendar data source plugin using the Google Calendar API and official OAuth 2.0 PKCE authentication with a localhost (127.0.0.1) redirect, storing tokens strictly in the OS credential store. Fetch the user's meetings for today (to enrich "Planned today" with key commitments) and the previous working day (as optional context), filtering out declined or all-day noise events where appropriate and keeping private/personal event titles safe by default. Provide a clear connect/disconnect and setup guide in the local UI. Follow graceful degradation: if Google Calendar is not configured, unreachable, or has an expired/revoked OAuth token, continue generating the standup without Google Calendar data and explain clearly why the source was skipped.
```
