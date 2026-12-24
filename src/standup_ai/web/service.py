"""Application service orchestrating Specs 001–005 for the local standup web UI."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from standup_ai.config import (
    PrivacySettings,
    StandupPreferences,
    default_config_dir,
    load_privacy_settings,
    load_provider_config,
    load_standup_preferences,
    load_working_schedule,
    save_privacy_settings,
    save_provider_config,
    save_standup_preferences,
    save_working_schedule,
)
from standup_ai.demo.loader import load_demo_dataset
from standup_ai.demo.models import DemoDataset
from standup_ai.demo.provider import DemoOfflineProvider
from standup_ai.draft.formatter import render_standup
from standup_ai.draft.generator import generate_standup_draft
from standup_ai.draft.localization import default_template, empty_block_question
from standup_ai.draft.models import (
    BlockKey,
    DraftBlock,
    FormattedDraftItem,
    GenerationOptions,
    OutputFormat,
    StandupDraft,
    StandupTemplate,
)
from standup_ai.ingestion.paths import (
    SessionSourcePaths,
    normalize_workspace_path,
    resolve_default_paths,
)
from standup_ai.models import IngestionWarning, TimeWindow, TimeWindowMode, WorkingSchedule
from standup_ai.privacy.models import CompactedSession, PrivacyPipelineResult
from standup_ai.privacy.pipeline import run_privacy_pipeline
from standup_ai.privacy.workspace import discover_workspaces
from standup_ai.providers.contract import CredentialStore, LLMProvider
from standup_ai.providers.credentials import OsKeyringCredentialStore
from standup_ai.providers.detection import detect_providers
from standup_ai.providers.factory import create_provider
from standup_ai.providers.models import (
    CredentialReference,
    ProviderConfig,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
)
from standup_ai.signals.models import EnrichmentReport, EvidenceCategory
from standup_ai.signals.pipeline import enrich_sessions
from standup_ai.sources.contract import SourceStatus
from standup_ai.state import load_last_generated_at
from standup_ai.time_window import compute_time_window
from standup_ai.web.schemas import (
    BootstrapResponseDTO,
    DiscoveredWorkspaceDTO,
    DraftBlockDTO,
    EmptyStateActionDTO,
    EmptyStateDiagnosticDTO,
    FormatRequest,
    FormatResponseDTO,
    GenerateRequest,
    OmissionSummaryDTO,
    PreviewRequest,
    PrivacySettingsDTO,
    ProviderAvailabilityDTO,
    ProviderDetectionDTO,
    ProviderSettingsDTO,
    RedactionSummaryDTO,
    SessionPreviewItemDTO,
    SettingsResponseDTO,
    SourceStatusItemDTO,
    StandupDraftDTO,
    StandupPreferencesDTO,
    StandupPreviewDTO,
    TimeWindowDTO,
    UpdateSettingsRequest,
    WarningItemDTO,
    WorkingScheduleDTO,
    WorkspaceDiscoveryDTO,
)

_API_KEY_PROVIDERS = frozenset(
    {
        ProviderId.OPENAI,
        ProviderId.ANTHROPIC,
        ProviderId.GITHUB_MODELS,
    }
)

_EVIDENCE_CATEGORY_MAP = {
    EvidenceCategory.APPLIED_VALIDATED: "applied_validated",
    EvidenceCategory.APPLIED_PENDING_REVIEW: "applied_pending_review",
    EvidenceCategory.PROPOSED_RESEARCH: "proposed_research",
    EvidenceCategory.PROSE_INFERRED: "prose_only",
}


def _serialize_payload(payload: RedactedPayload) -> dict[str, Any]:
    return {
        "window_start_iso": payload.window_start_iso,
        "window_end_iso": payload.window_end_iso,
        "redacted": payload.redacted,
        "source_session_count": payload.source_session_count,
        "omitted_session_count": payload.omitted_session_count,
        "items": [asdict(item) for item in payload.items],
    }


def _map_source_status(status: SourceStatus) -> str:
    if status is SourceStatus.OK:
        return "active"
    if status is SourceStatus.PARTIAL:
        return "warning"
    if status is SourceStatus.ERROR:
        return "unavailable"
    return "skipped"


class _InMemoryCredentialStore:
    """Ephemeral in-memory credential store used in --demo mode so OS keyring is never touched."""

    def __init__(self) -> None:
        self._secrets: dict[tuple[str, str], str] = {}

    def get_secret(self, ref: CredentialReference) -> str | None:
        return self._secrets.get((ref.service_name, ref.account_name))

    def set_secret(self, ref: CredentialReference, value: str) -> None:
        self._secrets[(ref.service_name, ref.account_name)] = value

    def delete_secret(self, ref: CredentialReference) -> None:
        self._secrets.pop((ref.service_name, ref.account_name), None)


class StandupWebService:
    """Orchestrates discovery, settings, preview, generation, and formatting."""

    def __init__(
        self,
        *,
        config_dir: Path | None = None,
        paths: SessionSourcePaths | None = None,
        credential_store: CredentialStore | None = None,
        provider_factory: Callable[[ProviderConfig, CredentialStore], LLMProvider] | None = None,
        now_fn: Callable[[], datetime] | None = None,
        demo_mode: bool = False,
        demo_dataset: DemoDataset | None = None,
    ) -> None:
        self._demo_mode = bool(demo_mode)
        self._demo_dataset: DemoDataset | None = None
        self._demo_privacy: PrivacySettings | None = None
        self._demo_schedule: WorkingSchedule | None = None
        self._demo_provider_cfg: ProviderConfig | None = None
        self._demo_preferences: StandupPreferences | None = None
        self._demo_last_generated_at: datetime | None = None

        self._provider_factory = provider_factory or (
            lambda cfg, store: create_provider(cfg, credential_store=store)
        )

        if self._demo_mode:
            dataset = demo_dataset or load_demo_dataset()
            self._demo_dataset = dataset
            self._config_dir = config_dir or Path(".")
            self._paths = SessionSourcePaths(
                claude_projects_dir=dataset.claude_projects_dir,
                copilot_home_dir=dataset.copilot_home_dir,
            )
            self._credential_store = credential_store or _InMemoryCredentialStore()
            self._now_fn = now_fn or (lambda: dataset.reference_now)
            self._init_demo_state()
        else:
            self._config_dir = config_dir or default_config_dir()
            self._paths = paths or resolve_default_paths()
            self._credential_store = credential_store or OsKeyringCredentialStore()
            self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))

    def _init_demo_state(self) -> None:
        assert self._demo_dataset is not None
        self._demo_privacy = PrivacySettings(
            workspace_allowlist=self._demo_dataset.default_allowlist,
            workspace_denylist=self._demo_dataset.default_denylist,
        )
        self._demo_schedule = WorkingSchedule(timezone="UTC")
        self._demo_provider_cfg = ProviderConfig(provider_id=ProviderId.DEMO_MOCK)
        self._demo_preferences = StandupPreferences()
        self._demo_last_generated_at = None
        if isinstance(self._credential_store, _InMemoryCredentialStore):
            self._credential_store = _InMemoryCredentialStore()

    @property
    def demo_mode(self) -> bool:
        return self._demo_mode

    def reset_demo(self) -> BootstrapResponseDTO:
        if not self._demo_mode:
            raise ValueError("Demo reset is only available in --demo mode")
        self._init_demo_state()
        return self.get_bootstrap()

    @property
    def config_dir(self) -> Path:
        return self._config_dir

    @property
    def state_path(self) -> Path:
        return self._config_dir / "state.json"

    @property
    def privacy_path(self) -> Path:
        return self._config_dir / "privacy.json"

    @property
    def schedule_path(self) -> Path:
        return self._config_dir / "schedule.json"

    @property
    def provider_path(self) -> Path:
        return self._config_dir / "provider.json"

    @property
    def preferences_path(self) -> Path:
        return self._config_dir / "standup_preferences.json"

    def _load_all_settings(
        self,
    ) -> tuple[PrivacySettings, WorkingSchedule, ProviderConfig, StandupPreferences]:
        if self._demo_mode:
            assert self._demo_privacy is not None
            assert self._demo_schedule is not None
            assert self._demo_provider_cfg is not None
            assert self._demo_preferences is not None
            return (
                self._demo_privacy,
                self._demo_schedule,
                self._demo_provider_cfg,
                self._demo_preferences,
            )
        privacy, _ = load_privacy_settings(self.privacy_path)
        schedule, _ = load_working_schedule(self.schedule_path)
        provider_cfg, _ = load_provider_config(self.provider_path)
        if provider_cfg is None:
            provider_cfg = ProviderConfig(provider_id=ProviderId.COPILOT_CLI)
        prefs, _ = load_standup_preferences(self.preferences_path)
        return privacy, schedule, provider_cfg, prefs

    def _has_credential(self, provider_cfg: ProviderConfig) -> bool:
        if provider_cfg.provider_id not in _API_KEY_PROVIDERS:
            return False
        ref = provider_cfg.credential_ref or CredentialReference.for_provider(
            provider_cfg.provider_id
        )
        try:
            secret = self._credential_store.get_secret(ref)
            return bool(secret and secret.strip())
        except Exception:
            return False

    def get_settings(self) -> SettingsResponseDTO:
        privacy, schedule, provider_cfg, prefs = self._load_all_settings()
        return SettingsResponseDTO(
            privacy=PrivacySettingsDTO(
                allowed_workspaces=list(privacy.workspace_allowlist),
                denied_workspaces=list(privacy.workspace_denylist),
            ),
            schedule=WorkingScheduleDTO(
                working_days=sorted(schedule.working_days),
                timezone=schedule.timezone,
                holidays=sorted(day.isoformat() for day in schedule.holidays),
            ),
            provider=ProviderSettingsDTO(
                provider_id=provider_cfg.provider_id.value,
                model=provider_cfg.model,
                base_url=provider_cfg.base_url,
                cli_path=provider_cfg.executable_path,
                timeout_seconds=provider_cfg.timeout_seconds,
                has_credential=self._has_credential(provider_cfg),
            ),
            preferences=StandupPreferencesDTO(
                language=prefs.language,
                output_format=prefs.output_format.value,  # type: ignore[arg-type]
                custom_template=(
                    prefs.custom_template.to_dict() if prefs.custom_template else None
                ),
            ),
            onboarding_required=len(privacy.workspace_allowlist) == 0,
        )

    def update_settings(self, request: UpdateSettingsRequest) -> SettingsResponseDTO:
        privacy, schedule, provider_cfg, prefs = self._load_all_settings()

        if request.privacy is not None:
            new_privacy = PrivacySettings(
                workspace_allowlist=tuple(request.privacy.allowed_workspaces),
                workspace_denylist=tuple(request.privacy.denied_workspaces),
                max_tool_output_chars=privacy.max_tool_output_chars,
                max_message_chars=privacy.max_message_chars,
                max_session_chars=privacy.max_session_chars,
            )
            if self._demo_mode:
                self._demo_privacy = new_privacy
            else:
                save_privacy_settings(new_privacy, self.privacy_path)

        if request.schedule is not None:
            parsed_holidays = frozenset(
                date.fromisoformat(item) for item in request.schedule.holidays
            )
            new_schedule = WorkingSchedule(
                working_days=frozenset(request.schedule.working_days),
                timezone=request.schedule.timezone,
                holidays=parsed_holidays,
            )
            if self._demo_mode:
                self._demo_schedule = new_schedule
            else:
                save_working_schedule(new_schedule, self.schedule_path)

        if request.provider is not None:
            pid = ProviderId(request.provider.provider_id)
            if pid is ProviderId.DEMO_MOCK and not self._demo_mode:
                raise ValueError("Provider 'demo_mock' is only available in --demo mode")
            cred_ref = (
                CredentialReference.for_provider(pid)
                if pid in _API_KEY_PROVIDERS
                else None
            )
            new_provider = ProviderConfig(
                provider_id=pid,
                model=request.provider.model or None,
                base_url=request.provider.base_url or None,
                executable_path=request.provider.cli_path or None,
                timeout_seconds=request.provider.timeout_seconds,
                credential_ref=cred_ref,
            )
            if self._demo_mode:
                self._demo_provider_cfg = new_provider
            else:
                save_provider_config(new_provider, self.provider_path)
            provider_cfg = new_provider

        if request.api_key is not None and request.api_key.strip():
            pid = provider_cfg.provider_id
            if pid not in _API_KEY_PROVIDERS:
                raise ValueError(
                    f"API key can only be stored for API-key providers, not '{pid.value}'"
                )
            ref = provider_cfg.credential_ref or CredentialReference.for_provider(pid)
            self._credential_store.set_secret(ref, request.api_key.strip())

        if request.preferences is not None:
            custom_tpl = (
                StandupTemplate.from_dict(request.preferences.custom_template)
                if request.preferences.custom_template is not None
                else None
            )
            new_prefs = StandupPreferences(
                language=request.preferences.language,
                output_format=OutputFormat(request.preferences.output_format),
                custom_template=custom_tpl,
            )
            if self._demo_mode:
                self._demo_preferences = new_prefs
            else:
                save_standup_preferences(new_prefs, self.preferences_path)

        return self.get_settings()

    def discover_workspaces(self) -> WorkspaceDiscoveryDTO:
        privacy, _, _, _ = self._load_all_settings()
        result = discover_workspaces(self._paths, privacy)
        return WorkspaceDiscoveryDTO(
            searched_paths=list(result.searched_paths),
            workspaces=[
                DiscoveredWorkspaceDTO(
                    workspace_path=item.workspace_path,
                    session_count=item.session_count,
                    agents=[agent.value for agent in item.agents],
                    status=item.status.value,
                )
                for item in result.workspaces
            ],
            missing_workspace_sessions=result.missing_workspace_sessions,
        )

    def detect_providers(self) -> ProviderDetectionDTO:
        report = detect_providers(credential_store=self._credential_store)
        items = [
            ProviderAvailabilityDTO(
                provider_id=item.provider_id.value,
                category=item.category.value,
                state=item.state.value,
                reason=item.reason,
                detected_models=list(item.detected_models),
            )
            for item in report.providers
        ]
        if self._demo_mode:
            demo_avail = DemoOfflineProvider().probe()
            items.insert(
                0,
                ProviderAvailabilityDTO(
                    provider_id=demo_avail.provider_id.value,
                    category=demo_avail.category.value,
                    state=demo_avail.state.value,
                    reason=demo_avail.reason,
                    detected_models=list(demo_avail.detected_models),
                ),
            )
            return ProviderDetectionDTO(
                providers=items,
                recommended=ProviderId.DEMO_MOCK.value,
                recommended_reason=(
                    "Demo Mode uses the built-in deterministic offline synthesizer by default; "
                    "you can also optionally switch to a live provider."
                ),
            )
        return ProviderDetectionDTO(
            providers=items,
            recommended=(
                report.recommended_provider.value if report.recommended_provider else None
            ),
            recommended_reason=report.guidance,
        )

    def get_bootstrap(self) -> BootstrapResponseDTO:
        settings = self.get_settings()
        discovered = self.discover_workspaces()
        providers = self.detect_providers()
        if self._demo_mode:
            last_gen = self._demo_last_generated_at
        else:
            last_gen, _ = load_last_generated_at(self.state_path)
        return BootstrapResponseDTO(
            onboarding_required=settings.onboarding_required,
            demo_mode=self._demo_mode,
            settings=settings,
            discovered_workspaces=discovered,
            providers=providers,
            last_generated_at=last_gen.isoformat() if last_gen else None,
            searched_paths=discovered.searched_paths,
        )

    def _resolve_time_window(
        self,
        window_mode: str,
        custom_start: str | None,
        custom_end: str | None,
        schedule: WorkingSchedule,
        last_generated_at: datetime | None,
    ) -> tuple[TimeWindow, list[IngestionWarning]]:
        if window_mode == "custom":
            if not custom_start or not custom_end:
                raise ValueError("custom_start and custom_end are required for custom window mode")
            try:
                zone = ZoneInfo(schedule.timezone)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError(f"Invalid IANA timezone: {schedule.timezone}") from exc
            start_dt = datetime.fromisoformat(custom_start)
            end_dt = datetime.fromisoformat(custom_end)
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=zone)
            if end_dt.tzinfo is None:
                end_dt = end_dt.replace(tzinfo=zone)
            if start_dt >= end_dt:
                raise ValueError("custom_start must be earlier than custom_end")
            return (
                TimeWindow(
                    start=start_dt.astimezone(zone),
                    end=end_dt.astimezone(zone),
                    mode=TimeWindowMode.PREVIOUS_WORKING_DAY,
                    timezone=schedule.timezone,
                    fallback_used=False,
                ),
                [],
            )

        mode = TimeWindowMode(window_mode)
        return compute_time_window(
            mode=mode,
            schedule=schedule,
            now=self._now_fn(),
            last_generated_at=last_generated_at,
        )

    def _build_redacted_payload(
        self,
        privacy_result: PrivacyPipelineResult,
        selected_sessions: tuple[CompactedSession, ...],
        enrichment: EnrichmentReport,
    ) -> RedactedPayload:
        unchecked_count = len(privacy_result.sessions) - len(selected_sessions)
        omitted_total = privacy_result.omissions.total_omitted + max(0, unchecked_count)

        session_by_id = {session.session_id: session for session in selected_sessions}
        work_items: list[RedactedWorkItem] = []

        for item in enrichment.work_items:
            evidence_category = _EVIDENCE_CATEGORY_MAP.get(
                item.primary_category, "proposed_research"
            )
            signals: list[str] = []
            for ev in item.evidence:
                signals.append(ev.summary)
            for commit in item.commits:
                signals.append(f"git commit {commit.short_sha}: {commit.subject}")
            if item.edited_files:
                signals.append(f"edited files: {', '.join(item.edited_files[:5])}")

            if self._demo_mode and self._demo_dataset is not None:
                item_ws_norm = (
                    normalize_workspace_path(item.workspace_paths[0])
                    if item.workspace_paths
                    else None
                )
                opt = self._demo_dataset.optional_context
                for gh in opt.github_items:
                    if (item.ticket_key and gh.ticket_key == item.ticket_key) or (
                        not item.ticket_key
                        and item_ws_norm
                        and normalize_workspace_path(gh.workspace) == item_ws_norm
                    ):
                        signals.append(f"[github] PR #{gh.pr_number} ({gh.state}): {gh.title}")
                        if gh.review_note:
                            signals.append(f"[github-blocker] PR #{gh.pr_number}: {gh.review_note}")
                for jira in opt.jira_items:
                    if item.ticket_key and jira.ticket_key == item.ticket_key:
                        signals.append(f"[jira] {jira.ticket_key} ({jira.status}): {jira.summary}")
                        if jira.planned_next:
                            signals.append(f"[jira-next] {jira.planned_next}")
                for cal in opt.calendar_items:
                    if (
                        cal.day_bucket == "today"
                        and cal.workspace is not None
                        and item_ws_norm is not None
                        and normalize_workspace_path(cal.workspace) == item_ws_norm
                    ):
                        signals.append(f"[calendar-today] {cal.title}")

            summary_parts: list[str] = []
            for sid in item.session_ids:
                sess = session_by_id.get(sid)
                if sess and sess.summary:
                    summary_parts.append(sess.summary)
                elif sess and sess.events:
                    summary_parts.append(sess.events[0].text[:160])
            if not summary_parts and item.evidence:
                summary_parts.append(item.evidence[0].summary)
            summary = "; ".join(dict.fromkeys(summary_parts)) or f"Work in {item.work_item_id}"

            ts = item.last_activity_at or item.first_activity_at
            work_items.append(
                RedactedWorkItem(
                    summary=summary,
                    workspace=item.workspace_paths[0] if item.workspace_paths else None,
                    ticket_key=item.ticket_key,
                    evidence_category=evidence_category,
                    signals=tuple(dict.fromkeys(signals))[:10],
                    timestamp_iso=ts.isoformat() if ts else None,
                )
            )

        # Fallback if selected sessions produced no enriched work_items
        if not work_items and selected_sessions:
            for sess in selected_sessions:
                text = sess.summary or (sess.events[0].text[:160] if sess.events else sess.session_id)
                last_ts = sess.events[-1].timestamp.isoformat() if sess.events else None
                work_items.append(
                    RedactedWorkItem(
                        summary=text,
                        workspace=sess.workspace_path,
                        evidence_category="prose_only",
                        signals=tuple(f"edited: {p}" for p in sess.edited_files[:5]),
                        timestamp_iso=last_ts,
                    )
                )

        return RedactedPayload(
            items=tuple(work_items),
            window_start_iso=privacy_result.time_window.start.isoformat(),
            window_end_iso=privacy_result.time_window.end.isoformat(),
            redacted=True,
            source_session_count=len(selected_sessions),
            omitted_session_count=omitted_total,
        )

    def _run_selection_pipeline(
        self,
        *,
        window_mode: str,
        custom_start: str | None,
        custom_end: str | None,
        selected_session_ids: list[str] | None,
        enable_local_git: bool,
    ) -> tuple[
        PrivacySettings,
        TimeWindow,
        datetime | None,
        PrivacyPipelineResult,
        tuple[CompactedSession, ...],
        EnrichmentReport,
        RedactedPayload,
        list[IngestionWarning],
    ]:
        privacy, schedule, _, _ = self._load_all_settings()
        if self._demo_mode:
            last_gen = self._demo_last_generated_at
            state_warn = None
        else:
            last_gen, state_warn = load_last_generated_at(self.state_path)
        window, window_warnings = self._resolve_time_window(
            window_mode, custom_start, custom_end, schedule, last_gen
        )
        if state_warn is not None:
            window_warnings = [*window_warnings, state_warn]
        privacy_result = run_privacy_pipeline(
            time_window=window,
            settings=privacy,
            paths=self._paths,
        )

        if selected_session_ids is None:
            selected_sessions = privacy_result.sessions
        else:
            allowed_ids = set(selected_session_ids)
            selected_sessions = tuple(
                sess for sess in privacy_result.sessions if sess.session_id in allowed_ids
            )

        filtered_privacy = PrivacyPipelineResult(
            time_window=privacy_result.time_window,
            searched_paths=privacy_result.searched_paths,
            sessions=selected_sessions,
            omissions=privacy_result.omissions,
            redactions=privacy_result.redactions,
            compaction=privacy_result.compaction,
            warnings=privacy_result.warnings,
        )
        if self._demo_mode and self._demo_dataset is not None:
            enrichment = enrich_sessions(
                filtered_privacy,
                enable_local_git=enable_local_git,
                external_merge_signals=self._demo_dataset.external_merge_signals,
                git_snapshots_override=self._demo_dataset.git_snapshots,
            )
        else:
            enrichment = enrich_sessions(
                filtered_privacy,
                enable_local_git=enable_local_git,
            )
        payload = self._build_redacted_payload(privacy_result, selected_sessions, enrichment)
        all_warnings = [*window_warnings, *enrichment.warnings]
        return (
            privacy,
            window,
            last_gen,
            privacy_result,
            selected_sessions,
            enrichment,
            payload,
            all_warnings,
        )

    def _build_empty_state(
        self,
        *,
        privacy: PrivacySettings,
        window: TimeWindow,
        window_mode: str,
        privacy_result: PrivacyPipelineResult,
        selected_sessions: tuple[CompactedSession, ...],
    ) -> EmptyStateDiagnosticDTO | None:
        window_dto = TimeWindowDTO(
            start=window.start.isoformat(),
            end=window.end.isoformat(),
            mode=window_mode,
            timezone=window.timezone,
            fallback_used=window.fallback_used,
        )
        searched = list(privacy_result.searched_paths)
        allowed = list(privacy.workspace_allowlist)
        denied = list(privacy.workspace_denylist)

        if not privacy.workspace_allowlist:
            return EmptyStateDiagnosticDTO(
                reason_code="empty_allowlist",
                title="No workspaces are allowlisted yet",
                explanation=(
                    "For your privacy, standup-ai only reads sessions inside workspaces "
                    "you explicitly allowlist. Add at least one workspace folder to begin."
                ),
                searched_paths=searched,
                time_window=window_dto,
                allowed_workspaces=allowed,
                denied_workspaces=denied,
                actions=[
                    EmptyStateActionDTO(
                        action_id="open-onboarding",
                        label="Select Workspaces",
                        kind="open_onboarding",
                    ),
                    EmptyStateActionDTO(
                        action_id="open-settings",
                        label="Open Settings",
                        kind="open_settings",
                    ),
                ],
            )

        if not privacy_result.sessions:
            return EmptyStateDiagnosticDTO(
                reason_code="no_sessions_in_window",
                title="No matching AI sessions found in this time window",
                explanation=(
                    "No Claude Code or Copilot CLI sessions matched your allowlisted "
                    "workspaces during the active time window. Try widening the window "
                    "or adding another workspace root."
                ),
                searched_paths=searched,
                time_window=window_dto,
                allowed_workspaces=allowed,
                denied_workspaces=denied,
                actions=[
                    EmptyStateActionDTO(
                        action_id="widen-48h",
                        label="Try Last 48 Hours",
                        kind="widen_window",
                        value="last_48h",
                    ),
                    EmptyStateActionDTO(
                        action_id="widen-72h",
                        label="Try Last 72 Hours",
                        kind="widen_window",
                        value="last_72h",
                    ),
                    EmptyStateActionDTO(
                        action_id="edit-allowlist",
                        label="Edit Allowlist",
                        kind="open_settings",
                    ),
                ],
            )

        if not selected_sessions:
            return EmptyStateDiagnosticDTO(
                reason_code="all_sessions_unchecked",
                title="All matched sessions are unchecked",
                explanation=(
                    "Select at least one session checkbox above to build the redacted "
                    "payload and generate your standup draft."
                ),
                searched_paths=searched,
                time_window=window_dto,
                allowed_workspaces=allowed,
                denied_workspaces=denied,
                actions=[
                    EmptyStateActionDTO(
                        action_id="select-all",
                        label="Select All Matched Sessions",
                        kind="select_all",
                    ),
                ],
            )

        return None

    def build_preview(self, request: PreviewRequest) -> StandupPreviewDTO:
        (
            privacy,
            window,
            last_gen,
            privacy_result,
            selected_sessions,
            enrichment,
            payload,
            all_warnings,
        ) = self._run_selection_pipeline(
            window_mode=request.window_mode,
            custom_start=request.custom_start,
            custom_end=request.custom_end,
            selected_session_ids=request.selected_session_ids,
            enable_local_git=request.enable_local_git,
        )

        selected_ids = {s.session_id for s in selected_sessions}
        session_dtos: list[SessionPreviewItemDTO] = []
        for sess in privacy_result.sessions:
            first_ts = sess.events[0].timestamp.isoformat() if sess.events else None
            last_ts = sess.events[-1].timestamp.isoformat() if sess.events else None
            session_dtos.append(
                SessionPreviewItemDTO(
                    session_id=sess.session_id,
                    agent=sess.agent.value,
                    workspace_path=sess.workspace_path,
                    summary=sess.summary or (sess.events[0].text[:120] if sess.events else None),
                    event_count=len(sess.events),
                    first_event_at=first_ts,
                    last_event_at=last_ts,
                    redaction_count=sess.redaction_count,
                    selected=sess.session_id in selected_ids,
                )
            )

        source_dtos: list[SourceStatusItemDTO] = [
            SourceStatusItemDTO(
                source_name="Local AI Sessions (Claude Code & Copilot CLI)",
                status="warning" if privacy_result.warnings else "active",
                reason=(
                    f"{len(privacy_result.sessions)} session(s) matched"
                    if not privacy_result.warnings
                    else f"{len(privacy_result.sessions)} session(s) matched with {len(privacy_result.warnings)} warning(s)"
                ),
                warning_count=len(privacy_result.warnings),
            )
        ]
        for src in enrichment.sources:
            status_str = _map_source_status(src.status)
            reason = src.skip_reason or f"{len(src.items)} workspace(s) inspected"
            source_dtos.append(
                SourceStatusItemDTO(
                    source_name=src.source_id,
                    status=status_str,  # type: ignore[arg-type]
                    reason=reason,
                    warning_count=len(src.warnings),
                )
            )

        if self._demo_mode and self._demo_dataset is not None:
            opt = self._demo_dataset.optional_context
            source_dtos.extend(
                [
                    SourceStatusItemDTO(
                        source_name="github (demo)",
                        status="active",
                        reason=f"{len(opt.github_items)} synthetic PR(s) loaded",
                        warning_count=0,
                    ),
                    SourceStatusItemDTO(
                        source_name="jira (demo)",
                        status="active",
                        reason=f"{len(opt.jira_items)} synthetic ticket(s) loaded",
                        warning_count=0,
                    ),
                    SourceStatusItemDTO(
                        source_name="calendar (demo)",
                        status="active",
                        reason=f"{len(opt.calendar_items)} synthetic meeting(s) loaded",
                        warning_count=0,
                    ),
                ]
            )

        window_dto = TimeWindowDTO(
            start=window.start.isoformat(),
            end=window.end.isoformat(),
            mode=request.window_mode,
            timezone=window.timezone,
            fallback_used=window.fallback_used,
        )

        empty_state = self._build_empty_state(
            privacy=privacy,
            window=window,
            window_mode=request.window_mode,
            privacy_result=privacy_result,
            selected_sessions=selected_sessions,
        )

        return StandupPreviewDTO(
            demo_mode=self._demo_mode,
            time_window=window_dto,
            last_generated_at=last_gen.isoformat() if last_gen else None,
            searched_paths=list(privacy_result.searched_paths),
            allowed_workspaces=list(privacy.workspace_allowlist),
            denied_workspaces=list(privacy.workspace_denylist),
            sessions=session_dtos,
            sources=source_dtos,
            warnings=[
                WarningItemDTO(
                    code=w.code.value,
                    message=w.message,
                    source_path=w.source_path,
                )
                for w in all_warnings
            ],
            redaction_summary=RedactionSummaryDTO(
                total_redactions=privacy_result.redactions.total_redactions,
                counts_by_category={
                    cat.value: count
                    for cat, count in privacy_result.redactions.counts_by_category.items()
                    if count > 0
                },
                counts_by_session=dict(privacy_result.redactions.counts_by_session),
            ),
            omission_summary=OmissionSummaryDTO(
                total_omitted=privacy_result.omissions.total_omitted,
                counts_by_reason={
                    reason.value: count
                    for reason, count in privacy_result.omissions.counts_by_reason.items()
                    if count > 0
                },
                excluded_workspaces=list(privacy_result.omissions.excluded_workspaces),
            ),
            payload=_serialize_payload(payload),
            empty_state=empty_state,
        )

    def generate_draft(self, request: GenerateRequest) -> StandupDraftDTO:
        if not request.selected_session_ids:
            raise ValueError("Select at least one session before generating a standup draft")

        _, _, provider_cfg, prefs = self._load_all_settings()
        (
            _,
            _,
            _,
            _,
            selected_sessions,
            _,
            payload,
            _,
        ) = self._run_selection_pipeline(
            window_mode=request.window_mode,
            custom_start=request.custom_start,
            custom_end=request.custom_end,
            selected_session_ids=request.selected_session_ids,
            enable_local_git=request.enable_local_git,
        )

        if not selected_sessions:
            raise ValueError("None of the selected session IDs matched the active time window")

        provider = self._provider_factory(provider_cfg, self._credential_store)
        out_fmt = OutputFormat(request.output_format)
        now = self._now_fn()
        options = GenerationOptions(
            language=request.language or prefs.language,
            output_format=out_fmt,
            template=prefs.custom_template,
            record_timestamp=not self._demo_mode,
        )
        draft = generate_standup_draft(
            payload=payload,
            provider=provider,
            options=options,
            state_path=None if self._demo_mode else self.state_path,
            now=now,
        )
        if self._demo_mode:
            self._demo_last_generated_at = now

        rendered_slack = draft.render(OutputFormat.SLACK)
        rendered_teams = draft.render(OutputFormat.TEAMS)
        active_text = rendered_slack if out_fmt is OutputFormat.SLACK else rendered_teams

        block_dtos: list[DraftBlockDTO] = []
        for block in draft.blocks:
            lines = [item.text for item in block.items]
            block_dtos.append(
                DraftBlockDTO(
                    key=block.key.value,
                    heading=block.heading,
                    lines=lines,
                    empty_prompt=block.empty_question,
                )
            )

        return StandupDraftDTO(
            blocks=block_dtos,
            language=draft.language,
            output_format=out_fmt.value,  # type: ignore[arg-type]
            rendered_slack=rendered_slack,
            rendered_teams=rendered_teams,
            editable_text=active_text,
            generated_at=draft.generated_at.isoformat(),
            provider_id=draft.provider_id,
            model=draft.model,
            elapsed_ms=draft.elapsed_ms,
        )

    def format_draft(self, request: FormatRequest) -> FormatResponseDTO:
        out_fmt = OutputFormat(request.output_format)
        lang = request.language or "en"
        base_template = default_template(lang)

        blocks_by_key = {b.key: b for b in request.blocks}
        ordered_blocks: list[DraftBlock] = []
        for key in (
            BlockKey.COMPLETED_YESTERDAY,
            BlockKey.PLANNED_TODAY,
            BlockKey.BLOCKERS,
            BlockKey.AI_NOTE,
        ):
            dto = blocks_by_key.get(key.value)
            heading = (
                dto.heading.strip()
                if dto and dto.heading.strip()
                else base_template.headings[key]
            )
            raw_lines = [line.strip() for line in (dto.lines if dto else []) if line.strip()][:6]
            items: list[FormattedDraftItem] = []
            for line in raw_lines:
                inferred = "[inferred]" in line.lower()
                ev_cat = (
                    ("prose_only" if inferred else "applied_pending_review")
                    if key is BlockKey.AI_NOTE
                    else None
                )
                items.append(
                    FormattedDraftItem(
                        text=line,
                        evidence_category=ev_cat,
                        inferred=inferred,
                    )
                )
            empty_q = None
            if not items:
                empty_q = (
                    dto.empty_prompt.strip()
                    if dto and dto.empty_prompt and dto.empty_prompt.strip()
                    else empty_block_question(key, lang)
                )
            ordered_blocks.append(
                DraftBlock(
                    key=key,
                    heading=heading,
                    items=tuple(items),
                    empty_question=empty_q,
                )
            )

        template = StandupTemplate(
            headings={block.key: block.heading for block in ordered_blocks},
            block_order=tuple(block.key for block in ordered_blocks),
        )
        draft = StandupDraft(
            blocks=tuple(ordered_blocks),
            language=lang,
            output_format=out_fmt,
            template=template,
            editable_text="",
            generated_at=self._now_fn().astimezone(timezone.utc),
            provider_id="formatter",
        )
        formatted = render_standup(draft, output_format=out_fmt, template=template)
        return FormatResponseDTO(
            output_format=out_fmt.value,  # type: ignore[arg-type]
            formatted_text=formatted,
        )
