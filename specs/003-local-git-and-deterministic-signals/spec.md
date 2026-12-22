# Feature Specification: Local Git Inspection and Deterministic Signals

**Feature Branch**: `003-local-git-and-deterministic-signals`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Enrich compacted AI sessions with deterministic local signals and zero-auth local Git inspection for each allowed session workspace. Inspect local Git repositories to detect active branch names, dirty working trees, uncommitted edits, and unpushed local commits within the time window, gracefully handling non-Git folders or missing git metadata. Classify agent activity into deterministic evidence categories: (1) applied & validated (file-editing tool calls such as edit/create/apply_patch/Write whose changes are merged: already on the remote default branch, or in a merged PR when GitHub is connected), (2) applied, pending human review (agent-edited files remain uncommitted, in unpushed local commits, or on a pushed branch that is not merged), (3) proposed or research not applied (read/search/analysis-only sessions or plan/task lists with unchecked items), and (4) prose-only suggestions that must be flagged [inferred]. Match sessions and local commits to ticket keys using branch names, ticket key patterns in prompts/commits, workspace/repo, and timestamps, and de-duplicate overlapping work across multiple sessions or agents (e.g., Claude Code and Copilot CLI on the same branch) into unified ticket-grouped work items. Local Git is optional: when it is disabled or unavailable, never claim that work was validated. Define the shared contract that every optional source implements (results, status, and skip reason)."

## Clarifications

### Session 2026-12-22

- Q: Should local Git commit inspection filter commits to only the user's own Git author identity, or include all commits on the branch within the time window? → A: Filter commits to the repo's configured `user.email` (falling back to `user.name` if email is unset; if neither is set, include commits with a warning).
- Q: When scanning local Git commit history within the time window, should the system inspect only the currently checked-out branch (`HEAD`) or all local branches plus the remote default branch reference? → A: Inspect `HEAD` for active branch and dirty/uncommitted state, and scan in-window commits across all local branches plus the remote default branch reference (e.g., `origin/main`).
- Q: How should deterministic enrichment distinguish `proposed / research (not applied)` from `prose-only suggestion [inferred]` before any LLM call runs? → A: Classify non-editing sessions with read/search/analysis tool calls or unchecked plan/task lists as `proposed / research (not applied)`, and classify sessions with zero tool calls, zero plan artifacts, and zero Git signals as `prose-only suggestion` flagged `[inferred]` (leaving prose-only suggestions extracted from mixed sessions to be flagged `[inferred]` during LLM synthesis in Spec 005).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Classify Agent Activity from Deterministic Signals and Local Git (Priority: P1)

As a developer preparing my daily standup, I want the system to inspect my allowed session workspaces with zero-auth local Git and combine that with each session's recorded tool calls so that my `AI-specific note` accurately distinguishes what the agent actually applied and merged from what is still pending human review, what was only researched/proposed, and what is merely inferred from assistant text.

**Why this priority**: Evidence-backed classification of agent work is the core differentiator of the product. Without deterministic signals from tool calls and local Git state, downstream standup synthesis would fall back to unreliable guesswork.

**Independent Test**: Can be fully tested by feeding synthetic compacted sessions (containing file edits, read-only research, unchecked plans, and prose-only suggestions) alongside synthetic local Git repositories in various states (clean on default branch, dirty working tree, unpushed commits, pushed unmerged branch) and verifying that every session receives the exact deterministic evidence classification.

**Acceptance Scenarios**:

1. **Given** a compacted session containing file-editing tool calls within the active time window and a local Git workspace whose relevant commit is already reachable from the remote default branch, **When** deterministic enrichment runs, **Then** the agent activity is classified as `applied & validated` with the supporting Git/tool evidence attached.
2. **Given** a compacted session containing file-editing tool calls and a local Git workspace where the edited files are uncommitted (dirty working tree), in unpushed local commits, or on a pushed non-default branch without merge evidence, **When** deterministic enrichment runs, **Then** the agent activity is classified as `applied, pending human review` with the specific local Git state recorded (e.g., dirty files, unpushed commits, or unmerged branch).
3. **Given** a compacted session that contains only read, search, or analysis tool calls (no file-editing tool calls), or contains a plan/task list with unchecked items and no applied edits, **When** deterministic enrichment runs, **Then** the activity is classified as `proposed / research (not applied)`.
4. **Given** a compacted session containing conversational assistant prose with zero tool calls, zero plan/task artifacts, and no Git signals, **When** deterministic enrichment runs, **Then** the activity is classified as `prose-only suggestion` and explicitly flagged with `[inferred]`.

---

### User Story 2 - Match Work to Tickets and De-duplicate Across Sessions and Agents (Priority: P2)

As a developer who often switches between multiple sessions or between Claude Code and GitHub Copilot CLI on the same task, I want sessions and local Git commits to be matched to ticket keys and merged into unified ticket-grouped work items so that my standup stays concise and never repeats the same task across multiple bullets.

**Why this priority**: Grouping by ticket and de-duplicating overlapping activity across agents and commits directly fulfills the scannable standup format and prevents noisy, repetitive drafts.

**Independent Test**: Can be fully tested by supplying multiple synthetic sessions from different agents (e.g., Claude Code and Copilot CLI) working in the same workspace and branch, plus local commits mentioning the same ticket key, and verifying that they collapse into a single ticket-grouped work item while ticketless research stays grouped separately.

**Acceptance Scenarios**:

1. **Given** a session whose workspace is on branch `feat/PROJ-123-login-migration` and local commits mentioning `PROJ-123` within the time window, **When** ticket matching runs, **Then** the session and commits are associated with ticket `PROJ-123` with the matching signal recorded.
2. **Given** two separate sessions (one from Claude Code, one from Copilot CLI) and three local commits all matching `PROJ-123` in the same workspace within the time window, **When** de-duplication runs, **Then** they are merged into one unified work item for `PROJ-123` that preserves references to both agents, combined evidence signals, and the highest-confidence applicable status.
3. **Given** a session with no ticket key in the branch name, prompts, or commits (e.g., a ticketless caching investigation), **When** ticket matching and de-duplication run, **Then** the work is preserved as a ticketless work item grouped by workspace and branch (or topic context) rather than discarded.
4. **Given** a session spanning midnight or multiple days with tool calls both inside and outside the active time window, **When** enrichment and commit matching run, **Then** only tool calls, messages, and local Git commits occurring within the active time window contribute to the work item.

---

### User Story 3 - Shared Optional-Source Contract and Graceful Degradation (Priority: P3)

As a developer whose workspaces may include non-Git folders, missing remotes, or who chooses to disable local Git inspection, I want local Git to behave as a clean optional plugin using a shared contract so that my standup pipeline always completes, clearly explains when a source was skipped or degraded, and never falsely claims work was validated.

**Why this priority**: Local AI sessions are the only required source in v1; defining the shared optional-source contract here allows GitHub, Jira, and Calendar plugins to plug in later without changing core orchestration or UI code.

**Independent Test**: Can be fully tested by running enrichment with local Git disabled, with Git unavailable, and against non-Git or remote-less workspaces, verifying that a valid enrichment result is still returned with explicit source status, skip reasons, and zero `applied & validated` claims.

**Acceptance Scenarios**:

1. **Given** local Git inspection is disabled in configuration or the local Git executable is unavailable, **When** enrichment runs on sessions with file-editing tool calls, **Then** the local Git source reports a standardized `skipped` or `unavailable` status with a clear human-readable skip reason, the pipeline still succeeds, and file-editing sessions are classified as `applied, pending human review` (never `applied & validated`).
2. **Given** an allowed workspace folder that is not a Git repository or has missing/corrupted Git metadata or no configured remote default branch, **When** local Git inspection runs, **Then** that workspace is handled gracefully without aborting other workspaces, a clear warning or skip reason is recorded, and work in that workspace is never falsely marked `applied & validated`.
3. **Given** any optional source plugin (starting with local Git and extending to future GitHub, Jira, and calendar sources), **When** it executes within the pipeline, **Then** it returns a standardized source result containing its source identifier, execution status, extracted items/signals, and any skip reason or non-fatal warnings.

---

### Edge Cases

- **Detached HEAD or unborn branch**: Repository has no commits yet or is checked out at a detached commit SHA; local Git inspection reports the state safely without crashing and treats any local edits as pending human review.
- **No remote or unknown default branch**: Repository exists locally with commits but has no `origin` remote or no local remote-tracking default branch reference; commits cannot be verified as merged onto a remote default branch, so edited work remains `applied, pending human review`.
- **Reverted or discarded edits**: Session contains file-editing tool calls, but the working tree is clean and no commits within the time window touch those files; the system does not mark the work `applied & validated` without commit/merge evidence and notes the absence of matching Git changes.
- **Multiple ticket keys in one session or commit**: When multiple distinct ticket keys appear (e.g., `PROJ-123` and `PROJ-124`), branch-name ticket key takes precedence as the primary ticket when present, while secondary ticket keys are preserved as related references or separate work items when clearly scoped to distinct commits.
- **Mixed activity in a single session**: A session may both apply file edits and leave unchecked items in a plan; the primary work classification reflects the applied edits while unapplied plan items are preserved separately as supporting evidence. Any additional prose-only suggestions extracted from mixed sessions are flagged `[inferred]` downstream during LLM synthesis (Spec 005) rather than via brittle prose heuristics here.
- **Windows path normalization**: Comparing session workspace paths and tool-call file paths against Git repository paths MUST handle backslashes, drive-letter casing, and relative-to-repo paths consistently on Windows.
- **Slow or non-responsive Git repository**: Local Git inspection enforces bounded execution per workspace so a single slow repository degrades gracefully with a warning instead of stalling the standup run.
- **Privacy boundary preservation**: Local Git inspection MUST run only on allowed session workspaces that passed Spec 002 allowlist/denylist filtering, and commit messages or branch details entering downstream payloads MUST still respect local secret redaction.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST define a shared optional-source contract representing the outcome of any optional enrichment source, including at minimum: source identifier, execution status (e.g., `ok`, `skipped`, `partial`, `error`), extracted result data, human-readable skip or failure reason when not `ok`, and non-fatal warnings.
- **FR-002**: System MUST implement local Git inspection as an optional source conforming to the shared optional-source contract and requiring zero authentication and zero network access.
- **FR-003**: System MUST restrict local Git inspection exclusively to allowed session workspaces that passed workspace allowlist/denylist filtering; disallowed or unknown workspaces MUST NOT be inspected.
- **FR-004**: For each allowed workspace that is a valid Git repository, local Git inspection MUST inspect `HEAD` for current active branch name (or detached HEAD state), whether the working tree is dirty, and uncommitted modified/untracked file paths, AND scan local commits authored within the active time window across all local branches plus the local remote-tracking default branch reference (e.g., `origin/main` or `origin/master`), filtered to the repository's configured `user.email` (falling back to `user.name` if `user.email` is unset; if neither is configured, include in-window commits and emit a warning), recording whether each commit is unpushed relative to its upstream/remote branch and whether it is already reachable from the local remote-tracking default branch.
- **FR-005**: System MUST gracefully handle non-Git directories, missing or corrupted Git metadata, missing Git executable, unborn branches, detached HEAD, missing remotes, and per-workspace timeouts without failing the overall enrichment run, recording clear per-workspace or source-level skip reasons and warnings.
- **FR-006**: System MUST classify agent activity from deterministic session tool calls and available Git/external merge signals into four distinct evidence categories:
  1. `applied & validated`: session has file-editing tool calls (such as edit, create, apply_patch, Write) within the active time window whose resulting changes are verified as merged (already on the remote default branch, or confirmed in a merged pull request when an external GitHub source provides merge evidence).
  2. `applied, pending human review`: session has file-editing tool calls within the active time window whose changes remain uncommitted, live in unpushed local commits, live on a pushed unmerged branch, or cannot be verified as merged.
  3. `proposed / research (not applied)`: session has no file-editing tool calls within the active time window (read, search, or analysis only), or represents unapplied plan/task lists with unchecked items.
  4. `prose-only suggestion`: sessions containing only conversational prose with zero tool calls, zero plan/task artifacts, and no Git signals; these MUST always carry an explicit `[inferred]` marker. (Additional prose-only recommendations inside mixed tool-using sessions are left for LLM synthesis in Spec 005 to tag `[inferred]` rather than using language-dependent prose heuristics.)
- **FR-007**: When local Git inspection is disabled, unavailable, or lacks remote default-branch tracking metadata (and no external merged-PR signal is supplied), the system MUST NEVER classify any work as `applied & validated`.
- **FR-008**: System MUST extract candidate ticket keys from branch names, session user prompts/titles, and local Git commit messages within the active time window using configurable ticket-key matching (defaulting to standard uppercase issue-key patterns such as `PROJ-123`).
- **FR-009**: System MUST associate sessions and local Git commits with matched ticket keys using branch name, explicit ticket key mentions, workspace/repository identity, and active time-window timestamps, preserving ticketless work as explicitly unlinked/ticketless work items rather than dropping it.
- **FR-010**: System MUST de-duplicate overlapping work across multiple sessions, multiple AI agents (e.g., Claude Code and Copilot CLI on the same branch/workspace), and local Git commits into unified ticket-grouped work items, merging contributing session references, agent names, commit references, and evidence signals without duplicating identical work.
- **FR-011**: System MUST attribute all session tool calls, messages, and local Git commits strictly by their individual timestamps relative to the active time window, excluding activity outside the window even when a session or branch spans multiple days.
- **FR-012**: System MUST accept optional external merge evidence (such as merged pull request metadata from a future GitHub source) in its classification inputs so that a pushed branch confirmed as merged by an optional source can be upgraded to `applied & validated` without modifying core classification logic.
- **FR-013**: System MUST scrub any extracted local Git text (such as commit subjects or branch metadata) through the existing local secret redaction rules before exposing it to downstream prompt/preview payloads.
- **FR-014**: System MUST handle Windows file paths (backslashes, drive-letter casing, and nested subdirectories within a Git repository root) consistently when resolving repository roots and matching edited file paths.

### Key Entities *(include if feature involves data)*

- **OptionalSourceResult**: Standardized outcome returned by every optional enrichment source; includes source identifier, status (`ok`, `skipped`, `partial`, `error`), payload/items, human-readable skip or error reason, and non-fatal warnings.
- **LocalGitWorkspaceSnapshot**: Point-in-time local Git inspection result for one allowed workspace; includes resolved repository root, availability status, active branch or detached state, dirty flag, uncommitted file paths, in-window local commits (with hash, timestamp, subject, pushed/merged flags), and remote default-branch reference if known.
- **EvidenceItem**: A deterministic or inferred piece of evidence derived from a session or Git snapshot; includes evidence category (`applied_validated`, `applied_pending_review`, `proposed_research`, `prose_inferred`), `inferred` boolean flag, supporting signal summary (edited files, commits, branch, unchecked plan items), and source references.
- **WorkItem**: A unified, de-duplicated unit of work grouped by ticket key (or marked ticketless, grouped by workspace/branch); aggregates contributing sessions, agents, local Git commits, primary and secondary evidence items, and time bounds within the active window.
- **EnrichmentReport**: Complete output of deterministic enrichment for a run; includes the unified list of `WorkItem` records, the `OptionalSourceResult` entries for all executed or skipped optional sources, and aggregate warnings.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of synthetic test scenarios covering all four evidence categories (`applied & validated`, `applied, pending human review`, `proposed / research (not applied)`, and `prose-only suggestion [inferred]`) are classified accurately without calling any LLM.
- **SC-002**: 0% of sessions are ever classified as `applied & validated` when local Git is disabled, unavailable, non-Git, or lacking remote default-branch merge verification (and no external merged-PR signal is provided).
- **SC-003**: Overlapping work across multiple sessions and both supported agents (Claude Code and Copilot CLI) plus local commits on the same ticket/branch collapses into a single unified work item with 100% de-duplication accuracy on synthetic multi-agent fixtures.
- **SC-004**: Local Git inspection and deterministic enrichment across up to 10 allowed workspaces completes in under 3 seconds on Windows, keeping the overall standup run well within the 30-second end-to-end budget.
- **SC-005**: Every optional-source failure or disabled state (disabled Git, missing Git binary, non-Git folder, missing remote) produces a complete enrichment report with a clear human-readable skip reason and zero unhandled exceptions.

## Assumptions

- **Input source**: Enrichment consumes the compacted, secret-redacted sessions produced by Spec 002 (`002-workspace-privacy-and-redaction`), which already carry workspace allowlist filtering, per-event timestamps within the active time window, and recorded tool-call metadata.
- **Zero-network local Git**: Local Git inspection operates strictly on local repository state and local remote-tracking refs (such as `origin/main` or `origin/master`) without running `git fetch` or requiring Git credentials. If the user's local remote-tracking ref is stale, work conservatively stays `applied, pending human review` unless confirmed merged locally or via an optional GitHub plugin.
- **Default ticket key format**: Standard uppercase project-number keys (e.g., `PROJ-123`, `ENG-42`) are recognized by default, while remaining extensible/configurable for other patterns in future specs.
- **Precedence when merging evidence**: When a single unified work item combines multiple sessions on the same ticket (e.g., an earlier research session followed by an editing session), the work item retains all distinct evidence items and surfaces the highest-progress deterministic state (merged > pending review > proposed/research > prose-only `[inferred]`), while never suppressing `[inferred]` tags on prose-only suggestions.
- **Future optional plugins**: Specs 009–012 (GitHub, Jira, Outlook 365 Calendar, Google Calendar) will adopt the shared optional-source contract defined in this spec so orchestration and UI rendering (Specs 005–006) handle all optional sources uniformly.

