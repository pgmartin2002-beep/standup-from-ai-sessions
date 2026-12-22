# ADR-003: Authentication Strategy for Optional Integrations

- **Status:** Accepted
- **Date:** 2026-12-21
- **Owners:** @seirg, @pgmartin2002-beep

## Context
In v1, only local AI sessions are required; local Git, GitHub, Jira, and Calendar are optional plugins. Authentication must follow the **official and simplest** mechanism for each service so users can connect what they need without IT bottlenecks or brittle workarounds.

## Options Considered
1. **OAuth everywhere**
   - *Pros:* Standard token lifecycle.
   - *Cons:* Requires registering and maintaining OAuth apps for Jira/GitHub and often triggers enterprise admin approval, violating the <5 min setup goal.
2. **Personal Tokens everywhere**
   - *Pros:* Simple for Jira/GitHub.
   - *Cons:* Google Calendar and Outlook 365 (Microsoft Graph) do not support static personal API tokens for calendar reads; OAuth is the official mechanism there.
3. **Per-source official simplest method**
   - *Pros:* Lowest friction per tool while staying 100% on official auth paths.
   - *Cons:* Slightly different setup instructions per integration in `README.md`.

## Decision
Use the **official and simplest authentication method per integration**, with all credentials stored locally and owned by the user:
- **Local Git:** No authentication required (reads local repo metadata via `git`).
- **GitHub:** Prefer already-authenticated official `gh` CLI (`gh auth token`); allow Personal Access Token (PAT) as fallback.
- **Jira:** Official Atlassian API Token + user email (for Cloud) or PAT (for Server/DC).
- **Calendar (Outlook 365 and Google Calendar, both in v1 per ADR-005):** Official OAuth 2.0 flow suited for local apps (Device Code Flow or PKCE with `127.0.0.1` redirect).

## Consequences
- Users can start in <5 minutes with AI sessions + local Git (zero auth) and enable GitHub, Jira, or Calendar incrementally.
- All tokens/secrets stay in local user storage (never committed, never sent to any third-party backend).
- `README.md` will include a short, copy-pasteable setup section for each optional integration.
