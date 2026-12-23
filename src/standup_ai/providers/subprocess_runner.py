"""Windows-safe subprocess runner with isolated temp cwd and full process-tree cleanup on timeout."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from standup_ai.providers.constants import INTERNAL_SYNTHESIS_CWD_NAME


@dataclass(frozen=True)
class SubprocessResult:
    returncode: int
    stdout: str
    stderr: str
    elapsed_ms: int
    timed_out: bool = False


CommandRunner = Callable[
    [Sequence[str], str | None, float, Path | None],
    SubprocessResult,
]


def resolve_executable(name: str, explicit_path: str | None = None) -> str | None:
    """Resolve an executable or Windows .exe/.cmd shim via explicit path or PATH."""
    if explicit_path:
        candidate = Path(explicit_path)
        if candidate.is_file():
            return str(candidate)
        resolved = shutil.which(explicit_path)
        if resolved:
            return resolved
        return None
    return shutil.which(name)


def ensure_isolated_synthesis_cwd() -> Path:
    """Return a clean, dedicated temp directory ending in INTERNAL_SYNTHESIS_CWD_NAME."""
    target = Path(tempfile.gettempdir()) / INTERNAL_SYNTHESIS_CWD_NAME
    target.mkdir(parents=True, exist_ok=True)
    return target


def _terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    """Force-terminate a subprocess and all its descendants on Windows or POSIX."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                text=True,
                check=False,
                timeout=5,
            )
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    try:
        proc.wait(timeout=2)
    except Exception:
        pass


def run_subprocess(
    args: Sequence[str],
    *,
    stdin_text: str | None = None,
    timeout_seconds: float = 30.0,
    cwd: Path | None = None,
) -> SubprocessResult:
    """Execute a subprocess safely with shell=False, UTF-8 I/O, and timeout process-tree cleanup."""
    started = time.monotonic()
    popen_kwargs: dict[str, object] = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "shell": False,
        "cwd": str(cwd) if cwd is not None else None,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(list(args), **popen_kwargs)  # type: ignore[arg-type]
    try:
        stdout, stderr = proc.communicate(input=stdin_text, timeout=timeout_seconds)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return SubprocessResult(
            returncode=proc.returncode if proc.returncode is not None else 0,
            stdout=stdout or "",
            stderr=stderr or "",
            elapsed_ms=elapsed_ms,
            timed_out=False,
        )
    except subprocess.TimeoutExpired:
        _terminate_process_tree(proc)
        try:
            stdout, stderr = proc.communicate(timeout=1)
        except Exception:
            stdout, stderr = "", ""
        elapsed_ms = int((time.monotonic() - started) * 1000)
        return SubprocessResult(
            returncode=-1,
            stdout=stdout or "",
            stderr=stderr or "",
            elapsed_ms=elapsed_ms,
            timed_out=True,
        )
