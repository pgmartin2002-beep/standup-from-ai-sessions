# ADR-001: Windows-First Packaging and Local Web UI

- **Status:** Proposed
- **Date:** 2026-12-21
- **Owners:** @seirg, @pgmartin2002-beep

## Context
From `docs/intent.md`, v1 must:
- Work cleanly on Windows first.
- Be installable and usable by any community member in under 5 minutes from the `README.md` alone.
- Read local AI session files (`%USERPROFILE%\.claude\projects\`, `%USERPROFILE%\.copilot\session-state\`) and local Git repositories.
- Provide an interactive preview/edit/copy UI (workspace allowlist, session checkboxes, payload preview, 4-block draft editor, Slack/Teams copy toggle).
- Be built without hand-writing code (AI-generated via Spec Kit).

## Options Considered
1. **Local CLI + `localhost` Web UI (`127.0.0.1`)**
   - *Pros:* Zero native compilation or code-signing issues (no Windows SmartScreen warnings); single command launch opens the user's browser; backend has full local filesystem and `git` access; fast iteration with AI coding agents; trivial cross-platform path later.
   - *Cons:* Requires a lightweight runtime (Node.js or Python) already common on developer machines.
2. **Native Desktop Shell (Electron / Tauri)**
   - *Pros:* Standalone `.exe`/`.msi` window without opening a browser tab.
   - *Cons:* Heavy build pipeline, Windows installer signing/SmartScreen friction, higher complexity for v1 and slower setup for contributors.
3. **Browser Extension Only**
   - *Pros:* Easy distribution.
   - *Cons:* Cannot directly read `%USERPROFILE%\.claude\` or `%USERPROFILE%\.copilot\` without a separate local native host.

## Decision
Use a **local CLI + `127.0.0.1` Web UI** for v1:
- Running one command starts a local-only HTTP server bound strictly to `127.0.0.1` (random or configurable port) and opens the default browser.
- All file reading, compaction, secret redaction, and Git inspection happen in the local backend.
- **Runtime choice to confirm during PR review:** Node.js/TypeScript (`npx`) vs. Python (`uvx`/`pip`).

## Consequences
- Meets the <5 minute install goal on Windows with minimal friction.
- Leaves the door open to wrap the same web UI in Tauri/Electron post-v1 if users ever want a standalone desktop binary.
- All v1 specs (`specs/`) will target a clean local HTTP API + lightweight frontend.
