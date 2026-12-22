# Intent: standup-from-ai-sessions

## Purpose
Draft a developer's daily standup in ~30 seconds from the work they actually did, including work done with AI coding agents that leaves no trace in Jira or Git (investigation, discarded options, proposed refactors, architecture decisions). The user reviews, edits, and copies the draft into Slack or Teams.

## Context
- **Challenge:** "Pesadill_IA antes de Navidad" (233 Academy, Rebeldes IÁgiles). Build, without writing code by hand, an open-source GitHub app that is easy to install and genuinely useful day to day.
- **Company workflow ("minimal meetings"):** 1-week Scrumban cycles with synchronous standups 2 days/week and short, scannable written standups in Slack/Teams on the remaining days.
- **Existing alternatives:** Repos such as `aetheronhq/standup-zero` and `kennedyraju55/standup-generator` aggregate GitHub/Jira or manual task input (and in `standup-zero`'s case auto-post to Slack). Neither reads local AI coding sessions, distinguishes applied vs. pending-review agent work, or uses calendar context.

## What It Replaces
Writing the standup by hand every morning: scrolling back through Slack, Jira, Git history and AI agent conversations to remember what happened yesterday, and forgetting the ticketless work (investigations, discarded options, decisions) that only lived in an AI session.

## Differentiator
1. **Local AI sessions as the core source:** Reads Claude Code and GitHub Copilot CLI transcripts to capture ticketless and uncommitted work.
2. **Evidence-backed `AI-specific note`:** Splits what the agent applied vs. what is pending human review using deterministic signals (tool calls, local Git, PR state) instead of pure LLM guesswork.
3. **Private by default & local-first:** Workspace allowlist, local secret redaction, local pre-compaction, and a full preview of what will be sent before generation.
4. **Human in the loop:** Always produces an editable draft—never auto-posts to team channels.

## Target Users
- **Primary (v1):** A developer who uses Claude Code and/or GitHub Copilot CLI and writes daily async updates.
- **Secondary:** QA engineers or PMs who also work with these agents; without AI sessions they get value only once the optional sources are enabled.

Strictly a **personal productivity tool**, never a management, surveillance, or productivity-metrics tool.

## Output Format (4 Blocks)
1. **Completed yesterday:** Finished or advanced work, grouped by ticket, with links.
2. **Planned today:** Work in progress plus relevant calendar commitments.
3. **Blockers, approvals or decisions needed within engineering mgmt.**
4. **AI-specific note:** What the agent changed or proposed, split into applied vs. pending human review (including ticketless investigations/decisions).

### Formatting & Generation Rules
- Max 5–6 lines per block; concise and scannable.
- Group by ticket (not by individual commit).
- Mark anything deduced from text rather than hard signals with `[inferred]`.
- **Copy format selector:** Slack (`mrkdwn`: `*bold*`, `<url|label>`) and Microsoft Teams (Markdown: `**bold**`, `[label](url)`).
- **Configurable output language:** e.g., English or Spanish, independent of the language used inside the AI sessions.
- User always reviews and edits before copying.

### Example Output
```markdown
**Completed yesterday**
- PROJ-123 Login migration: PR #45 merged.
- PROJ-130 Reviewed 2 team PRs.

**Planned today**
- PROJ-134 Reporting endpoint (in progress).
- 11:00 Sync standup; 16:00 Product sync.

**Blockers / approvals / decisions (eng mgmt)**
- Budget approval for license X.
- Decision needed: shared staging environment.

**AI-specific note**
- Agent refactored the auth module (PR #45, applied & merged) and proposed rotating tokens (`[inferred]`, pending human review).
- Research session on report caching: ruled out Redis (no associated ticket, no code changes).
```

## Time Window
- **Default:** From the start of the previous working day until the start of today (so Monday morning covers Friday plus any weekend work, and post-holiday mornings don't return an empty standup).
- **Manual override:** Last 24h, 48h, 72h, or "since last generated standup" (v1 stores only the timestamp of the last generation locally, not the standup content; full history is post-v1).
- **Working days & timezone:** Configurable working days (e.g., part-time or 4-day weeks), timezone, and an optional list of holidays, so "previous working day" is computed correctly.
- **Temporal attribution:** Work is attributed by the timestamp of each message/tool call, not by session start, so sessions spanning midnight or several days only contribute what happened inside the window.
- **De-duplication:** The same work seen in several sessions or agents (e.g., Claude Code and Copilot CLI on the same branch) or in several sources (session + commit + PR) is merged into one item, grouped by ticket.

## Data Sources & Graceful Degradation
Only **local AI sessions** are required in v1. All other sources are optional plugins that enrich the draft when configured, keeping first-time setup under 5 minutes.

| Source | Role | v1 Status |
|---|---|---|
| **AI sessions (Claude Code, Copilot CLI)** | Ticketless work, decisions, proposals, `AI-specific note` | **Required (core)** |
| **Local Git** | Unpushed commits, dirty working tree, active branch names (derived from session workspaces) | Optional (zero-auth) |
| **GitHub** | Pushed commits, open/merged PRs, pending reviews | Optional |
| **Jira** | Tickets moved, assigned, blocked | Optional |
| **Calendar (Outlook 365 or Google)** | Meetings yesterday/today | Optional (one provider in v1) |

### Local AI Session Locations (Windows-first, cross-platform paths)
- **Claude Code:** JSONL transcripts in `%USERPROFILE%\.claude\projects\<project>\<session-id>.jsonl` (`~/.claude/projects/` on macOS/Linux) containing messages, tool calls, and results. Configurable path.
- **GitHub Copilot CLI:** Full history in `%USERPROFILE%\.copilot\session-state\<session-id>\events.jsonl` (alongside `workspace.yaml`, `plan.md`, checkpoints) plus SQLite index at `%USERPROFILE%\.copilot\session-store.db`. Respects `COPILOT_HOME`.
- **VS Code Copilot / other IDE agents:** Storage is IDE-specific; deferred to post-v1.

## Heuristics for "Applied vs. Pending Human Review"
Before calling the LLM, the app extracts deterministic signals locally from session tool calls, local Git, and (if enabled) GitHub:

| Category | Deterministic Signal |
|---|---|
| **Applied & validated** | Session contains file-editing tool calls (`edit`, `create`, `apply_patch`, `Write`) and those changes are merged: in a merged PR, or in a commit already on the remote default branch. |
| **Applied, pending human review** | Agent-edited files remain uncommitted (`git status` dirty), in local commits not yet pushed, or on a pushed branch that is not merged (with or without an open/draft PR). |
| **Proposed / research (not applied)** | Session has no file-editing tool calls (read/search/analysis only), or has a `plan.md` / task list with unchecked items. |
| **Prose-only suggestion (`[inferred]`)** | Recommendations appearing only in assistant prose (no file/git/PR signal). Always flagged `[inferred]` for user confirmation. |

## Privacy, Workspace Filtering & Local Compaction
- **Allowlist by default (workspaces to include):** On first run, the app discovers distinct `cwd` paths from local sessions and lets the user pick which work roots/repos to include (e.g., `C:\workspace\company\*`). Personal folders outside the allowlist are never read.
- **Subfolder exclusions (denylist):** Ability to exclude specific subfolders inside an allowed root.
- **Per-session preview:** Before generating, show the list of matched sessions with checkboxes so the user can uncheck any session.
- **Local pre-filtering & compaction:** Strip bulky tool outputs and noise from raw JSONL locally so generation stays under 30 seconds and avoids excessive token usage.
- **Secret redaction:** Automatically redact common secret patterns (API keys, tokens, passwords, private keys) locally before any external LLM call, and let the user inspect the exact payload being sent.
- **LLM choice (ADR-002):** By default, use the user's already-authenticated agent CLI (`copilot` or `claude`) in non-interactive mode, so no extra API key is needed and company licensing applies. Also support a user-supplied API key, or a local model (e.g., Ollama) for zero external data egress.
- **Local storage (Windows):** Settings in `%APPDATA%\standup-from-ai-sessions\` (XDG config dir on macOS/Linux); tokens in the OS credential store (Windows Credential Manager / macOS Keychain / libsecret), never in plain-text config or the repo.

## Empty States & Demo Mode
- **No sessions found / empty allowlist:** Explain why (paths searched, time window, allowlist) and offer to fix it in place: change paths, widen the window, or add a workspace root. Never show an empty draft without an explanation.
- **Optional source failing:** Generate the draft with what is available and show which source was skipped and why (e.g., expired token).
- **Demo mode (`--demo`):** Run the full flow on bundled synthetic sessions (Claude Code + Copilot CLI) and synthetic Git/Jira/calendar data, with no setup. Lets community voters try the app in under a minute without their own sessions, is used for the challenge video, and doubles as the end-to-end test fixture.

## Scope

### In Scope (v1)
- **Target OS:** Windows first (with clean README installation instructions anyone in the community can follow without friction).
- Read Claude Code and Copilot CLI sessions for the selected time window (default: previous working day).
- Workspace allowlist + denylist + per-session preview and toggle.
- Local secret redaction and JSONL compaction.
- Session-to-ticket matching (branch name, ticket key regex in prompts/commits, repo/workspace, timestamp).
- Optional enrichment from local Git, GitHub, Jira, and one Calendar provider (user-owned credentials).
- Generate, edit, and copy the 4-block draft in Slack or Teams format, in the user's chosen language, with a configurable template.
- Demo mode with bundled synthetic data.

### Later (Post-v1)
- macOS and Linux packaging/verification.
- VS Code Copilot sessions and other coding agents.
- Second calendar provider.
- **Microsoft Teams calls & chats (v2 priority):** Read the user's ad-hoc Teams calls that were not scheduled in the calendar (e.g., "You talked with Pedro for 45 minutes") via Microsoft Graph (call records are only available to tenant-wide applications, so the user's own chat call events are the option to validate first), and optionally meeting transcripts or recaps where the tenant allows it. The app does not decide on its own: it asks the user guiding questions ("What was it about? Should it go into today's standup?") and suggests a line for the right block only if the user confirms. Same privacy rules apply: opt-in, local processing, preview before any LLM call.
- **Standup coaching suggestions (v2):** Point out gaps or vague items in the draft (e.g., a long untracked call, a blocker with no owner, a ticket with no update in days) and ask questions to improve the daily.
- Direct posting to Slack/Teams (opt-in after preview).
- Standup history and shareable team templates.

### Out of Scope
- Productivity metrics, management dashboards, or team monitoring.
- Unattended auto-posting without human review.

## Principles
- **Private by default:** Allowlist workspaces, redact and compact locally, and show the exact data before generating.
- **Human in the loop:** Always a draft, never an automatic post.
- **Honest output:** Ground claims in tool/Git/PR signals and flag anything inferred.
- **Open & accessible:** Public GitHub repo, MIT-style license, and a clear README to install and connect each optional source.

## Success Criteria
- A Windows user can install and get a usable draft in **under 5 minutes of setup** (using only local AI sessions) and **under 30 seconds per run**.
- The `AI-specific note` surfaces at least one real item per day that Jira and Git alone would miss.
- Works reliably with real sessions from both Claude Code and GitHub Copilot CLI, including Mondays/post-holiday gaps.
- Another community member can install and use it from the README alone.

## Risks
- **Undocumented transcript formats:** Claude Code and Copilot CLI JSONL formats are not public contracts and can change between releases. Mitigation: versioned parsers per agent with synthetic fixtures per known format version; unknown formats or fields are skipped with a visible warning instead of failing the whole run.
- **Company policy:** Some tenants may forbid sending work context to any LLM other than the approved one, or block Graph scopes (calendar, Teams calls). Mitigation: ADR-004 pipeline and per-source opt-in.
- **Calendar/Teams admin consent:** Microsoft Graph scopes may require tenant admin approval, which can break the <5 minute setup. Mitigation: these sources stay optional and the app works fully without them.

## Open Decisions (Tracked as ADRs)
1. **Packaging / UI shell for Windows v1:** Accepted in [`docs/adr/001-windows-packaging-and-ui.md`](adr/001-windows-packaging-and-ui.md) (Python local CLI + FastAPI `127.0.0.1` server + lightweight static HTML/Vanilla JS UI).
2. **Default LLM provider:** Accepted in [`docs/adr/002-llm-provider-strategy.md`](adr/002-llm-provider-strategy.md) (selectable provider adapter: authenticated agent CLI like Copilot CLI / Claude Code, direct API key, or local Ollama).
3. **Auth for optional integrations:** Accepted in [`docs/adr/003-integration-authentication.md`](adr/003-integration-authentication.md) (official & simplest per source: local Git no-auth, `gh`/PAT for GitHub, API Token for Jira, OAuth 2.0 for Calendar).
4. **Company policy alignment:** Accepted in [`docs/adr/004-company-policy-and-session-privacy.md`](adr/004-company-policy-and-session-privacy.md) (company-approved LLM provider + local allowlist, compaction, secret redaction, and mandatory preview).
5. **Calendar providers (Outlook 365 vs. Google Calendar):** Pending ADR-005. Because Microsoft Graph (Outlook 365 / Teams) and Google Calendar have fundamentally different auth, APIs, and tenant-consent requirements, they are **two separate optional plugins/specs**, and only one ships in v1 (ADR-005 decides which); Outlook 365 depends on calendar consent in the user's tenant, not on the Teams integration, which will reuse its Microsoft Graph connection.

## Repository
- **Name:** `standup-from-ai-sessions`
- **Description:** Daily standup generator that reads your local AI coding sessions (Claude Code, Copilot CLI), plus optional Git, GitHub, Jira, and calendar context, and drafts Yesterday / Today / Blockers / AI note ready to paste into Slack or Teams.
