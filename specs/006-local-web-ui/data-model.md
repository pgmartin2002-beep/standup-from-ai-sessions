# Data Model: Local Web UI & CLI Launch (Spec 006)

**Feature**: `006-local-web-ui`  
**Date**: 2026-12-24

## 1. Launch Session (`LaunchConfig`)

Runtime-only in-memory state created per CLI invocation (never persisted to disk).

| Field | Type | Constraints |
|---|---|---|
| `host` | `str` | Fixed strictly to `"127.0.0.1"` |
| `port` | `int` | Bound TCP port (`1..65535`) |
| `token` | `str` | Cryptographically random per-launch token (`>= 32` bytes entropy, `secrets.token_urlsafe(32)`) |
| `config_dir` | `Path` | Directory for non-secret JSON config files and `state.json` |
| `state_path` | `Path` | Path to `state.json` (stores only `last_generated_at`) |
| `paths` | `SessionSourcePaths` | Resolved Windows-first local session paths (Claude Code + Copilot CLI) |

## 2. Persisted Configuration (`AppSettings` aggregate)

Stored atomically in `config_dir` as separate non-secret JSON files (rejecting any secret keys or values):

- `privacy.json` → `PrivacySettings` (`allowed_workspaces`, `denied_workspaces`, compaction/redaction options)
- `schedule.json` → `WorkingSchedule` (`working_days`: 0=Mon..6=Sun, `timezone`: IANA string, `holidays`: `YYYY-MM-DD` list)
- `provider.json` → `ProviderConfig` (`provider_id`, `model`, `base_url`, `cli_path`, `timeout_seconds`, `credential_ref`)
- `standup_preferences.json` → `StandupPreferences` (`language`, `output_format`, `template`)
- `state.json` → `last_generated_at` (ISO-8601 UTC timestamp; updated ONLY upon successful draft generation; never stores draft content)

**Onboarding status**:
- `onboarding_required: bool` is `True` when `privacy.allowed_workspaces` is empty (first run or user cleared all workspaces).

## 3. Preview Request & Response (`StandupPreview`)

### Request (`PreviewRequest`)
| Field | Type | Notes |
|---|---|---|
| `window_mode` | `str` | `"previous_working_day"` \| `"last_24h"` \| `"last_48h"` \| `"last_72h"` \| `"since_last_generated"` \| `"custom"` |
| `custom_start` | `str \| None` | ISO-8601 datetime (required only when `window_mode == "custom"`) |
| `custom_end` | `str \| None` | ISO-8601 datetime (required only when `window_mode == "custom"`) |
| `selected_session_ids` | `list[str] \| None` | `None` = select all matched sessions; explicit list (including `[]`) filters which sessions enter the payload |
| `enable_local_git` | `bool` | Default `True` |

### Response (`StandupPreview`)
| Field | Type | Notes |
|---|---|---|
| `time_window` | `TimeWindowDTO` | `start`, `end`, `mode`, `timezone`, `fallback_used` |
| `last_generated_at` | `str \| None` | Current stored timestamp (read-only during preview) |
| `searched_paths` | `list[str]` | Exact local directories scanned |
| `allowed_workspaces` | `list[str]` | Active allowlist |
| `denied_workspaces` | `list[str]` | Active denylist |
| `sessions` | `list[SessionPreviewItem]` | All matched sessions with `session_id`, `agent`, `workspace_path`, `summary`, `event_count`, `first_event_at`, `last_event_at`, `redaction_count`, `selected` |
| `sources` | `list[SourceStatusItem]` | Optional source statuses (`source_name`, `status`: `active`\|`skipped`\|`warning`\|`unavailable`, `reason`, `warning_count`) |
| `warnings` | `list[WarningItem]` | Parser/window/git warnings (`code`, `message`, `source_path`) |
| `redaction_summary` | `RedactionSummaryDTO` | `total_redactions`, `counts_by_category`, `counts_by_session` |
| `omission_summary` | `OmissionSummaryDTO` | `total_omitted`, `counts_by_reason`, `excluded_workspaces` |
| `payload` | `dict` | Exact compacted & redacted `RedactedPayload` JSON that will be sent to the LLM |
| `empty_state` | `EmptyStateDiagnostic \| None` | Present when `sessions` is empty or `selected_session_ids == []`, with `reason_code`, `title`, `explanation`, `searched_paths`, `time_window`, `allowed_workspaces`, and suggested actions |

## 4. Draft Generation & Formatting (`StandupDraftDTO`)

In-memory only; never persisted to disk.

### Generate Request (`GenerateRequest`)
| Field | Type | Notes |
|---|---|---|
| `window_mode` | `str` | Same modes as `PreviewRequest` |
| `custom_start` | `str \| None` | Optional custom window start |
| `custom_end` | `str \| None` | Optional custom window end |
| `selected_session_ids` | `list[str]` | Non-empty list of checked session IDs |
| `language` | `str` | e.g., `"en"`, `"es"`, or custom language string |
| `output_format` | `str` | `"slack"` \| `"teams"` |
| `enable_local_git` | `bool` | Default `True` |

### Generate Response (`StandupDraftDTO`)
| Field | Type | Notes |
|---|---|---|
| `blocks` | `list[DraftBlockDTO]` | Exactly 4 blocks (`completed_yesterday`, `planned_today`, `blockers`, `ai_note`), each with `key`, `heading`, `items`, `empty_prompt` |
| `language` | `str` | Active draft language |
| `output_format` | `str` | `"slack"` \| `"teams"` |
| `rendered_slack` | `str` | Formatted Slack `mrkdwn` text |
| `rendered_teams` | `str` | Formatted Teams Markdown text |
| `editable_text` | `str` | Currently active formatted text for editing & copying |
| `generated_at` | `str` | ISO-8601 UTC timestamp saved to `state.json` |
| `provider_id` | `str` | Provider used |
| `model` | `str \| None` | Model used |
| `elapsed_ms` | `int` | Generation duration |

### Format Request (`FormatRequest`)
| Field | Type | Notes |
|---|---|---|
| `blocks` | `list[DraftBlockDTO]` | User-edited 4-block structure |
| `output_format` | `str` | `"slack"` \| `"teams"` |
| `language` | `str` | Language for default headings |

## State Transitions

```text
[CLI Launch]
   └─> Generate random token, bind 127.0.0.1:<port>, open browser
        ├─(allowed_workspaces empty)──> [Onboarding Wizard]
        │                                  └─> Save Settings ──> [Preview Workspace]
        └─(allowed_workspaces set)────> [Preview Workspace]
                                           ├─> Toggle checkboxes / change window ──> [Preview Refresh] (no LLM, no timestamp update)
                                           ├─> Zero sessions matched ──> [Empty State] ──> In-place fix ──> [Preview Refresh]
                                           └─> Click Generate ──> [LLM Synthesis] ──> Update last_generated_at ──> [Editable 4-Block Draft]
                                                                                         ├─> Edit blocks / toggle Slack↔Teams (0 LLM calls)
                                                                                         └─> Click Copy (clipboard only, never auto-post)
```
