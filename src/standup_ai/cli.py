"""Windows-first local CLI launcher for standup-from-ai-sessions."""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path
from urllib.parse import urlencode

import uvicorn

from standup_ai.ingestion.paths import SessionSourcePaths, resolve_default_paths
from standup_ai.version import MIN_PYTHON_VERSION, get_version
from standup_ai.web.app import create_app
from standup_ai.web.security import generate_launch_token
from standup_ai.web.service import StandupWebService

LOOPBACK_HOST = "127.0.0.1"


def check_runtime_version(
    version_info: tuple[int, ...] | None = None,
) -> tuple[bool, str | None]:
    """Validate that the active Python runtime meets the minimum supported version."""
    current = tuple(sys.version_info[:2]) if version_info is None else tuple(version_info[:2])
    if current >= MIN_PYTHON_VERSION:
        return True, None
    req_major, req_minor = MIN_PYTHON_VERSION
    cur_major = current[0] if len(current) > 0 else 0
    cur_minor = current[1] if len(current) > 1 else 0
    message = (
        f"Error: standup-ai requires Python {req_major}.{req_minor}+ "
        f"(detected Python {cur_major}.{cur_minor}).\n"
        "Install or upgrade Python on Windows:\n"
        "  winget install Python.Python.3.12\n"
        "or download the Windows installer from https://www.python.org/downloads/windows/ "
        '(check "Add python.exe to PATH"), then reopen PowerShell.'
    )
    return False, message


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="standup-ai",
        description=(
            "Launch the local-only (127.0.0.1) web UI for drafting daily standups "
            "from local AI coding sessions."
        ),
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {get_version()}",
        help="Show the installed standup-ai version and exit.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Local TCP port on 127.0.0.1 (default: 0, auto-select an available port).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the default web browser on launch.",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="Override the local configuration directory (default: %%APPDATA%%\\standup-from-ai-sessions).",
    )
    parser.add_argument(
        "--claude-dir",
        type=Path,
        default=None,
        help="Override the local Claude Code projects directory.",
    )
    parser.add_argument(
        "--copilot-home",
        type=Path,
        default=None,
        help="Override the local Copilot CLI home directory.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help=(
            "Run in isolated Demo Mode with bundled anonymized synthetic data "
            "(zero setup, zero real files read or written)."
        ),
    )
    return parser


def bind_loopback_socket(port: int = 0) -> tuple[socket.socket, int]:
    """Bind strictly to 127.0.0.1 and return the bound socket and assigned port."""
    if port < 0 or port > 65535:
        raise ValueError(f"Port must be between 0 and 65535, got {port}")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((LOOPBACK_HOST, port))
        sock.listen(128)
        assigned_port = int(sock.getsockname()[1])
        return sock, assigned_port
    except OSError:
        sock.close()
        raise


def build_launch_url(port: int, token: str) -> str:
    query = urlencode({"token": token})
    return f"http://{LOOPBACK_HOST}:{port}/?{query}"


def open_browser_safely(
    url: str,
    *,
    opener: Callable[[str], bool] | None = None,
) -> bool:
    """Open the default browser without crashing in headless environments."""
    open_fn = opener or webbrowser.open
    try:
        return bool(open_fn(url))
    except Exception:
        return False


def main(
    argv: Sequence[str] | None = None,
    *,
    browser_opener: Callable[[str], bool] | None = None,
    server_runner: Callable[[uvicorn.Server, list[socket.socket]], None] | None = None,
    python_version_info: tuple[int, ...] | None = None,
) -> int:
    ok, runtime_error = check_runtime_version(python_version_info)
    if not ok:
        print(runtime_error, file=sys.stderr)
        return 2

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        sock, assigned_port = bind_loopback_socket(args.port)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(
            f"Error: Unable to bind {LOOPBACK_HOST}:{args.port} ({exc}). "
            "Try omitting --port to auto-select an available port.",
            file=sys.stderr,
        )
        return 1

    launch_token = generate_launch_token()
    launch_url = build_launch_url(assigned_port, launch_token)

    if args.demo:
        service = StandupWebService(demo_mode=True)
    else:
        default_paths = resolve_default_paths()
        paths = SessionSourcePaths(
            claude_projects_dir=args.claude_dir or default_paths.claude_projects_dir,
            copilot_home_dir=args.copilot_home or default_paths.copilot_home_dir,
        )
        service = StandupWebService(
            config_dir=args.config_dir,
            paths=paths,
        )
    app = create_app(
        port=assigned_port,
        launch_token=launch_token,
        service=service,
    )

    if args.demo:
        print(
            "standup-ai DEMO MODE active (bundled synthetic data, offline mock synthesizer, "
            "zero real files read or written)"
        )
    print(f"standup-ai local server listening on http://{LOOPBACK_HOST}:{assigned_port}")
    print(f"Open in browser: {launch_url}")
    print("Press Ctrl+C to stop.")
    sys.stdout.flush()

    timer: threading.Timer | None = None
    if not args.no_browser:
        timer = threading.Timer(
            0.35,
            open_browser_safely,
            args=(launch_url,),
            kwargs={"opener": browser_opener},
        )
        timer.daemon = True
        timer.start()

    config = uvicorn.Config(
        app,
        host=LOOPBACK_HOST,
        port=assigned_port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)

    try:
        if server_runner is not None:
            server_runner(server, [sock])
        else:
            server.run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    finally:
        if timer is not None:
            timer.cancel()
        try:
            sock.close()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
