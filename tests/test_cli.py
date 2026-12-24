"""Tests for the Windows-first local CLI launcher (Spec 006 — US1)."""

from __future__ import annotations

import socket
from pathlib import Path

from standup_ai.cli import (
    LOOPBACK_HOST,
    bind_loopback_socket,
    build_launch_url,
    main,
    open_browser_safely,
)


def test_bind_loopback_socket_uses_127_0_0_1_and_ephemeral_port() -> None:
    sock, port = bind_loopback_socket(0)
    try:
        host, bound_port = sock.getsockname()
        assert host == LOOPBACK_HOST
        assert bound_port == port
        assert port > 0
    finally:
        sock.close()


def test_cli_launches_on_loopback_with_unique_token_and_no_browser(
    tmp_path: Path, capsys
) -> None:
    seen_urls: list[str] = []
    seen_sockets: list[tuple[str, int]] = []

    def fake_runner(server, sockets):
        assert len(sockets) == 1
        seen_sockets.append(sockets[0].getsockname())

    rc1 = main(
        ["--no-browser", "--config-dir", str(tmp_path / "cfg")],
        browser_opener=lambda url: seen_urls.append(url) or True,
        server_runner=fake_runner,
    )
    out1 = capsys.readouterr().out
    assert rc1 == 0
    assert seen_urls == []
    assert seen_sockets[0][0] == "127.0.0.1"
    assert f"http://127.0.0.1:{seen_sockets[0][1]}/?token=" in out1

    rc2 = main(
        ["--no-browser", "--config-dir", str(tmp_path / "cfg")],
        server_runner=fake_runner,
    )
    out2 = capsys.readouterr().out
    assert rc2 == 0
    token1 = out1.split("?token=")[1].splitlines()[0]
    token2 = out2.split("?token=")[1].splitlines()[0]
    assert token1 != token2


def test_open_browser_safely_handles_failure_without_raising() -> None:
    def broken_opener(_url: str) -> bool:
        raise RuntimeError("No display")

    assert open_browser_safely("http://127.0.0.1:8765/?token=abc", opener=broken_opener) is False
    assert build_launch_url(8765, "tok123") == "http://127.0.0.1:8765/?token=tok123"


def test_cli_reports_clear_error_when_explicit_port_is_in_use(
    tmp_path: Path, capsys
) -> None:
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind((LOOPBACK_HOST, 0))
    blocker.listen(1)
    occupied_port = blocker.getsockname()[1]
    try:
        rc = main(["--no-browser", "--port", str(occupied_port), "--config-dir", str(tmp_path)])
        err = capsys.readouterr().err
        assert rc == 1
        assert str(occupied_port) in err
    finally:
        blocker.close()
