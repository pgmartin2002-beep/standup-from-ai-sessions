# Changelog

All notable changes to `standup-from-ai-sessions` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Upcoming optional integrations: GitHub (Spec 009), Jira (Spec 010), Outlook 365 Calendar (Spec 011), and Google Calendar (Spec 012).

## [0.1.0] - 2026-12-24

### Added
- **Local AI session ingestion (Windows-first):** Reads Claude Code (`%USERPROFILE%\.claude\projects\`) and GitHub Copilot CLI (`%USERPROFILE%\.copilot\session-state\`, honoring `COPILOT_HOME`) with configurable working-day time windows (`previous_working_day`, `24h`, `48h`, `72h`, `since_last_generated`).
- **Private-by-default pipeline:** Workspace allowlist/denylist filtering, local transcript compaction, and secret redaction before any LLM call.
- **Local Git & deterministic evidence signals:** Inspects local Git repositories (read-only) to classify AI-assisted work into applied & validated, applied pending human review, proposed/research, or prose-only (`[inferred]`), with ticket matching and cross-session de-duplication.
- **Pluggable LLM providers:** Supports authenticated Copilot CLI, Claude CLI, direct API keys stored in Windows Credential Manager, and local Ollama models.
- **4-block standup drafting & formatting:** Generates editable drafts (Completed yesterday, Planned today, Blockers/approvals/decisions, AI-specific note) formatted for Slack `mrkdwn` or Microsoft Teams Markdown in your chosen language.
- **Local `127.0.0.1` Web UI & Demo Mode:** Single-command `standup-ai` launcher with per-launch security token, session checkboxes, redacted payload preview, draft editor, one-click copy, and zero-setup `standup-ai --demo` mode with bundled anonymized synthetic data.
- **Windows packaging, CI, and release automation:** Single-command Windows install/update/uninstall documentation, `standup-ai --version`, runtime prerequisite check, Windows GitHub Actions CI on every pull request, and tagged release publishing.
