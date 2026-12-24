# Feature Specification: Standup Draft Generation and Formatting

**Feature Branch**: `005-standup-draft-and-formatting`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Generate a concise, scannable daily standup draft structured into four blocks: (1) Completed yesterday, (2) Planned today, (3) Blockers, approvals or decisions needed within engineering mgmt, and (4) AI-specific note splitting what agents applied vs. what is pending human review (including ticketless investigations and discarded options). With only AI sessions available, propose "Planned today" from unchecked plan items and unfinished branches, and "Blockers" only from explicit statements in the sessions, marked [inferred]; when there is no evidence for a block, leave it empty with a short question for the user instead of inventing content. Enforce formatting and honesty rules: maximum 5–6 lines per block, group work by ticket rather than individual commits, preserve deterministic evidence labels, and mark any prose-only deduction with [inferred]. Support a configurable output language (e.g., English or Spanish) independent of the language used inside the AI sessions, a customizable block template, and two copy-ready output formats: Slack mrkdwn (*bold*, <url|label>) and Microsoft Teams Markdown (**bold**, [label](url)). Never auto-post; always return an editable draft."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Generate Evidence-Backed Four-Block Standup Draft (Priority: P1)

A developer who has reviewed and confirmed their redacted session and signal summary requests a daily standup draft. The system produces a concise, scannable, editable draft organized into four distinct blocks: (1) Completed yesterday, (2) Planned today, (3) Blockers, approvals or decisions needed within engineering mgmt, and (4) AI-specific note splitting what agents applied from what is pending human review, including ticketless investigations and discarded options.

**Why this priority**: Generating the four-block, evidence-backed standup draft is the core value proposition of the entire product. Every downstream experience (copying, editing, UI preview) depends on this draft being accurate, concise, and honest.

**Independent Test**: Provide a synthetic redacted payload containing mixed ticketed work, ticketless research sessions, discarded options, deterministic evidence classifications, and prose-only suggestions; run standup generation and verify all four blocks are present, grouped by ticket, capped at 6 lines per block, preserve deterministic evidence labels, flag prose-only deductions with `[inferred]`, and return an editable draft without posting anywhere.

**Acceptance Scenarios**:

1. **Given** a confirmed redacted payload with completed ticketed work across multiple commits and sessions, **When** the user generates a standup draft, **Then** the "Completed yesterday" block groups related commits and sessions under a single concise item per ticket rather than listing individual commits.
2. **Given** a confirmed redacted payload containing agent file edits that were merged, agent edits still uncommitted or on an unmerged branch, a read-only research session with discarded options, and a prose-only recommendation, **When** the user generates a standup draft, **Then** the "AI-specific note" block clearly distinguishes what agents applied (validated vs. pending human review) from ticketless investigations/discarded options and marks prose-only deductions with `[inferred]`.
3. **Given** a payload with more than 6 distinct candidate items for any single block, **When** the standup draft is generated, **Then** each block contains at most 6 lines while preserving the highest-priority or grouped work.
4. **Given** a generated standup draft, **When** generation completes, **Then** the system returns an editable draft to the user and never transmits or posts the draft to Slack, Microsoft Teams, or any external messaging channel.

---

### User Story 2 - Honest Handling of Sparse Sources and Empty Blocks (Priority: P1)

A developer running with only local AI sessions enabled (no optional GitHub, Jira, or calendar integrations) generates a standup draft. The system proposes "Planned today" items only from real unfinished signals (unchecked plan items and unfinished branches), proposes "Blockers" only when explicit blocker, approval, or decision statements appear in the sessions (marked `[inferred]`), and leaves any block with no supporting evidence empty of fabricated items—displaying a short guiding question for the user instead.

**Why this priority**: Honesty and trust are non-negotiable product principles. Developers must be able to rely on the draft out of the box with only local AI sessions, without having to hunt for hallucinated plans or invented blockers.

**Independent Test**: Provide a synthetic redacted payload containing only local AI session data (with unchecked plan items, an unfinished branch, and zero blocker statements); generate a draft and verify "Planned today" reflects the real unfinished signals, "Blockers" contains no invented items and displays a short guiding question for the user, and any session-derived blocker statement is marked `[inferred]`.

**Acceptance Scenarios**:

1. **Given** a payload with only local AI sessions containing unchecked plan items and an active unfinished branch, **When** the user generates a standup draft, **Then** "Planned today" proposes items grounded in those unchecked plan items and unfinished branches.
2. **Given** a payload with only local AI sessions where the user explicitly stated a blocker or pending engineering management decision, **When** the user generates a standup draft, **Then** that item appears in the "Blockers" block and is marked `[inferred]`.
3. **Given** a payload with no evidence for one or more blocks (for example, no blockers mentioned and no unfinished work), **When** the user generates a standup draft, **Then** each evidence-free block contains zero fabricated bullet items and instead presents a short guiding question prompting the user to fill it in if needed.
4. **Given** a payload where deterministic signals classify an agent change as "applied, pending human review" or "proposed / research", **When** the standup draft is finalized, **Then** the system preserves those deterministic classifications and never upgrades a prose-only or unmerged item to "applied & validated".

---

### User Story 3 - Copy-Ready Formatting for Slack and Microsoft Teams (Priority: P2)

A developer wants to paste the generated standup into either Slack or Microsoft Teams. The system formats the editable draft into copy-ready Slack `mrkdwn` (`*bold*`, `<url|label>`) or Microsoft Teams Markdown (`**bold**`, `[label](url)`), allowing the user to switch between formats cleanly and edit the resulting text before copying.

**Why this priority**: Teams and Slack use incompatible bold and link syntax. Providing native, copy-ready formatting for both eliminates manual reformatting every morning and fulfills the sub-30-second standup goal.

**Independent Test**: Take a structured standup draft containing block headings, bullet items, ticket links, and `[inferred]` markers; render it in Slack format and in Teams format and verify bold headings, link syntax, bullet structure, and preserved content without re-invoking the language model.

**Acceptance Scenarios**:

1. **Given** a generated standup draft with links and four block headings, **When** formatted for Slack, **Then** headings use Slack bold syntax (`*Heading*`) and links use Slack link syntax (`<url|label>`).
2. **Given** the same generated standup draft, **When** formatted for Microsoft Teams, **Then** headings use Markdown bold syntax (`**Heading**`) and links use Markdown link syntax (`[label](url)`).
3. **Given** a generated standup draft, **When** the user switches between Slack and Microsoft Teams output formats, **Then** the formatted text updates immediately without requiring a new language model generation call.

---

### User Story 4 - Configurable Output Language Independent of Session Language (Priority: P2)

A developer works in AI sessions written in one language (or a mix of languages, such as Spanish prompts with English code and commit messages) and wants their daily standup written in a chosen output language (for example, English or Spanish). The system generates block headings, bullet summaries, and empty-block guiding questions in the selected output language regardless of the input session language.

**Why this priority**: Many engineering teams write standups in English while developers prompt AI agents in their native language (or vice versa). Decoupling output language from session language makes the tool immediately usable for international teams.

**Independent Test**: Provide a synthetic session payload written in Spanish and generate a draft with output language set to English (and vice versa with English sessions and Spanish output); verify headings, summaries, and empty-block guiding questions are produced in the requested output language while preserving ticket keys and `[inferred]` markers.

**Acceptance Scenarios**:

1. **Given** AI sessions written primarily in Spanish and the output language configured to English, **When** the user generates a standup draft, **Then** all four block headings, item summaries, and any empty-block guiding questions are written in English while preserving exact ticket identifiers and `[inferred]` markers.
2. **Given** AI sessions written in English and the output language configured to Spanish, **When** the user generates a standup draft, **Then** all four block headings, item summaries, and any empty-block guiding questions are written in Spanish while preserving exact ticket identifiers and `[inferred]` markers.
3. **Given** no explicit language preference has been configured by the user, **When** the user generates a standup draft, **Then** the system defaults to English.

---

### User Story 5 - Customizable Block Template (Priority: P3)

A developer whose team prefers slightly different standup headings, block order, or an optional header/footer customizes the standup template. The system applies the custom template when rendering drafts while preserving all four blocks and honesty rules, and lets the user restore the default template at any time.

**Why this priority**: Different teams have slight variations in standup headings or ordering. Supporting a customizable template increases adoption without compromising the core four-block honesty contract.

**Independent Test**: Configure a custom template with renamed headings, a custom block order, and an optional header; render a draft in both Slack and Teams formats and verify the custom layout is applied, then reset to default and verify the standard four-block template is restored.

**Acceptance Scenarios**:

1. **Given** a user-configured template with custom headings for the four blocks and a custom block order, **When** a standup draft is rendered, **Then** the output uses the custom headings and order in both Slack and Teams formats.
2. **Given** a custom template that omits one of the four required blocks or provides an empty heading, **When** the user attempts to save or apply it, **Then** the system rejects the invalid template with a clear error message and leaves the active valid template intact.
3. **Given** a customized template is active, **When** the user resets to defaults, **Then** the standard four-block headings and order are restored.

---

### Edge Cases

- **Block overflow (>6 items)**: When input signals contain more than 6 items for a single block, the system MUST condense or cap the block at a maximum of 6 lines rather than overflowing the standup.
- **All blocks empty**: When a confirmed payload contains no actionable work, no unfinished items, no blockers, and no agent activity, all four blocks MUST render empty of fabricated bullets with their short guiding questions.
- **Ticketless work**: Investigations, refactors, or discarded options with no associated ticket key MUST still be represented cleanly (especially in `AI-specific note`) without inventing placeholder ticket keys.
- **Malformed or missing links**: Items with missing, empty, or invalid URLs MUST render their human-readable label as plain text rather than broken `<|label>` or `[label]()` markup; valid URLs with special characters MUST be safely formatted for the target platform.
- **Deterministic label tampering**: If the language model omits a deterministic evidence classification or attempts to present a prose-only or unmerged change as "applied & validated", post-generation validation MUST enforce the deterministic evidence labels and `[inferred]` markers.
- **Mixed-language input**: Sessions mixing multiple languages (e.g., Spanish conversation, English commit messages, technical identifiers) MUST produce coherent prose in the single configured output language without translating code identifiers, branch names, or ticket keys.
- **Incomplete or failed generation**: If the language model returns an invalid or incomplete structured response, the system MUST report a clear error to the user rather than returning a partially fabricated draft.
- **User manual edits**: Once a draft is returned to the user, any manual edits the user makes MUST be preserved as-is for copying and never overwritten automatically.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST generate a daily standup draft structured into exactly four blocks:
  1. Completed yesterday
  2. Planned today
  3. Blockers, approvals or decisions needed within engineering mgmt
  4. AI-specific note
- **FR-002**: The "AI-specific note" block MUST distinguish between work agents applied (separating applied & validated from applied, pending human review) and work not applied (proposed/research, ticketless investigations, discarded options, and prose-only suggestions).
- **FR-003**: System MUST group related work by ticket identifier rather than listing individual commits or raw session entries, merging overlapping work from multiple sessions, agents, or sources into a single concise item per ticket.
- **FR-004**: System MUST enforce a concise length ceiling of at most 6 lines per block (targeting 5–6 lines maximum) across all four blocks.
- **FR-005**: System MUST preserve deterministic evidence labels derived from local signals (`applied & validated`, `applied pending human review`, `proposed/research`, `prose-only`) and MUST NOT allow model output to upgrade a lower-certainty signal to a higher-certainty label.
- **FR-006**: System MUST mark every prose-only deduction—including any blocker, approval, decision, or recommendation inferred solely from session text—with the `[inferred]` marker.
- **FR-007**: When only local AI sessions are available, the system MUST derive "Planned today" proposals exclusively from real unfinished signals (such as unchecked plan items and unfinished branches) and MUST derive "Blockers" exclusively from explicit blocker, approval, or decision statements in the sessions (marked `[inferred]`).
- **FR-008**: When there is no supporting evidence for a block, the system MUST leave that block free of fabricated bullet items and MUST include a short guiding question for the user (in the configured output language) prompting them to add content if applicable.
- **FR-009**: System MUST support a configurable output language (including English and Spanish, as well as any user-specified language) independent of the language used inside the AI sessions, defaulting to English when not configured.
- **FR-010**: System MUST localize block headings (when using the default template), item prose, and empty-block guiding questions into the configured output language while preserving exact ticket keys, branch/code identifiers, URLs, and the `[inferred]` marker.
- **FR-011**: System MUST render any generated standup draft into two copy-ready output formats:
  - Slack `mrkdwn`: `*bold*` for headings/emphasis and `<url|label>` for links.
  - Microsoft Teams Markdown: `**bold**` for headings/emphasis and `[label](url)` for links.
- **FR-012**: Switching between Slack `mrkdwn` and Microsoft Teams Markdown MUST re-render deterministically from the structured standup draft without invoking the language model again.
- **FR-013**: System MUST support a customizable block template allowing users to configure block headings, block display order, and optional header/footer text, while requiring all four blocks to remain present and providing a reset-to-default capability.
- **FR-014**: System MUST validate custom templates before saving or applying them and reject templates with missing blocks or empty headings with an actionable error message.
- **FR-015**: System MUST build a strict, consistent generation prompt and structured output contract so draft quality, block structure, and honesty rules remain consistent across all supported LLM providers.
- **FR-016**: System MUST NEVER auto-post generated standups to Slack, Microsoft Teams, or any external channel; it MUST always return an editable draft for human review and manual copy.
- **FR-017**: System MUST record only the timestamp of the last successful standup generation (supporting the "since last generated standup" time window) and MUST NOT persist generated standup text to disk by default.
- **FR-018**: System MUST safely handle missing or malformed item URLs by rendering plain text labels instead of broken link syntax in both Slack and Teams formats.

### Key Entities *(include if feature involves data)*

- **Standup Draft**: The complete editable output of a generation run, containing the four structured blocks, metadata about the generation (output language, active template, generation timestamp), and rendered copy-ready text.
- **Draft Block**: One of the four logical sections (`completed_yesterday`, `planned_today`, `blockers`, `ai_note`), containing its display heading, an ordered list of at most 6 Draft Items, and an optional empty-state guiding question when the item list is empty.
- **Draft Item**: A single scannable line inside a Draft Block, containing concise summary text, optional ticket identifier, optional link (label + URL), optional deterministic Evidence Label, and an `inferred` indicator when deduced from prose alone.
- **Evidence Label**: A deterministic certainty classification carried from local signal extraction (`applied_validated`, `applied_pending_review`, `proposed_research`, `prose_only`) used primarily in the `AI-specific note` block.
- **Output Format**: Target copy-ready rendering mode: `slack` (Slack `mrkdwn`) or `teams` (Microsoft Teams Markdown).
- **Standup Template**: User-customizable presentation configuration defining custom headings per block, block display order, and optional header/footer lines, with a built-in default template.
- **Generation Options**: User-selected parameters for a generation run, including target output language, target output format, and active Standup Template.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of generated drafts contain all four required blocks and respect the maximum ceiling of 6 lines per block across synthetic test suites covering sparse, typical, and heavy workloads.
- **SC-002**: 100% of deterministic evidence labels from local signals are preserved without unauthorized certainty upgrades, and 100% of prose-only deductions carry the `[inferred]` marker.
- **SC-003**: 100% of evidence-free blocks contain zero fabricated bullet items and display a short guiding question in the configured output language.
- **SC-004**: 100% of Slack `mrkdwn` and Microsoft Teams Markdown renderings produce valid platform-specific bold and link syntax, and switching formats completes instantaneously (under 50 milliseconds) without calling any LLM provider.
- **SC-005**: Cross-language generation (e.g., Spanish sessions → English draft and English sessions → Spanish draft) produces headings, summaries, and guiding questions in the requested output language while preserving 100% of ticket keys and `[inferred]` markers.
- **SC-006**: Zero network calls to Slack, Microsoft Teams, or any external posting API ever occur during draft generation or formatting; the output is always an editable draft ready for manual copy.

## Assumptions

- **Upstream inputs**: Confirmed redacted session payloads and deterministic local signals (including ticket matching, unchecked plan items, unfinished branches, and evidence classifications) are provided by prior pipeline stages (Specs 001–003), and model invocation is handled by the pluggable LLM provider layer (Spec 004).
- **`[inferred]` marker consistency**: The `[inferred]` tag is kept in its exact bracketed English form across all output languages so automated checks, teams, and users can scan for inferred items reliably.
- **Line cap behavior**: The 5–6 line guideline is enforced as a hard maximum of 6 lines per block, with prompts instructing the model to target 5 lines or fewer and deterministic post-processing capping any overflow at 6 lines.
- **Default language**: English (`en`) is the default output language when the user has not configured a preference; Spanish (`es`) has built-in localized default headings and empty-block guiding questions, and any other user-specified language is supported via language instructions to the model.
- **No draft persistence in v1**: Consistent with the project constitution, only the timestamp of the last generation is persisted locally; standup history and team-shared templates are deferred to post-v1.
- **Custom template storage**: User template preferences are stored locally alongside existing user settings (never containing secrets or standup content).
