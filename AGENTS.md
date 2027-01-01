# AGENTS.md

Instructions for AI coding agents (Claude Code, GitHub Copilot CLI, etc.) working on `standup-from-ai-sessions`.

## Workflow: Intent → ADR → GitHub Spec Kit (SDD) → Code
1. **Read `docs/intent.md` first** to align with scope, principles, and v1 boundaries.
2. **Check `docs/adr/`** before making architectural or stack choices; do not contradict accepted ADRs.
3. **Follow GitHub Spec Kit (`.specify/`, with the same skills installed for GitHub Copilot in `.github/skills/speckit-*` and for Claude Code in `.claude/skills/speckit-*`):**
   - Always invoke the official GitHub Spec Kit skills (`speckit-specify`, `speckit-clarify`, `speckit-plan`, `speckit-tasks`, `speckit-analyze`, `speckit-implement`, `speckit-converge`) so they resolve templates, create the `specs/NNN-.../` directories, update `.specify/feature.json`, and generate all required artifacts—never hand-craft spec folders or bypass the skills.
   - Keep `.specify/memory/constitution.md` aligned with `docs/intent.md` via `/speckit-constitution`.
   - Before running `speckit-specify` for a numbered spec, read its **Draft `/speckit-specify` input** in `docs/specs-roadmap.md` and pass that text as the feature description input.
   - For each feature, run the official Spec Kit flow: `/speckit-specify` → (optional `/speckit-clarify`) → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement` → `/speckit-converge`.
   - Never implement a feature without a Spec Kit specification under `specs/`.
4. **Tests & fixtures:**
   - Every spec implementation must include automated tests in `tests/` covering its acceptance criteria and edge cases.
   - Use only anonymized synthetic data in `tests/fixtures/`—never commit real user session logs, tokens, or company-internal documents.
5. **Project logbook (`docs/logbook.md`):**
   - Check the latest entries in `docs/logbook.md` when starting work to stay aligned with teammates and other agents.
   - Append a concise entry to `docs/logbook.md` after completing meaningful milestones (ADR decisions, Spec Kit phases, feature implementations, or roadmap changes)—do not log trivial micro-edits.
6. **Git workflow (branches & PRs):**
   - Always make changes on a dedicated branch, push that branch to `origin`, and open a Pull Request to merge into `main`.
   - **Never push directly to `main`.**

## Non-Negotiable Principles
- **Private by default:** Workspace allowlist first; redact secrets locally before any LLM call; always show a preview before generating.
- **Human in the loop:** Draft and copy only in v1—never auto-post to Slack/Teams.
- **Honest output:** Ground `AI-specific note` items in deterministic signals (tool calls, Git, PRs) and mark prose-only deductions as `[inferred]`.
- **Windows-first:** Ensure file paths, shell commands, and install steps work cleanly on Windows (`%USERPROFILE%`, backslashes, `COPILOT_HOME`).
