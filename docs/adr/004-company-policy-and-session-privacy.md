# ADR-004: Company Policy Alignment and Session Privacy

- **Status:** Accepted
- **Date:** 2026-12-21
- **Owners:** @seirg, @pgmartin2002-beep

## Context
Reading local AI coding session transcripts raises legitimate privacy and corporate-compliance questions:
- A developer's machine may contain both work and personal projects.
- Raw JSONL transcripts can contain large tool outputs, internal URLs, or accidental secrets.
- Enterprise environments restrict which LLM providers may receive work context (e.g., GitHub Copilot is officially approved in the company).

## Options Considered
1. **Send raw transcripts to an arbitrary external LLM**
   - *Pros:* None beyond minimal code.
   - *Cons:* High risk of leaking personal projects, secrets, or violating company AI governance.
2. **Local-first filtering + company-approved LLM provider**
   - *Pros:* Keeps personal folders out by default, strips secrets and bulky outputs locally, lets the user review the exact payload, and routes synthesis exclusively through the user's/company's approved LLM (e.g., GitHub Copilot CLI) or local Ollama.
   - *Cons:* Requires a local compaction and redaction pipeline before generation.

## Decision
Enforce a **defense-in-depth local privacy pipeline** aligned with enterprise AI usage:
1. **Approved LLM alignment:** Users select their company-approved LLM provider (e.g., GitHub Copilot CLI where Copilot is official, or local Ollama) as the sole synthesis target—even when reading sessions produced across different local agents.
2. **Workspace allowlist by default:** Only sessions whose `cwd` matches user-approved workspace roots are scanned; subfolders can be explicitly excluded (denylist).
3. **Local compaction & secret redaction:** Raw JSONL transcripts are compacted locally (keeping intent, file changes, tool outcomes, and git/PR signals; dropping raw command dumps) and scrubbed for common secret patterns before leaving the local process.
4. **Mandatory human preview:** Before any LLM call, the UI shows the selected sessions and exact redacted summary payload so the user can uncheck or edit items.
5. **Personal-only boundary:** No telemetry, no central server, no manager reporting.

## Consequences
- Safe to adopt in enterprise settings where Copilot (or Claude) is officially sanctioned.
- Privacy and redaction become first-class requirements in the Spec Kit constitution and feature specs, verified with synthetic secret-leak fixtures in `tests/fixtures/`.
