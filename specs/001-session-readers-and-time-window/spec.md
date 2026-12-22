# Feature Specification: Session Readers and Time Window

**Feature Branch**: `001-session-readers-and-time-window`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Read local AI coding session transcripts from Claude Code (%USERPROFILE%\.claude\projects\<project>\<session-id>.jsonl, configurable path) and GitHub Copilot CLI (%USERPROFILE%\.copilot\session-state\<session-id>\events.jsonl alongside workspace.yaml, plan.md, and session-store.db, respecting COPILOT_HOME), normalizing them into a common internal session/event representation. Use versioned parsers per agent so unknown schema versions, missing optional files, or unrecognized fields are skipped with a clear warning rather than failing the run. Compute the standup time window defaulting to the previous working day (handling weekends, configurable working days, user timezone, and an optional holiday list so Mondays and post-holiday mornings cover the last working day), with manual overrides for last 24h, 48h, 72h, or \"since last generated standup\" (storing only the last generation timestamp locally). Attribute work by individual message and tool-call timestamps—not session start time—so multi-day or midnight-spanning sessions only contribute activity inside the active window. Include anonymized synthetic fixtures for known Claude Code and Copilot CLI transcript formats."

## Clarifications

### Session 2026-12-22 (revised after review)

- Q: When using the default `previous_working_day` mode, what is the exact end boundary of the time window? → A: From `00:00:00` of the previous working day through `23:59:59.999999` (`datetime.time.max`) of the calendar day before today, in the user's configured timezone. On a normal weekday that is exactly the previous day; after a weekend or holiday it also keeps work done on the non-working days, which would otherwise never appear in any standup (no overlap or gap across consecutive standups; users wanting continuous up-to-now coverage use `since_last_generated`).
- Q: In GitHub Copilot CLI sessions where both `events.jsonl` and `session-store.db` exist, which source is primary and how are they combined? → A: `events.jsonl` is the primary source for full messages and tool calls; `workspace.yaml`, `plan.md`, and `session-store.db` enrich session metadata (and `session-store.db` acts as a fallback if `events.jsonl` is missing).
- Q: How should the session reader handle a valid session whose workspace path (`cwd`) cannot be determined? → A: Include the normalized session with `workspace_path = None` and emit a `missing_workspace_path` warning so Spec 002's allowlist excludes it by default and surfaces omitted sessions/paths to the user.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Read and Normalize Local AI Coding Sessions (Priority: P1)

As a developer using Claude Code and/or GitHub Copilot CLI on Windows (or another desktop OS), I want the system to locate and read my local AI coding session transcripts from both agents and convert them into one consistent representation so downstream standup steps work uniformly regardless of which agent I used.

**Why this priority**: Local AI sessions are the sole required core data source in v1; without reliable cross-agent ingestion, no standup can be drafted.

**Independent Test**: Can be fully tested by pointing the session reader at anonymized synthetic Claude Code and Copilot CLI session directories (including Windows-style paths and custom path overrides) and verifying that all sessions, messages, tool calls, workspace paths, and companion artifacts are normalized into one consistent structure.

**Acceptance Scenarios**:

1. **Given** local Claude Code transcript files in the default location (`%USERPROFILE%\.claude\projects\<project>\<session-id>.jsonl` on Windows or `~/.claude/projects/` on macOS/Linux), **When** the reader scans for sessions, **Then** each session is normalized with its source agent, session identifier, workspace path, messages, tool calls, and event timestamps.
2. **Given** local GitHub Copilot CLI session folders in the default location (`%USERPROFILE%\.copilot\session-state\<session-id>\events.jsonl`, companion `workspace.yaml` and `plan.md`, and the `session-store.db` index), **When** the reader scans for sessions, **Then** each session is normalized with its source agent, session identifier, workspace path, branch/repository metadata when present, plan items when present, messages, tool calls, and event timestamps.
3. **Given** `COPILOT_HOME` is set in the environment or the user configures custom session root directories for Claude Code or Copilot CLI, **When** the reader scans for sessions, **Then** it resolves and reads sessions from the configured or environment-specified paths instead of hardcoded defaults.
4. **Given** sessions exist for only one of the two agents (e.g., Copilot CLI is present while Claude Code is not installed), **When** the reader scans for sessions, **Then** it succeeds using the available agent's sessions without treating the absent agent as a fatal error.

---

### User Story 2 - Compute Standup Time Window with Working-Day Defaults and Overrides (Priority: P1)

As a developer preparing my daily standup—including on Mondays, after public holidays, or on a non-standard work schedule—I want the standup time window to default to my previous working day and allow quick manual overrides so I never get an empty standup after a weekend or holiday.

**Why this priority**: An inaccurate time window either misses Friday's work on Monday morning or pulls in irrelevant older sessions, directly undermining daily usefulness.

**Independent Test**: Can be fully tested by evaluating time-window computation across weekday mornings, Monday mornings, post-holiday mornings, custom working-day schedules, timezones, and each manual override mode (`24h`, `48h`, `72h`, `since_last_generated`) against fixed reference timestamps.

**Acceptance Scenarios**:

1. **Given** a standard Monday–Friday working schedule and a run on Monday morning in the user's configured timezone, **When** the default time window is computed, **Then** the window covers `Friday 00:00:00` through `Sunday 23:59:59.999999` in the user's timezone, so weekend work is kept and today's activity is left for the next standup.
2. **Given** a configured holiday list containing Friday (e.g., a long weekend) and a run on Monday morning, **When** the default time window is computed, **Then** the window starts on Thursday (the most recent working day) and ends on Sunday.
3. **Given** a user-configured non-standard working-day schedule (e.g., Monday–Thursday 4-day week) and a run on Monday morning, **When** the default time window is computed, **Then** the window starts on Thursday and ends on Sunday.
4. **Given** the user selects a manual override of `last 24h`, `last 48h`, or `last 72h`, **When** the time window is computed, **Then** the window starts exactly 24, 48, or 72 hours before the current timestamp and ends at the current timestamp.
5. **Given** the user selects `"since last generated standup"` and a previous generation timestamp is stored locally, **When** the time window is computed, **Then** the window starts at that stored timestamp and ends at the current timestamp; if no previous generation timestamp exists, the system falls back to the default previous-working-day window and informs the user.

---

### User Story 3 - Attribute Work by Individual Event Timestamp (Priority: P1)

As a developer who keeps long-running AI sessions open across multiple days or past midnight, I want only the messages and tool calls that happened inside the active time window to be included so yesterday's standup never repeats work from two days ago.

**Why this priority**: Long-lived AI sessions are common; filtering by session creation time would either drop active resumed sessions or include stale multi-day history.

**Independent Test**: Can be fully tested using synthetic multi-day sessions (started 3 days ago, with events both before, inside, and after the target window) and verifying that only in-window events are returned while preserving session-level metadata (workspace path, agent, session ID).

**Acceptance Scenarios**:

1. **Given** a session started three days ago that received new user prompts and file-editing tool calls during the active time window, **When** the reader filters events for that window, **Then** the session is included containing only the events whose timestamps fall within the window, while retaining session-level context (agent, session ID, workspace path).
2. **Given** a session that spans midnight (e.g., events at 23:45 on day D and 00:15 on day D+1), **When** the time window covers day D in the user's timezone, **Then** the 23:45 event is included and the 00:15 event is excluded (and vice versa for day D+1).
3. **Given** a session whose events all fall outside the active time window, **When** the reader filters sessions for that window, **Then** the session is excluded from the active results.

---

### User Story 4 - Versioned Parsers with Graceful Degradation and Synthetic Fixtures (Priority: P2)

As a developer relying on AI coding agents whose local transcript schemas can change between updates, I want versioned parsers that skip unknown formats or malformed lines with clear warnings instead of crashing so one changed or corrupted file never blocks my morning standup.

**Why this priority**: Claude Code and Copilot CLI transcript formats are not public contracts; graceful degradation prevents brittle failures after agent updates.

**Independent Test**: Can be fully tested using anonymized synthetic fixtures covering each supported format version plus unknown-version, missing-companion-file, and malformed-line fixtures, verifying valid sessions still load and clear structured warnings are emitted for every skipped artifact.

**Acceptance Scenarios**:

1. **Given** a transcript file from an unrecognized or unsupported format version alongside valid transcripts, **When** the reader scans for sessions, **Then** the valid transcripts are normalized normally and the unrecognized file is skipped with a visible warning naming the file and reason.
2. **Given** a Copilot CLI session folder missing optional companion files (such as `plan.md` or `workspace.yaml`) or missing `session-store.db`, **When** the reader scans that session, **Then** the session is still read from available files and any missing optional metadata is recorded as absent (or warned if workspace cannot be determined) without failing the run.
3. **Given** a JSONL transcript containing one or more truncated or malformed lines (e.g., from an interrupted agent crash), **When** the reader parses the file, **Then** valid lines are preserved and each unreadable line produces a structured warning without aborting the file or run.
4. **Given** an event containing unknown or newly introduced fields, **When** the reader normalizes the event, **Then** known fields are extracted cleanly and unknown fields are ignored without error.

---

### Edge Cases

- What happens when neither Claude Code nor Copilot CLI directories exist on the machine (or both exist but contain zero sessions)? The reader returns an empty result set along with diagnostic metadata listing every searched path and the computed time window (so downstream UI/CLI can display an explanatory empty state).
- What happens when an event lacks a timestamp or has an unparseable timestamp? The system emits a warning for that event and avoids misattributing it to the wrong day (excluding it from time-windowed activity rather than silently guessing "today").
- What happens across Daylight Saving Time (DST) transitions in the user's configured timezone? Previous-working-day boundaries (`00:00:00` to end of day) are computed in the user's local timezone rules, preserving calendar-day accuracy across 23-hour and 25-hour DST days.
- What happens when a user's working-day configuration is empty or all recent days (up to 365 consecutive days) are marked as holidays? The system rejects invalid empty working-day configurations with a clear validation error and caps holiday lookback at 365 days, falling back to the previous calendar day (`00:00:00` through `23:59:59.999999`) with an explicit `holiday_lookback_exceeded` warning.
- What happens when Windows paths contain spaces, Unicode characters, mixed path separators, or uppercase/lowercase drive-letter variations? Path resolution normalizes paths cleanly for the host OS without failing or duplicating workspaces.
- What happens when a valid session has no determinable workspace path (`cwd`)? The reader still normalizes the session with `workspace_path = None` and emits a `missing_workspace_path` warning so downstream allowlist filtering (Spec 002) excludes it by default and can report omitted sessions to the user.
- What happens when the local last-generated timestamp file is missing or corrupted when `"since last generated standup"` is selected? The system falls back to the previous-working-day default window and emits a clear warning.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST discover and read local Claude Code session transcripts from `%USERPROFILE%\.claude\projects\<project>\<session-id>.jsonl` on Windows (`~/.claude/projects/` on macOS/Linux) and allow overriding the root path via configuration.
- **FR-002**: System MUST discover and read local GitHub Copilot CLI sessions from `%USERPROFILE%\.copilot\session-state\<session-id>\events.jsonl` as the primary source for messages and tool calls, enriching session metadata from `workspace.yaml`, `plan.md`, and `session-store.db` when present (and using `session-store.db` as a fallback if `events.jsonl` is missing), while respecting the `COPILOT_HOME` environment variable and allowing path override via configuration.
- **FR-003**: System MUST normalize sessions from both agents into a single agent-agnostic internal representation capturing session metadata (source agent, format version, session ID, workspace path, optional repository/branch metadata, optional plan checklist items) and ordered session events (event ID/index, timestamp in UTC with timezone awareness, event kind such as user prompt, assistant response, tool call, or tool result, tool name, targeted file paths when applicable, and text content).
- **FR-004**: System MUST implement versioned parsers per agent so format detection selects the matching parser version and skips unknown format versions with a structured, user-visible warning instead of failing the run.
- **FR-005**: System MUST tolerate missing optional agent directories, missing optional companion files (`workspace.yaml`, `plan.md`, `session-store.db`), unrecognized fields, missing workspace paths (setting `workspace_path = None` with a `missing_workspace_path` warning), and corrupted/truncated JSONL lines by preserving all readable data and emitting structured warnings identifying the affected path and issue.
- **FR-006**: System MUST compute the default standup time window from `00:00:00` of the **previous working day** through `23:59:59.999999` of the calendar day before today in the user's configured timezone (so work done on weekends and holidays is included), taking into account configurable working days (default Monday–Friday) and an optional list of holiday dates (`YYYY-MM-DD`).
- **FR-007**: System MUST support manual time-window overrides for `last 24h`, `last 48h`, `last 72h`, and `since last generated standup`.
- **FR-008**: System MUST support reading and recording only the timestamp of the last generated standup locally (never storing standup text or history in v1) and fall back to the previous-working-day window with a warning if `"since last generated standup"` is requested with no valid stored timestamp.
- **FR-009**: System MUST attribute session activity strictly by the timestamp of each individual event (message or tool call) rather than by session start time, retaining session-level metadata for sessions with at least one in-window event and excluding sessions with zero in-window events.
- **FR-010**: System MUST return diagnostic scan metadata alongside normalized sessions, including the exact paths searched, the computed time window (start, end, mode, timezone), and all non-fatal warnings encountered during parsing.
- **FR-011**: System MUST include anonymized, synthetic test fixtures covering each supported Claude Code and Copilot CLI transcript format version as well as multi-day, midnight-spanning, malformed-line, missing-companion, and unknown-version scenarios; real user session logs MUST NEVER be used or committed.

### Key Entities

- **TimeWindow**: Represents the active standup reporting interval, including `start` (timezone-aware timestamp), `end` (timezone-aware timestamp), `mode` (`previous_working_day`, `last_24h`, `last_48h`, `last_72h`, `since_last_generated`), `timezone`, and whether a fallback occurred.
- **WorkingSchedule**: User time-window configuration containing active working weekdays (default Monday–Friday), timezone identifier (default host local timezone), and optional holiday dates (`YYYY-MM-DD`).
- **NormalizedSession**: Agent-agnostic representation of a single coding session, including `agent` (`claude_code` or `copilot_cli`), `format_version`, `session_id`, optional `workspace_path` (`None` if undeterminable, accompanied by a `missing_workspace_path` warning), optional `repository` / `branch`, optional `plan_items` (text + checked/unchecked state), `source_path`, and the ordered list of in-window `SessionEvent` items.
- **SessionEvent**: Single timestamped activity entry inside a session, including `timestamp`, `kind` (`user_message`, `assistant_message`, `tool_call`, `tool_result`, `other`), optional `tool_name`, optional `target_paths`, and raw/extracted text payload.
- **IngestionWarning**: Structured non-fatal warning capturing `code` (e.g., `unknown_format_version`, `malformed_line`, `missing_timestamp`, `missing_companion_file`, `invalid_state_file`), `message` (a clear human-readable explanation), optional `agent`, optional `source_path`, and optional 1-based `line_number`.
- **SessionScanResult**: Aggregate output of a scan containing the resolved `TimeWindow`, `searched_paths`, matched `NormalizedSession` list, and `IngestionWarning` list.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of synthetic Claude Code and Copilot CLI fixtures for supported format versions normalize into the common session/event representation with accurate workspace paths, tool calls, and timestamps on Windows and POSIX path formats.
- **SC-002**: 100% of time-window test cases—covering weekdays, Mondays, post-holiday mornings, custom 4-day weeks, DST transitions, and all four manual overrides (`24h`, `48h`, `72h`, `since_last_generated`)—produce exact expected start and end timestamps.
- **SC-003**: In multi-day and midnight-spanning session fixtures, 100% of in-window events are included and 0% of out-of-window events leak into the scan result.
- **SC-004**: When scanning a mixed fixture directory containing valid sessions alongside unknown-version transcripts, corrupted JSONL lines, and missing companion files, 100% of valid sessions still load and 100% of skipped/corrupted artifacts emit an actionable warning with zero unhandled crashes.
- **SC-005**: Scanning and normalizing a realistic local developer session set (up to 100 session files) completes in under 3 seconds on a standard developer laptop, keeping plenty of budget within the overall 30-second standup target.

## Assumptions

- **Scope boundary with Spec 002 (`workspace-privacy-and-redaction`)**: This specification covers locating, parsing, normalizing, and time-window filtering of local AI sessions. Workspace allowlist/denylist enforcement, bulky tool-output compaction, and secret redaction are specified and enforced in Spec 002 before any data is previewed or sent to an LLM. (Downstream callers can pass an optional workspace pre-filter hook so disallowed folders are never opened once Spec 002 is wired in.)
- **Scope boundary with Spec 003 (`local-git-and-deterministic-signals`)**: This specification preserves tool names, file-edit targets, and `plan.md` checklist items in the normalized session, while local Git inspection, applied vs. pending-review classification, ticket matching, and cross-session de-duplication belong to Spec 003.
- **Default previous-working-day boundary**: The default window runs from `00:00:00` of the most recent working day prior to today through `23:59:59.999999` (`datetime.time.max`) of the calendar day before today, in the user's configured timezone, so consecutive daily standups neither overlap nor leave gaps. Users who want continuous coverage up to the current moment use the `since_last_generated` override.
- **Default working schedule**: Monday through Friday in the host machine's local timezone, with an empty holiday list unless configured by the user.
- **Last-generated timestamp storage**: Stored as a lightweight local timestamp metadata file in the user's application config directory (`%APPDATA%\standup-from-ai-sessions\` on Windows, XDG config on macOS/Linux); no standup content is persisted in v1.
