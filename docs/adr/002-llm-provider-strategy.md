# ADR-002: Selectable LLM Provider Strategy

- **Status:** Accepted
- **Date:** 2026-12-21
- **Owners:** @seirg, @pgmartin2002-beep

## Context
Users and teammates use different AI tools as their primary/approved coding agent (e.g., GitHub Copilot CLI in enterprise environments, Claude Code, Codex, or local models). Requiring a single vendor API key creates onboarding friction and may conflict with company AI policies.

## Options Considered
1. **Single hardcoded API provider (e.g., OpenAI only)**
   - *Pros:* Simple implementation.
   - *Cons:* Forces users to buy/configure an extra API key; blocks enterprise users who only have Copilot or Claude approved.
2. **Local model only (Ollama)**
   - *Pros:* Zero external egress.
   - *Cons:* Heavy model downloads break the <5 minute setup criterion and struggle on standard corporate laptops.
3. **Pluggable Provider Adapter (Agent CLI + Direct API + Local Ollama)**
   - *Pros:* Works out of the box with the user's already-authenticated official agent CLI (`copilot` or `claude`), while also supporting direct API keys and local Ollama for offline privacy.
   - *Cons:* Requires defining a small common provider interface (`generateStandup(payload, options)`).

## Decision
Implement a **selectable LLM provider adapter** configured during first-run setup (and changeable in settings), with three supported modes:
1. **Authenticated Agent CLI (recommended default):** Invoke the user's chosen local CLI (`copilot` or `claude`) in non-interactive mode with the locally compacted, secret-redacted payload. No extra API keys required; inherits existing enterprise licensing and governance.
2. **Direct API Key:** Support standard user-owned API keys (e.g., GitHub Models, OpenAI, Anthropic) for community users who prefer direct API calls.
3. **Local Model (Ollama):** Optional zero-egress backend for users who want 100% offline generation.

## Consequences
- Both teammates can use their preferred/approved agent (`copilot` vs. `claude`) on the exact same codebase and session readers.
- Even if a session was created by another agent, the user's chosen/company-approved LLM performs the final standup synthesis.
- Generation specs must define a strict prompt + structured output contract so quality stays consistent across providers.
