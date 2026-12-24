"""Integration tests for the local standup web UI API (Spec 006 — US1, US2, US3, US5)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.providers.credentials import InMemoryCredentialStore
from standup_ai.providers.models import (
    AiNoteItem,
    DraftItem,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    StandupSynthesisDraft,
    SynthesisRequest,
    SynthesisResponse,
)
from standup_ai.web.app import create_app
from standup_ai.web.security import TOKEN_HEADER, generate_launch_token
from standup_ai.web.service import StandupWebService


class _StubProvider:
    def __init__(self, *, fail_error: ProviderError | None = None) -> None:
        self.calls: list[SynthesisRequest] = []
        self._fail_error = fail_error

    def generate_standup(self, request: SynthesisRequest) -> SynthesisResponse:
        self.calls.append(request)
        if self._fail_error is not None:
            raise self._fail_error
        items = [
            DraftItem(text=f"Worked on {item.summary}", ticket_key=item.ticket_key)
            for item in request.payload.items
        ] or [DraftItem(text="Reviewed local progress")]
        draft = StandupSynthesisDraft(
            completed_yesterday=tuple(items),
            planned_today=(DraftItem(text="Continue integration verification"),),
            blockers_approvals_decisions=(),
            ai_specific_notes=(
                AiNoteItem(
                    text="AI-assisted edits ready for review",
                    evidence_category="applied_pending_review",
                    inferred=False,
                ),
            ),
        )
        return SynthesisResponse.build(
            draft=draft,
            provider_id="stub_provider",
            model="stub-1",
            elapsed_ms=12,
        )


def _write_claude_session(
    claude_dir: Path,
    filename: str,
    *,
    session_id: str,
    cwd: str,
    timestamp: datetime,
    user_text: str,
    edited_file: str | None = None,
) -> None:
    project_dir = claude_dir / "synthetic-project"
    project_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        {
            "type": "user",
            "sessionId": session_id,
            "cwd": cwd,
            "timestamp": timestamp.isoformat(),
            "message": {"role": "user", "content": user_text},
        }
    ]
    if edited_file:
        lines.append(
            {
                "type": "assistant",
                "sessionId": session_id,
                "cwd": cwd,
                "timestamp": (timestamp + timedelta(minutes=2)).isoformat(),
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": f"tool-{session_id}",
                            "name": "Edit",
                            "input": {"file_path": edited_file},
                        }
                    ],
                },
            }
        )
    (project_dir / filename).write_text(
        "\n".join(json.dumps(row) for row in lines) + "\n",
        encoding="utf-8",
    )


def _setup_app(
    tmp_path: Path,
    *,
    now: datetime,
    stub_provider: _StubProvider | None = None,
):
    claude_dir = tmp_path / "claude-projects"
    copilot_home = tmp_path / "copilot-home"
    claude_dir.mkdir(parents=True, exist_ok=True)
    copilot_home.mkdir(parents=True, exist_ok=True)

    provider = stub_provider or _StubProvider()
    cred_store = InMemoryCredentialStore()
    service = StandupWebService(
        config_dir=tmp_path / "config",
        paths=SessionSourcePaths(
            claude_projects_dir=claude_dir,
            copilot_home_dir=copilot_home,
        ),
        credential_store=cred_store,
        provider_factory=lambda cfg, store: provider,
        now_fn=lambda: now,
    )
    token = generate_launch_token()
    app = create_app(port=8765, launch_token=token, service=service)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    headers = {TOKEN_HEADER: token}
    return client, headers, service, provider, cred_store, claude_dir


def test_onboarding_settings_and_secret_isolation(tmp_path: Path) -> None:
    now = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    client, headers, service, _, cred_store, claude_dir = _setup_app(tmp_path, now=now)

    ws_a = r"C:\workspace\acme-payments"
    _write_claude_session(
        claude_dir,
        "sess-1.jsonl",
        session_id="sess-1",
        cwd=ws_a,
        timestamp=now - timedelta(hours=18),
        user_text="PROJ-101 Implement retry logic",
    )

    # Fresh config requires onboarding and discovers workspace roots
    boot = client.get("/api/bootstrap", headers=headers)
    assert boot.status_code == 200
    boot_data = boot.json()
    assert boot_data["onboarding_required"] is True
    assert boot_data["last_generated_at"] is None
    discovered_paths = [w["workspace_path"] for w in boot_data["discovered_workspaces"]["workspaces"]]
    assert ws_a in discovered_paths

    # Save onboarding settings including API key (must go to credential store only)
    synthetic_api_key = "sk-synthetic-test-key-000000000000000000"
    save_resp = client.put(
        "/api/settings",
        headers=headers,
        json={
            "privacy": {
                "allowed_workspaces": [ws_a],
                "denied_workspaces": [r"C:\workspace\acme-payments\scratch"],
            },
            "schedule": {
                "working_days": [0, 1, 2, 3, 4],
                "timezone": "UTC",
                "holidays": ["2026-12-25"],
            },
            "provider": {
                "provider_id": "openai",
                "model": "gpt-4o-mini",
            },
            "preferences": {
                "language": "es",
                "output_format": "teams",
            },
            "api_key": synthetic_api_key,
        },
    )
    assert save_resp.status_code == 200
    saved = save_resp.json()
    assert saved["onboarding_required"] is False
    assert saved["provider"]["has_credential"] is True
    assert saved["schedule"]["holidays"] == ["2026-12-25"]
    assert saved["preferences"]["language"] == "es"

    # Verify zero plain-text secrets written to any config JSON file on disk
    for cfg_file in service.config_dir.glob("*.json"):
        raw = cfg_file.read_text(encoding="utf-8")
        assert synthetic_api_key not in raw
    assert len(cred_store._secrets) == 1


def test_preview_checkbox_exclusion_redaction_and_generate_lifecycle(tmp_path: Path) -> None:
    now = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    client, headers, service, provider, _, claude_dir = _setup_app(tmp_path, now=now)

    ws_work = str(tmp_path / "work-repo")
    Path(ws_work).mkdir()

    # Session 1 includes a synthetic GitHub PAT that MUST be redacted
    fake_secret = "ghp_1234567890abcdefghijklmnopqrstuv1234"
    _write_claude_session(
        claude_dir,
        "sess-keep.jsonl",
        session_id="sess-keep",
        cwd=ws_work,
        timestamp=now - timedelta(hours=16),
        user_text=f"PROJ-42 Fix auth flow with token {fake_secret}",
        edited_file=str(Path(ws_work) / "auth.py"),
    )
    _write_claude_session(
        claude_dir,
        "sess-drop.jsonl",
        session_id="sess-drop",
        cwd=ws_work,
        timestamp=now - timedelta(hours=14),
        user_text="PROJ-99 Secret experimental spike to exclude",
        edited_file=str(Path(ws_work) / "spike.py"),
    )

    client.put(
        "/api/settings",
        headers=headers,
        json={"privacy": {"allowed_workspaces": [ws_work], "denied_workspaces": []}},
    )

    # Initial preview: both sessions checked, secret redacted, NO LLM call, NO last_generated_at
    prev1 = client.post(
        "/api/preview",
        headers=headers,
        json={"window_mode": "last_24h", "enable_local_git": True},
    )
    assert prev1.status_code == 200
    p1 = prev1.json()
    assert len(p1["sessions"]) == 2
    assert p1["redaction_summary"]["total_redactions"] >= 1
    assert fake_secret not in json.dumps(p1["payload"])
    assert p1["last_generated_at"] is None
    assert not service.state_path.exists()
    assert len(provider.calls) == 0
    assert any(s["source_name"] == "local_git" for s in p1["sources"])

    # Uncheck sess-drop: inspector payload excludes it immediately
    prev2 = client.post(
        "/api/preview",
        headers=headers,
        json={
            "window_mode": "last_24h",
            "selected_session_ids": ["sess-keep"],
            "enable_local_git": False,
        },
    )
    assert prev2.status_code == 200
    p2 = prev2.json()
    assert p2["payload"]["source_session_count"] == 1
    assert "PROJ-99" not in json.dumps(p2["payload"])
    git_source = next(s for s in p2["sources"] if s["source_name"] == "local_git")
    assert git_source["status"] == "skipped"

    # Reject generating with zero selected sessions
    bad_gen = client.post(
        "/api/generate",
        headers=headers,
        json={"window_mode": "last_24h", "selected_session_ids": []},
    )
    assert bad_gen.status_code == 400
    assert not service.state_path.exists()

    # Explicit generation sends ONLY sess-keep, updates last_generated_at, never writes draft text
    gen_resp = client.post(
        "/api/generate",
        headers=headers,
        json={
            "window_mode": "last_24h",
            "selected_session_ids": ["sess-keep"],
            "language": "en",
            "output_format": "slack",
            "enable_local_git": False,
        },
    )
    assert gen_resp.status_code == 200
    draft = gen_resp.json()
    assert len(provider.calls) == 1
    sent_payload = provider.calls[0].payload
    assert sent_payload.source_session_count == 1
    assert all("PROJ-99" not in item.summary for item in sent_payload.items)
    assert all(fake_secret not in item.summary for item in sent_payload.items)
    assert len(draft["blocks"]) == 4
    assert service.state_path.exists()

    # Verify state.json stores ONLY last_generated_at and zero draft text on disk
    state_raw = service.state_path.read_text(encoding="utf-8")
    state_json = json.loads(state_raw)
    assert list(state_json.keys()) == ["last_generated_at"]
    for file_on_disk in service.config_dir.glob("*"):
        assert "AI-assisted edits ready for review" not in file_on_disk.read_text(encoding="utf-8")

    # Instant zero-LLM Slack <-> Teams format toggle preserving user edits
    edited_blocks = draft["blocks"]
    edited_blocks[0]["lines"] = ["Shipped PROJ-42 auth fix (edited by human)"]
    t0 = time.perf_counter()
    fmt_teams = client.post(
        "/api/format",
        headers=headers,
        json={"blocks": edited_blocks, "output_format": "teams", "language": "en"},
    )
    fmt_slack = client.post(
        "/api/format",
        headers=headers,
        json={"blocks": edited_blocks, "output_format": "slack", "language": "en"},
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert fmt_teams.status_code == 200
    assert fmt_slack.status_code == 200
    assert len(provider.calls) == 1  # Zero extra LLM calls
    assert elapsed_ms < 250
    assert "Shipped PROJ-42 auth fix (edited by human)" in fmt_teams.json()["formatted_text"]
    assert "**Completed yesterday**" in fmt_teams.json()["formatted_text"]
    assert "*Completed yesterday*" in fmt_slack.json()["formatted_text"]


def test_empty_states_and_provider_error_handling(tmp_path: Path) -> None:
    now = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    failing_provider = _StubProvider(
        fail_error=ProviderError(
            code=ProviderErrorCode.TIMEOUT,
            provider_id="ollama",
            message="Local Ollama timed out",
            remediation="Start Ollama or switch provider in Settings.",
        )
    )
    client, headers, _, _, _, claude_dir = _setup_app(
        tmp_path, now=now, stub_provider=failing_provider
    )

    # 1. Empty allowlist empty state
    empty1 = client.post("/api/preview", headers=headers, json={"window_mode": "last_24h"}).json()
    assert empty1["empty_state"]["reason_code"] == "empty_allowlist"
    assert empty1["empty_state"]["searched_paths"]
    assert any(a["kind"] == "open_onboarding" for a in empty1["empty_state"]["actions"])

    # 2. Configured allowlist with no sessions in 24h, but session exists in 72h
    ws = str(tmp_path / "work")
    Path(ws).mkdir()
    _write_claude_session(
        claude_dir,
        "sess-old.jsonl",
        session_id="sess-old",
        cwd=ws,
        timestamp=now - timedelta(hours=50),
        user_text="PROJ-77 Older session",
    )
    client.put(
        "/api/settings",
        headers=headers,
        json={"privacy": {"allowed_workspaces": [ws], "denied_workspaces": []}},
    )

    empty2 = client.post("/api/preview", headers=headers, json={"window_mode": "last_24h"}).json()
    assert empty2["empty_state"]["reason_code"] == "no_sessions_in_window"
    assert ws in empty2["empty_state"]["allowed_workspaces"]
    assert any(a["value"] == "last_72h" for a in empty2["empty_state"]["actions"])

    # In-place fix: widen to last_72h finds the session
    widened = client.post("/api/preview", headers=headers, json={"window_mode": "last_72h"}).json()
    assert widened["empty_state"] is None
    assert len(widened["sessions"]) == 1

    # 3. All sessions unchecked empty state
    unchecked = client.post(
        "/api/preview",
        headers=headers,
        json={"window_mode": "last_72h", "selected_session_ids": []},
    ).json()
    assert unchecked["empty_state"]["reason_code"] == "all_sessions_unchecked"

    # 4. Provider failure returns structured 502 with remediation
    gen_err = client.post(
        "/api/generate",
        headers=headers,
        json={"window_mode": "last_72h", "selected_session_ids": ["sess-old"]},
    )
    assert gen_err.status_code == 502
    assert gen_err.json()["code"] == "timeout"
    assert "Ollama" in gen_err.json()["remediation"]


def test_realistic_30_session_end_to_end_under_30_seconds(tmp_path: Path) -> None:
    now = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    client, headers, _, _, _, claude_dir = _setup_app(tmp_path, now=now)

    workspaces = [str(tmp_path / f"ws-{i}") for i in range(3)]
    for ws in workspaces:
        Path(ws).mkdir()

    for idx in range(30):
        ws = workspaces[idx % 3]
        _write_claude_session(
            claude_dir,
            f"perf-{idx}.jsonl",
            session_id=f"perf-{idx}",
            cwd=ws,
            timestamp=now - timedelta(hours=1 + (idx % 20)),
            user_text=f"PERF-{idx} Implemented module {idx} and verified unit tests",
            edited_file=str(Path(ws) / f"mod_{idx}.py"),
        )

    client.put(
        "/api/settings",
        headers=headers,
        json={"privacy": {"allowed_workspaces": workspaces, "denied_workspaces": []}},
    )

    t0 = time.perf_counter()
    prev = client.post(
        "/api/preview",
        headers=headers,
        json={"window_mode": "last_24h", "enable_local_git": False},
    )
    assert prev.status_code == 200
    session_ids = [s["session_id"] for s in prev.json()["sessions"]]
    assert len(session_ids) == 30

    gen = client.post(
        "/api/generate",
        headers=headers,
        json={
            "window_mode": "last_24h",
            "selected_session_ids": session_ids,
            "enable_local_git": False,
        },
    )
    elapsed = time.perf_counter() - t0
    assert gen.status_code == 200
    assert elapsed < 30.0
