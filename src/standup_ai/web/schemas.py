"""Pydantic request and response DTOs for the local standup web UI API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class PrivacySettingsDTO(BaseModel):
    allowed_workspaces: list[str] = Field(default_factory=list)
    denied_workspaces: list[str] = Field(default_factory=list)


class WorkingScheduleDTO(BaseModel):
    working_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    timezone: str = "UTC"
    holidays: list[str] = Field(default_factory=list)


class ProviderSettingsDTO(BaseModel):
    provider_id: str = "copilot_cli"
    model: str | None = None
    base_url: str | None = None
    cli_path: str | None = None
    timeout_seconds: float = 30.0
    has_credential: bool = False


class StandupPreferencesDTO(BaseModel):
    language: str = "en"
    output_format: Literal["slack", "teams"] = "slack"
    custom_template: dict[str, Any] | None = None


class SettingsResponseDTO(BaseModel):
    privacy: PrivacySettingsDTO
    schedule: WorkingScheduleDTO
    provider: ProviderSettingsDTO
    preferences: StandupPreferencesDTO
    onboarding_required: bool


class UpdateSettingsRequest(BaseModel):
    privacy: PrivacySettingsDTO | None = None
    schedule: WorkingScheduleDTO | None = None
    provider: ProviderSettingsDTO | None = None
    preferences: StandupPreferencesDTO | None = None
    api_key: str | None = None


class DiscoveredWorkspaceDTO(BaseModel):
    workspace_path: str
    session_count: int
    agents: list[str]
    status: str


class WorkspaceDiscoveryDTO(BaseModel):
    searched_paths: list[str]
    workspaces: list[DiscoveredWorkspaceDTO]
    missing_workspace_sessions: int


class ProviderAvailabilityDTO(BaseModel):
    provider_id: str
    category: str
    state: str
    reason: str
    detected_models: list[str] = Field(default_factory=list)


class ProviderDetectionDTO(BaseModel):
    providers: list[ProviderAvailabilityDTO]
    recommended: str | None = None
    recommended_reason: str = ""


class BootstrapResponseDTO(BaseModel):
    onboarding_required: bool
    demo_mode: bool = False
    settings: SettingsResponseDTO
    discovered_workspaces: WorkspaceDiscoveryDTO
    providers: ProviderDetectionDTO
    last_generated_at: str | None = None
    searched_paths: list[str] = Field(default_factory=list)


class TimeWindowDTO(BaseModel):
    start: str
    end: str
    mode: str
    timezone: str
    fallback_used: bool = False


class SessionPreviewItemDTO(BaseModel):
    session_id: str
    agent: str
    workspace_path: str
    summary: str | None = None
    event_count: int
    first_event_at: str | None = None
    last_event_at: str | None = None
    redaction_count: int = 0
    selected: bool = True


class SourceStatusItemDTO(BaseModel):
    source_name: str
    status: Literal["active", "skipped", "warning", "unavailable"]
    reason: str
    warning_count: int = 0


class WarningItemDTO(BaseModel):
    code: str
    message: str
    source_path: str | None = None


class RedactionSummaryDTO(BaseModel):
    total_redactions: int = 0
    counts_by_category: dict[str, int] = Field(default_factory=dict)
    counts_by_session: dict[str, int] = Field(default_factory=dict)


class OmissionSummaryDTO(BaseModel):
    total_omitted: int = 0
    counts_by_reason: dict[str, int] = Field(default_factory=dict)
    excluded_workspaces: list[str] = Field(default_factory=list)


class EmptyStateActionDTO(BaseModel):
    action_id: str
    label: str
    kind: Literal["widen_window", "open_settings", "open_onboarding", "select_all"]
    value: str | None = None


class EmptyStateDiagnosticDTO(BaseModel):
    reason_code: str
    title: str
    explanation: str
    searched_paths: list[str] = Field(default_factory=list)
    time_window: TimeWindowDTO
    allowed_workspaces: list[str] = Field(default_factory=list)
    denied_workspaces: list[str] = Field(default_factory=list)
    actions: list[EmptyStateActionDTO] = Field(default_factory=list)


class PreviewRequest(BaseModel):
    window_mode: str = "previous_working_day"
    custom_start: str | None = None
    custom_end: str | None = None
    selected_session_ids: list[str] | None = None
    enable_local_git: bool = True


class StandupPreviewDTO(BaseModel):
    demo_mode: bool = False
    time_window: TimeWindowDTO
    last_generated_at: str | None = None
    searched_paths: list[str] = Field(default_factory=list)
    allowed_workspaces: list[str] = Field(default_factory=list)
    denied_workspaces: list[str] = Field(default_factory=list)
    sessions: list[SessionPreviewItemDTO] = Field(default_factory=list)
    sources: list[SourceStatusItemDTO] = Field(default_factory=list)
    warnings: list[WarningItemDTO] = Field(default_factory=list)
    redaction_summary: RedactionSummaryDTO
    omission_summary: OmissionSummaryDTO
    payload: dict[str, Any]
    empty_state: EmptyStateDiagnosticDTO | None = None


class DraftBlockDTO(BaseModel):
    key: str
    heading: str
    lines: list[str] = Field(default_factory=list)
    empty_prompt: str | None = None


class GenerateRequest(BaseModel):
    window_mode: str = "previous_working_day"
    custom_start: str | None = None
    custom_end: str | None = None
    selected_session_ids: list[str] = Field(default_factory=list)
    language: str = "en"
    output_format: Literal["slack", "teams"] = "slack"
    enable_local_git: bool = True


class StandupDraftDTO(BaseModel):
    blocks: list[DraftBlockDTO]
    language: str
    output_format: Literal["slack", "teams"]
    rendered_slack: str
    rendered_teams: str
    editable_text: str
    generated_at: str
    provider_id: str
    model: str | None = None
    elapsed_ms: int = 0


class FormatRequest(BaseModel):
    blocks: list[DraftBlockDTO]
    output_format: Literal["slack", "teams"] = "slack"
    language: str = "en"


class FormatResponseDTO(BaseModel):
    output_format: Literal["slack", "teams"]
    formatted_text: str
