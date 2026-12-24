"""Unit tests for Local Agent CLI providers (GitHub Copilot CLI & Claude Code CLI) and self-exclusion."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Sequence
import pytest

from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.ingestion.scanner import scan_sessions
from standup_ai.models import AgentType, TimeWindow, TimeWindowMode
from standup_ai.providers.agent_cli import ClaudeCliProvider, CopilotCliProvider
from standup_ai.providers.constants import (
    INTERNAL_SYNTHESIS_CWD_NAME,
    INTERNAL_SYNTHESIS_MARKER,
)
from standup_ai.providers.models import (
    AvailabilityState,
    ProviderConfig,
    ProviderError,
    ProviderErrorCode,
    ProviderId,
    RedactedPayload,
    RedactedWorkItem,
    SynthesisRequest,
)
from standup_ai.providers.subprocess_runner import SubprocessResult, run_subprocess


def _valid_draft_json() -> str:
    return json.dumps(
        {
            "completed_yesterday": [{"text": "Added CLI adapters", "ticket_key": "PROJ-4", "inferred": False}],
            "planned_today": [{"text": "Run integration suite", "ticket_key": "PROJ-4", "inferred": False}],
            "blockers_approvals_decisions": [],
            "ai_specific_notes": [
                {
                    "text": "Verified non-interactive CLI flags",
                    "evidence_category": "applied_validated",
                    "ticket_key": "PROJ-4",
                    "inferred": False,
                }
            ],
        }
    )


def _sample_request() -> SynthesisRequest:
    return SynthesisRequest(
        payload=RedactedPayload(
            items=(RedactedWorkItem(summary="Implemented CopilotCliProvider", ticket_key="PROJ-4"),),
            window_start_iso="2026-04-01T00:00:00Z",
            window_end_iso="2026-04-02T00:00:00Z",
            redacted=True,
            source_session_count=1,
        )
    )


def test_copilot_cli_synthesize_uses_non_interactive_tool_disabled_flags_and_isolated_cwd() -> None:
    captured: dict[str, object] = {}

    def fake_runner(
        args: Sequence[str],
        stdin_text: str | None,
        timeout: float,
        cwd: Path | None,
    ) -> SubprocessResult:
        captured["args"] = list(args)
        captured["stdin"] = stdin_text
        captured["timeout"] = timeout
        captured["cwd"] = cwd
        return SubprocessResult(returncode=0, stdout=_valid_draft_json(), stderr="", elapsed_ms=120)

    provider = CopilotCliProvider(
        ProviderConfig(provider_id=ProviderId.COPILOT_CLI, model="gpt-4.1", timeout_seconds=15.0),
        runner=fake_runner,
        resolver=lambda name, explicit: r"C:\Users\dev\AppData\Roaming\npm\copilot.cmd",
    )
    resp = provider.synthesize(_sample_request())

    assert resp.provider_id is ProviderId.COPILOT_CLI
    assert resp.within_budget is True
    assert resp.draft.completed_yesterday[0].text == "Added CLI adapters"

    args = captured["args"]
    assert isinstance(args, list)
    assert args[0].endswith("copilot.cmd")
    for required_flag in (
        "-p",
        "--silent",
        "--available-tools",
        "--disable-builtin-mcps",
        "--no-custom-instructions",
        "--no-ask-user",
        "--no-auto-update",
        "--no-color",
        "--sync-session=off",
        "--model",
        "gpt-4.1",
    ):
        assert required_flag in args
    assert INTERNAL_SYNTHESIS_MARKER in args[args.index("-p") + 1]
    assert captured["cwd"] is not None
    assert Path(str(captured["cwd"])).name == INTERNAL_SYNTHESIS_CWD_NAME


def test_claude_cli_synthesize_uses_stdin_and_no_session_persistence() -> None:
    captured: dict[str, object] = {}

    def fake_runner(
        args: Sequence[str],
        stdin_text: str | None,
        timeout: float,
        cwd: Path | None,
    ) -> SubprocessResult:
        captured["args"] = list(args)
        captured["stdin"] = stdin_text
        captured["cwd"] = cwd
        return SubprocessResult(returncode=0, stdout=_valid_draft_json(), stderr="", elapsed_ms=95)

    provider = ClaudeCliProvider(
        ProviderConfig(provider_id=ProviderId.CLAUDE_CLI),
        runner=fake_runner,
        resolver=lambda name, explicit: r"C:\Users\dev\.local\bin\claude.exe",
    )
    resp = provider.synthesize(_sample_request())

    assert resp.provider_id is ProviderId.CLAUDE_CLI
    args = captured["args"]
    assert isinstance(args, list)
    assert "-p" in args
    assert "--tools" in args
    assert "--no-session-persistence" in args
    assert "--output-format" in args
    assert INTERNAL_SYNTHESIS_MARKER in str(captured["stdin"])
    assert Path(str(captured["cwd"])).name == INTERNAL_SYNTHESIS_CWD_NAME


def test_cli_probe_classifies_missing_unauthenticated_and_available() -> None:
    missing = CopilotCliProvider(resolver=lambda name, explicit: None)
    avail_missing = missing.probe()
    assert avail_missing.state is AvailabilityState.UNAVAILABLE
    assert avail_missing.remediation is not None

    unauth = ClaudeCliProvider(
        runner=lambda args, stdin, timeout, cwd: SubprocessResult(
            returncode=1, stdout="", stderr="Error: Not logged in. Please run `claude login`.", elapsed_ms=40
        ),
        resolver=lambda name, explicit: "claude",
    )
    avail_unauth = unauth.probe()
    assert avail_unauth.state is AvailabilityState.UNAUTHENTICATED
    assert "claude login" in (avail_unauth.remediation or "")

    ready = CopilotCliProvider(
        runner=lambda args, stdin, timeout, cwd: SubprocessResult(
            returncode=0, stdout="1.0.129", stderr="", elapsed_ms=30
        ),
        resolver=lambda name, explicit: "copilot",
    )
    assert ready.probe().state is AvailabilityState.AVAILABLE


def test_cli_timeout_and_fail_fast_malformed_output_zero_retries() -> None:
    calls = 0

    def timeout_runner(args, stdin, timeout, cwd) -> SubprocessResult:
        nonlocal calls
        calls += 1
        return SubprocessResult(returncode=-1, stdout="", stderr="", elapsed_ms=500, timed_out=True)

    provider = CopilotCliProvider(
        ProviderConfig(provider_id=ProviderId.COPILOT_CLI, timeout_seconds=0.5),
        runner=timeout_runner,
        resolver=lambda name, explicit: "copilot",
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.synthesize(_sample_request())
    assert exc_info.value.code is ProviderErrorCode.TIMEOUT
    assert calls == 1

    malformed_calls = 0

    def malformed_runner(args, stdin, timeout, cwd) -> SubprocessResult:
        nonlocal malformed_calls
        malformed_calls += 1
        return SubprocessResult(returncode=0, stdout="oops not json", stderr="", elapsed_ms=80)

    provider2 = ClaudeCliProvider(
        runner=malformed_runner,
        resolver=lambda name, explicit: "claude",
    )
    with pytest.raises(ProviderError) as exc_info2:
        provider2.synthesize(_sample_request())
    assert exc_info2.value.code is ProviderErrorCode.INVALID_OUTPUT
    assert malformed_calls == 1


def test_scanner_excludes_internal_synthesis_sessions_by_cwd_and_marker(tmp_path: Path) -> None:
    claude_dir = tmp_path / "claude" / "projects" / "demo"
    claude_dir.mkdir(parents=True)

    ts = "2026-04-01T10:00:00Z"
    # Session 1: legitimate developer session
    (claude_dir / "real-session.jsonl").write_text(
        json.dumps(
            {
                "type": "user",
                "timestamp": ts,
                "cwd": r"C:\workspace\my-app",
                "message": {"role": "user", "content": "Fix login bug"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    # Session 2: excluded by isolated synthesis cwd
    (claude_dir / "synth-by-cwd.jsonl").write_text(
        json.dumps(
            {
                "type": "user",
                "timestamp": ts,
                "cwd": rf"C:\Users\dev\AppData\Local\Temp\{INTERNAL_SYNTHESIS_CWD_NAME}",
                "message": {"role": "user", "content": "Synthesize standup"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    # Session 3: excluded by internal synthesis marker
    (claude_dir / "synth-by-marker.jsonl").write_text(
        json.dumps(
            {
                "type": "user",
                "timestamp": ts,
                "cwd": r"C:\workspace\my-app",
                "message": {
                    "role": "user",
                    "content": f"{INTERNAL_SYNTHESIS_MARKER}\nSynthesize standup",
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    window = TimeWindow(
        start=datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
        end=datetime(2026, 4, 2, 0, 0, tzinfo=timezone.utc),
        mode=TimeWindowMode.LAST_24H,
        timezone="UTC",
    )
    result = scan_sessions(
        window,
        SessionSourcePaths(
            claude_projects_dir=tmp_path / "claude" / "projects",
            copilot_home_dir=tmp_path / "copilot",
        ),
        agents=(AgentType.CLAUDE_CODE,),
    )
    session_ids = [s.session_id for s in result.sessions]
    assert session_ids == ["real-session"]


def test_run_subprocess_terminates_hanging_process_tree_within_budget(tmp_path: Path) -> None:
    """SC-006 & FR-009: real subprocess hangs terminate within 2s of timeout with no orphan child."""
    pid_file = tmp_path / "grandchild.pid"
    parent_script = (
        "import subprocess, sys, time\n"
        f"child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w', encoding='utf-8').write(str(child.pid))\n"
        "time.sleep(60)\n"
    )
    timeout_s = 0.5
    started = time.monotonic()
    result = run_subprocess(
        [sys.executable, "-c", parent_script],
        timeout_seconds=timeout_s,
    )
    elapsed_s = time.monotonic() - started

    assert result.timed_out is True
    # SC-006: must terminate within 2 seconds of the configured timeout
    assert elapsed_s < timeout_s + 2.0

    # Verify the spawned grandchild process is no longer alive (no orphaned child process)
    if pid_file.exists():
        grandchild_pid = int(pid_file.read_text(encoding="utf-8").strip())
        # Give OS a brief moment to reap the terminated process entry
        time.sleep(0.1)
        if sys.platform == "win32":
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            handle = ctypes.windll.kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION, False, grandchild_pid
            )
            if handle:
                try:
                    exit_code = ctypes.c_ulong()
                    ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
                    assert exit_code.value != STILL_ACTIVE
                finally:
                    ctypes.windll.kernel32.CloseHandle(handle)
        else:
            with pytest.raises(ProcessLookupError):
                os.kill(grandchild_pid, 0)


def test_run_subprocess_preserves_unicode_payload_utf8_round_trip(tmp_path: Path) -> None:
    """FR-011: UTF-8 Unicode payloads and quotes/backslashes round-trip without shell corruption."""
    unicode_payload = (
        'Revisión de PR #42 — "C:\\Users\\Jane Doe\\My Projects\\app" '
        "& %TEMP% | <tag> café 🚀 日本語"
    )
    work_dir = tmp_path / "Dir With Spaces"
    work_dir.mkdir(parents=True)

    result = run_subprocess(
        [
            sys.executable,
            "-c",
            "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())",
        ],
        stdin_text=unicode_payload,
        timeout_seconds=5.0,
        cwd=work_dir,
    )
    assert result.timed_out is False
    assert result.returncode == 0
    assert result.stdout == unicode_payload


def test_cli_provider_handles_windows_paths_with_spaces_and_backslashes() -> None:
    """FR-011: executable paths and workspace paths with spaces/backslashes pass cleanly."""
    captured: dict[str, object] = {}

    def fake_runner(
        args: Sequence[str],
        stdin_text: str | None,
        timeout: float,
        cwd: Path | None,
    ) -> SubprocessResult:
        captured["args"] = list(args)
        captured["stdin"] = stdin_text
        return SubprocessResult(returncode=0, stdout=_valid_draft_json(), stderr="", elapsed_ms=50)

    win_exe = r"C:\Program Files\GitHub Copilot CLI\copilot.cmd"
    win_workspace = r"C:\Users\Jane Doe\My Projects\standup app"
    req = SynthesisRequest(
        payload=RedactedPayload(
            items=(
                RedactedWorkItem(
                    summary='Actualizó rutas con espacios y acentos ("ñ")',
                    workspace=win_workspace,
                    ticket_key="PROJ-11",
                ),
            ),
            window_start_iso="2026-04-01T00:00:00Z",
            window_end_iso="2026-04-02T00:00:00Z",
            redacted=True,
            source_session_count=1,
        )
    )

    provider = ClaudeCliProvider(
        ProviderConfig(provider_id=ProviderId.CLAUDE_CLI, executable_path=win_exe),
        runner=fake_runner,
        resolver=lambda name, explicit: explicit,
    )
    resp = provider.synthesize(req)
    assert resp.provider_id is ProviderId.CLAUDE_CLI
    args = captured["args"]
    assert isinstance(args, list)
    assert args[0] == win_exe
    stdin_str = str(captured["stdin"])
    assert "Actualizó rutas con espacios y acentos" in stdin_str
    assert "Jane Doe" in stdin_str
    assert "standup app" in stdin_str
