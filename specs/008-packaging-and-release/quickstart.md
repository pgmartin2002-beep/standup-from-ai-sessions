# Quickstart Validation Guide: Packaging, Community README, and Release

**Feature**: `008-packaging-and-release`

## Prerequisites
- Windows 10/11 with PowerShell and Python 3.11+
- Repository checked out on branch `008-packaging-and-release`

## 1. Run Automated Packaging, CLI, README, and Regression Tests
```powershell
pytest
```
**Expected**: All existing tests (Specs 001–007) plus new `tests/test_packaging_and_release.py` pass with 0 failures.

## 2. Verify CLI Version & Module Entrypoint
```powershell
standup-ai --version
python -m standup_ai --version
```
**Expected**: Both print `standup-ai 0.1.0` (matching `pyproject.toml`) and exit with code `0`.

## 3. Isolated Clean-Environment Wheel Install Verification (Outside Repo)
```powershell
$tmp = Join-Path $env:TEMP "standup-ai-clean-verify"
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $tmp | Out-Null
python -m pip wheel . --no-deps --wheel-dir "$tmp\dist"
python -m venv "$tmp\venv"
& "$tmp\venv\Scripts\python.exe" -m pip install "$tmp\dist\standup_from_ai_sessions-*.whl"
Push-Location $tmp
& "$tmp\venv\Scripts\standup-ai.exe" --version
& "$tmp\venv\Scripts\python.exe" -c "from standup_ai.demo import load_demo_dataset; from standup_ai.web.app import STATIC_DIR; assert (STATIC_DIR / 'index.html').is_file(); ds = load_demo_dataset(); assert ds.claude_projects_dir.is_dir() and ds.copilot_home_dir.is_dir(); print('ASSETS_OK')"
Pop-Location
Remove-Item -Recurse -Force $tmp
```
**Expected**: Prints `standup-ai 0.1.0` and `ASSETS_OK` when executed from outside the repository checkout.

## 4. Verify README Screenshots & Links
- Confirm every image referenced in `README.md` exists under `docs/screenshots/` and depicts anonymized `--demo` data only.
- Confirm `docs/release-verification.md` covers fresh install → copied demo draft → real-session draft → update & uninstall cleanup.
