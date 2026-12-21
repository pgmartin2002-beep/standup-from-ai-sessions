# AGENTS.md

Instructions for AI coding agents (Claude Code, GitHub Copilot CLI, etc.) working on `standup-from-ai-sessions`.

## Workflow: Intent → ADR → Spec → Code
1. **Read `docs/intent.md` first** to align with scope, principles, and v1 boundaries.
2. **Check `docs/adr/`** before making architectural or stack choices; do not contradict accepted ADRs.
3. **Follow Spec-Driven Development (`specs/`):**
   - Never implement a feature without an approved spec in `specs/`.
   - Implement strictly against the spec's data contracts, edge cases, and acceptance criteria.
   - If a requirement is missing or ambiguous, update the spec first rather than guessing in code.
4. **Tests & fixtures:**
   - Every spec implementation must include automated tests in `tests/` covering its acceptance criteria and edge cases.
   - Use only anonymized synthetic data in `tests/fixtures/`—never commit real user session logs, tokens, or company-internal documents.

## Non-Negotiable Principles
- **Private by default:** Workspace allowlist first; redact secrets locally before any LLM call; always show a preview before generating.
- **Human in the loop:** Draft and copy only in v1—never auto-post to Slack/Teams.
- **Honest output:** Ground `AI-specific note` items in deterministic signals (tool calls, Git, PRs) and mark prose-only deductions as `[inferred]`.
- **Windows-first:** Ensure file paths, shell commands, and install steps work cleanly on Windows (`%USERPROFILE%`, backslashes, `COPILOT_HOME`).
