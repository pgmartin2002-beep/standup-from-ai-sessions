"""Automated tests for Spec 008: packaging, CLI version/runtime guard, README, changelog, and CI/release workflows."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

import standup_ai
from standup_ai.cli import build_parser, check_runtime_version, main
from standup_ai.demo import load_demo_dataset
from standup_ai.providers.constants import KEYRING_SERVICE_NAME
from standup_ai.version import (
    FALLBACK_VERSION,
    MIN_PYTHON_VERSION,
    PACKAGE_NAME,
    extract_release_notes,
    extract_release_notes_from_file,
    get_version,
)
from standup_ai.web.app import STATIC_DIR
from standup_ai.web.service import StandupWebService

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
README_PATH = REPO_ROOT / "README.md"
CHANGELOG_PATH = REPO_ROOT / "CHANGELOG.md"
CI_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
RELEASE_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "release.yml"
VERIFICATION_DOC_PATH = REPO_ROOT / "docs" / "release-verification.md"


class TestPackageMetadataAndVersion:
    def test_pyproject_metadata_and_version_parity(self) -> None:
        pyproject = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
        project = pyproject["project"]

        assert project["name"] == PACKAGE_NAME
        assert project["version"] == FALLBACK_VERSION
        assert standup_ai.__version__ == project["version"]
        assert get_version() == project["version"]
        assert project["readme"] == "README.md"
        assert project["requires-python"] == ">=3.11"
        assert project["scripts"]["standup-ai"] == "standup_ai.cli:main"
        assert "Repository" in project["urls"]

    def test_cli_version_flag_outputs_semantic_version(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        parser = build_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--version"])
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == f"standup-ai {get_version()}"

    def test_python_module_version_invocation(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "standup_ai", "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0
        assert result.stdout.strip() == f"standup-ai {get_version()}"

    def test_runtime_version_guard_accepts_supported_python(self) -> None:
        ok, message = check_runtime_version((3, 11))
        assert ok is True
        assert message is None

        ok_newer, msg_newer = check_runtime_version((3, 12))
        assert ok_newer is True
        assert msg_newer is None

    def test_runtime_version_guard_rejects_old_python_with_windows_guidance(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        ok, message = check_runtime_version((3, 10))
        assert ok is False
        assert message is not None
        assert "Python 3.11+" in message
        assert "winget install Python.Python.3.12" in message
        assert "python.org/downloads/windows" in message

        exit_code = main(["--demo"], python_version_info=(3, 10))
        assert exit_code == 2
        captured = capsys.readouterr()
        assert "Python 3.11+" in captured.err
        assert MIN_PYTHON_VERSION == (3, 11)


class TestBundledAssetsOutsideRepo:
    def test_static_ui_and_demo_assets_load_from_external_cwd(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        assert (STATIC_DIR / "index.html").is_file()
        assert (STATIC_DIR / "styles.css").is_file()
        assert (STATIC_DIR / "app.js").is_file()

        dataset = load_demo_dataset()
        assert dataset.claude_projects_dir.is_dir()
        assert dataset.copilot_home_dir.is_dir()
        assert len(dataset.default_allowlist) >= 1
        assert len(dataset.git_snapshots) >= 1

    def test_demo_bootstrap_succeeds_with_real_provider_detection(self) -> None:
        """Regression test ensuring Demo Mode's in-memory credential store matches CredentialReference."""
        service = StandupWebService(demo_mode=True)
        bootstrap = service.get_bootstrap()
        assert bootstrap.demo_mode is True
        assert len(bootstrap.providers.providers) >= 1


class TestReadmeAndScreenshotsContract:
    def test_readme_contains_all_required_community_sections(self) -> None:
        text = README_PATH.read_text(encoding="utf-8")

        required_snippets = [
            "What It Does",
            "Screenshots",
            "Quick Install & Launch on Windows",
            "python -m pip install --user --upgrade",
            "standup-ai --version",
            "standup-ai --demo",
            "python -m standup_ai",
            "winget install Python.Python.3.12",
            "How Privacy Works",
            "Workspace Allowlist",
            "127.0.0.1",
            "Windows Credential Manager",
            "Optional Enrichment Sources",
            "Local Git",
            "GitHub",
            "Jira",
            "Outlook 365 Calendar",
            "Google Calendar",
            "Update & Uninstall",
            "python -m pip uninstall -y standup-from-ai-sessions",
            r"$env:APPDATA\standup-from-ai-sessions",
            KEYRING_SERVICE_NAME,
            "cmdkey /list",
            "Windows Troubleshooting",
        ]
        for snippet in required_snippets:
            assert snippet in text, f"Missing required README content: {snippet!r}"

    def test_readme_screenshots_exist_and_are_non_empty_pngs(self) -> None:
        text = README_PATH.read_text(encoding="utf-8")
        image_links = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
        assert len(image_links) >= 2

        for rel_path in image_links:
            assert rel_path.startswith("docs/screenshots/"), rel_path
            full_path = REPO_ROOT / Path(rel_path)
            assert full_path.is_file(), f"Missing screenshot referenced in README: {rel_path}"
            raw = full_path.read_bytes()
            assert raw.startswith(b"\x89PNG\r\n\x1a\n"), f"Not a valid PNG: {rel_path}"
            assert len(raw) > 5_000, f"Screenshot suspiciously small: {rel_path}"


class TestChangelogAndWorkflowsContract:
    def test_changelog_has_release_notes_for_current_version(self) -> None:
        version = get_version()
        notes = extract_release_notes_from_file(CHANGELOG_PATH, version)
        assert "Added" in notes
        assert "Demo Mode" in notes

    def test_extract_release_notes_handles_missing_and_empty_sections(self) -> None:
        sample = "# Changelog\n\n## [1.2.3] - 2026-12-24\n\n- Concise change.\n\n## [1.2.2] - 2026-12-20\n\n- Older.\n"
        assert extract_release_notes(sample, "v1.2.3") == "- Concise change."

        with pytest.raises(ValueError, match="not found"):
            extract_release_notes(sample, "9.9.9")

        with pytest.raises(ValueError, match="empty"):
            extract_release_notes("## [1.0.0] - 2026-12-24\n\n## [0.9.0]\n- old\n", "1.0.0")

    def test_windows_ci_workflow_runs_on_pr_and_windows_latest(self) -> None:
        workflow = yaml.safe_load(CI_WORKFLOW_PATH.read_text(encoding="utf-8"))
        # PyYAML parses unquoted `on:` as boolean True in YAML 1.1
        triggers = workflow.get("on") or workflow.get(True)
        assert "pull_request" in triggers
        assert "main" in triggers["pull_request"]["branches"]

        job = workflow["jobs"]["test-windows"]
        assert job["runs-on"] == "windows-latest"
        step_runs = "\n".join(str(s.get("run", "")) for s in job["steps"])
        assert "pytest" in step_runs
        assert "pip wheel" in step_runs
        assert "standup-ai.exe" in step_runs

    def test_release_workflow_runs_on_version_tags_and_windows_latest(self) -> None:
        workflow = yaml.safe_load(RELEASE_WORKFLOW_PATH.read_text(encoding="utf-8"))
        triggers = workflow.get("on") or workflow.get(True)
        assert "v*.*.*" in triggers["push"]["tags"]

        job = workflow["jobs"]["build-and-publish"]
        assert job["runs-on"] == "windows-latest"
        step_runs = "\n".join(str(s.get("run", "")) for s in job["steps"])
        assert "pytest" in step_runs
        assert "python -m build" in step_runs
        assert "extract_release_notes_from_file" in step_runs

    def test_release_verification_checklist_covers_clean_windows_stages(self) -> None:
        text = VERIFICATION_DOC_PATH.read_text(encoding="utf-8")
        for marker in [
            "Stage 1:",
            "Stage 2:",
            "Stage 3:",
            "Stage 4:",
            "Stage 5:",
            "Stage 6:",
            "standup-ai --demo",
            "under 5 minutes",
            r"%APPDATA%\standup-from-ai-sessions",
            "Windows Credential Manager",
        ]:
            assert marker in text, f"Missing clean-Windows verification stage/detail: {marker!r}"
