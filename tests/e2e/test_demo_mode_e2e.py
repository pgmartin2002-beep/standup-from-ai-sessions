"""End-to-end tests for Spec 007 Demo Mode & offline verification suite."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from standup_ai.cli import build_parser, main as cli_main
from standup_ai.providers.factory import create_provider
from standup_ai.providers.models import (
    AiNoteItem,
    AvailabilityState,
    DraftItem,
    ProviderAvailability,
    ProviderCategory,
    ProviderConfig,
    ProviderDetectionReport,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    StandupSynthesisDraft,
    SynthesisRequest,
    SynthesisResponse,
)
from standup_ai.web.app import create_app
from standup_ai.web.service import StandupWebService


class _StubLiveProvider:
    """Fake live provider used to test optional live switching in Demo Mode."""

    def __init__(self, *, should_fail: bool = False) -> None:
        self._should_fail = should_fail
        self.calls = 0

    @property
    def provider_id(self) -> ProviderId:
        return ProviderId.OLLAMA

    @property
    def category(self) -> ProviderCategory:
        return ProviderCategory.LOCAL_MODEL

    def probe(self) -> ProviderAvailability:
        return ProviderAvailability(
            provider_id=self.provider_id,
            category=self.category,
            state=AvailabilityState.AVAILABLE,
            reason="Stub live provider",
            detected_models=("llama3.2",),
        )

    def generate_standup(self, request: SynthesisRequest) -> SynthesisResponse:
        return self.synthesize(request)

    def synthesize(self, request: SynthesisRequest) -> SynthesisResponse:
        self.calls += 1
        if self._should_fail:
            raise ProviderError(
                code=ProviderErrorCode.ENDPOINT_ERROR,
                provider_id=self.provider_id,
                message="Simulated live provider outage",
                remediation="Switch back to demo_mock or verify Ollama is running.",
            )
        draft = StandupSynthesisDraft(
            completed_yesterday=(DraftItem(text="Live provider synthesized yesterday"),),
            planned_today=(DraftItem(text="Live provider synthesized today"),),
            blockers_approvals_decisions=(),
            ai_specific_notes=(
                AiNoteItem(
                    text="Grounded live note",
                    evidence_category="applied_validated",
                    inferred=False,
                ),
            ),
        )
        return SynthesisResponse.build(
            draft=draft,
            provider_id=self.provider_id,
            model="llama3.2",
            elapsed_ms=5,
        )


def _make_demo_client(
    tmp_path: Path,
    *,
    live_provider: _StubLiveProvider | None = None,
) -> tuple[TestClient, dict[str, str], Path]:
    forbidden_config_dir = tmp_path / "real_config_must_not_exist"

    def _factory(cfg: ProviderConfig, store: Any) -> Any:
        if cfg.provider_id == ProviderId.OLLAMA and live_provider is not None:
            return live_provider
        return create_provider(cfg, credential_store=store)

    service = StandupWebService(
        config_dir=forbidden_config_dir,
        demo_mode=True,
        provider_factory=_factory,
    )
    token = "demo-launch-token-0123456789abcdef"
    app = create_app(port=8765, service=service, launch_token=token)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    headers = {"X-Standup-Token": token}
    return client, headers, forbidden_config_dir


def _stub_detect_providers(*args: Any, **kwargs: Any) -> ProviderDetectionReport:
    return ProviderDetectionReport(
        providers=(
            ProviderAvailability(
                provider_id=ProviderId.OLLAMA,
                category=ProviderCategory.LOCAL_MODEL,
                state=AvailabilityState.AVAILABLE,
                reason="Stubbed local Ollama",
                detected_models=("llama3.2",),
            ),
        ),
        recommended_provider=ProviderId.OLLAMA,
        requires_explicit_choice=False,
        guidance="Stubbed local Ollama",
    )


def test_demo_mode_full_e2e_flow_and_host_isolation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _forbid_subprocess(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Demo mode must never invoke host subprocesses (git)")

    monkeypatch.setattr(subprocess, "run", _forbid_subprocess)
    monkeypatch.setattr("standup_ai.web.service.detect_providers", _stub_detect_providers)

    client, headers, forbidden_config_dir = _make_demo_client(tmp_path)

    # 1. Bootstrap reports demo_mode=True, skips onboarding, defaults to demo_mock
    boot = client.get("/api/bootstrap", headers=headers)
    assert boot.status_code == 200
    boot_data = boot.json()
    assert boot_data["demo_mode"] is True
    assert boot_data["onboarding_required"] is False
    assert boot_data["settings"]["provider"]["provider_id"] == "demo_mock"

    # 2. Providers list includes demo_mock first and available
    prov = client.get("/api/providers", headers=headers)
    assert prov.status_code == 200
    providers = prov.json()["providers"]
    assert providers[0]["provider_id"] == "demo_mock"
    assert providers[0]["state"] == "available"

    # 3. Preview discovers both Claude Code & Copilot CLI, enforces allowlist/denylist, redacts secrets
    prev = client.post("/api/preview", headers=headers, json={"window_mode": "previous_working_day"})
    assert prev.status_code == 200
    prev_data = prev.json()
    assert prev_data["demo_mode"] is True
    agents = {s["agent"] for s in prev_data["sessions"]}
    assert agents == {"claude_code", "copilot_cli"}
    assert prev_data["omission_summary"]["total_omitted"] == 2
    assert prev_data["redaction_summary"]["total_redactions"] >= 1
    payload_json = json.dumps(prev_data["payload"])
    assert "ghp_DemoFakeToken0123456789abcdefghijklm" not in payload_json
    evidence_categories = {item["evidence_category"] for item in prev_data["payload"]["items"]}
    assert {
        "applied_validated",
        "applied_pending_review",
        "proposed_research",
        "prose_only",
    } <= evidence_categories

    all_session_ids = [s["session_id"] for s in prev_data["sessions"]]

    # 4. Generate offline standup draft (Slack) + zero-LLM format switch to Teams
    gen_slack = client.post(
        "/api/generate",
        headers=headers,
        json={
            "window_mode": "previous_working_day",
            "selected_session_ids": all_session_ids,
            "output_format": "slack",
            "language": "en",
        },
    )
    assert gen_slack.status_code == 200
    slack_data = gen_slack.json()
    assert slack_data["provider_id"] == "demo_mock"
    assert slack_data["output_format"] == "slack"
    assert "*Completed yesterday*" in slack_data["rendered_slack"]
    assert "**Completed yesterday**" in slack_data["rendered_teams"]
    assert "[inferred]" in slack_data["rendered_slack"]
    blocker_block = next(b for b in slack_data["blocks"] if b["key"] == "blockers")
    assert any("PR #421" in line for line in blocker_block["lines"])

    reformatted = client.post(
        "/api/format",
        headers=headers,
        json={"blocks": slack_data["blocks"], "output_format": "teams", "language": "en"},
    )
    assert reformatted.status_code == 200
    assert "**Completed yesterday**" in reformatted.json()["formatted_text"]

    # 5. Session toggling excludes prose_only session -> removes [inferred] note
    non_prose_ids = [sid for sid in all_session_ids if sid != "demo-copilot-ops-99"]
    gen_toggled = client.post(
        "/api/generate",
        headers=headers,
        json={
            "window_mode": "previous_working_day",
            "selected_session_ids": non_prose_ids,
            "output_format": "slack",
            "language": "en",
        },
    )
    assert gen_toggled.status_code == 200
    toggled_slack = gen_toggled.json()["rendered_slack"]
    assert "OPS-99" not in toggled_slack
    ai_section = toggled_slack.split("*AI-specific note*", 1)[1]
    assert "[inferred]" not in ai_section

    # 6. Spanish regeneration works offline deterministically
    gen_es = client.post(
        "/api/generate",
        headers=headers,
        json={
            "window_mode": "previous_working_day",
            "selected_session_ids": all_session_ids,
            "output_format": "slack",
            "language": "es",
        },
    )
    assert gen_es.status_code == 200
    assert gen_es.json()["language"] == "es"
    assert any(
        "Implementada" in line
        for b in gen_es.json()["blocks"]
        for line in b["lines"]
    )

    # 7. Editing workspace allowlist in memory works and Reset Demo restores defaults
    upd = client.put(
        "/api/settings",
        headers=headers,
        json={
            "privacy": {
                "allowed_workspaces": [r"C:\demo-workspace\acme-payments"],
                "denied_workspaces": [],
            }
        },
    )
    assert upd.status_code == 200
    narrowed = client.post("/api/preview", headers=headers, json={"window_mode": "previous_working_day"})
    assert len(narrowed.json()["sessions"]) < len(prev_data["sessions"])

    reset = client.post("/api/demo/reset", headers=headers)
    assert reset.status_code == 200
    assert len(reset.json()["settings"]["privacy"]["allowed_workspaces"]) == 4

    # 8. Strict host isolation: config directory was never created or written to
    assert not forbidden_config_dir.exists()


def test_demo_mode_optional_live_provider_switch_and_error_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("standup_ai.web.service.detect_providers", _stub_detect_providers)
    live_ok = _StubLiveProvider(should_fail=False)
    client, headers, forbidden_config_dir = _make_demo_client(tmp_path, live_provider=live_ok)

    prev = client.post("/api/preview", headers=headers, json={"window_mode": "previous_working_day"})
    all_ids = [s["session_id"] for s in prev.json()["sessions"]]

    upd = client.put(
        "/api/settings",
        headers=headers,
        json={"provider": {"provider_id": "ollama", "model": "llama3.2"}},
    )
    assert upd.status_code == 200
    gen = client.post(
        "/api/generate",
        headers=headers,
        json={"window_mode": "previous_working_day", "selected_session_ids": all_ids},
    )
    assert gen.status_code == 200
    assert gen.json()["provider_id"] == "ollama"
    assert live_ok.calls == 1
    assert not forbidden_config_dir.exists()

    # Failing live provider surfaces clean error without crashing demo session
    live_fail = _StubLiveProvider(should_fail=True)
    client2, headers2, _ = _make_demo_client(tmp_path / "fail", live_provider=live_fail)
    client2.put(
        "/api/settings",
        headers=headers2,
        json={"provider": {"provider_id": "ollama", "model": "llama3.2"}},
    )
    failed = client2.post(
        "/api/generate",
        headers=headers2,
        json={"window_mode": "previous_working_day", "selected_session_ids": all_ids},
    )
    assert failed.status_code == 502
    assert "Simulated live provider outage" in failed.json()["detail"]

    # Falling back to demo_mock immediately recovers
    client2.put("/api/settings", headers=headers2, json={"provider": {"provider_id": "demo_mock"}})
    recovered = client2.post(
        "/api/generate",
        headers=headers2,
        json={"window_mode": "previous_working_day", "selected_session_ids": all_ids},
    )
    assert recovered.status_code == 200
    assert recovered.json()["provider_id"] == "demo_mock"


def test_non_demo_mode_rejects_demo_reset_and_demo_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("standup_ai.web.service.detect_providers", _stub_detect_providers)
    service = StandupWebService(config_dir=tmp_path / "normal_cfg", demo_mode=False)
    token = "normal-launch-token-0123456789abcdef"
    app = create_app(port=8766, service=service, launch_token=token)
    client = TestClient(app, base_url="http://127.0.0.1:8766")
    headers = {"X-Standup-Token": token}

    reset = client.post("/api/demo/reset", headers=headers)
    assert reset.status_code == 400

    prov = client.get("/api/providers", headers=headers)
    assert prov.status_code == 200
    assert all(p["provider_id"] != "demo_mock" for p in prov.json()["providers"])

    bad_upd = client.put(
        "/api/settings",
        headers=headers,
        json={"provider": {"provider_id": "demo_mock"}},
    )
    assert bad_upd.status_code == 400


def test_cli_demo_flag_wires_demo_mode_and_prints_banner(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    parser = build_parser()
    args = parser.parse_args(["--demo", "--no-browser"])
    assert args.demo is True

    captured: dict[str, Any] = {}

    class _FakeService:
        def __init__(self, *, config_dir: Any = None, demo_mode: bool = False) -> None:
            captured["demo_mode"] = demo_mode

    monkeypatch.setattr("standup_ai.cli.StandupWebService", _FakeService)
    monkeypatch.setattr("standup_ai.cli.create_app", lambda **kwargs: object())

    rc = cli_main(["--demo", "--no-browser"], server_runner=lambda server, socks: None)
    assert rc == 0
    assert captured["demo_mode"] is True
    out = capsys.readouterr().out
    assert "DEMO MODE" in out
