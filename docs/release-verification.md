# Clean-Windows Release Verification Checklist

Use this protocol before cutting a release tag (`vX.Y.Z`) to verify that a community member on a **clean Windows 10/11 machine** can follow [`README.md`](../README.md) literally—without cloning the repository—and succeed in **under 5 minutes**.

---

## Pre-Check: Environment Setup

- [ ] Start in a clean Windows user profile, Windows Sandbox, or fresh directory outside this repository (e.g., `C:\Users\<user>\Desktop`) with **no editable checkout** on `PYTHONPATH`.
- [ ] Start a stopwatch when opening `README.md`.

---

## Stage 1: Prerequisites & Missing-Runtime Guidance

- [ ] Confirm `README.md` clearly states Python 3.11+ is required and provides copy-pasteable Windows install commands (`winget install Python.Python.3.12` and `python.org`).
- [ ] Run `python --version` in PowerShell and confirm `Python 3.11.x` or newer.

---

## Stage 2: Fresh Single-Command Install & Version Check

- [ ] Copy and run the **exact single install command** from `README.md` in PowerShell.
- [ ] Confirm installation completes with zero native C++ compiler prompts or build errors.
- [ ] Run `standup-ai --version` (or `python -m standup_ai --version` if `Scripts` is not yet on `PATH`) and confirm output matches `standup-ai X.Y.Z` for the target release.

---

## Stage 3: Demo Mode End-to-End (Zero Local Sessions Required)

- [ ] Copy and run `standup-ai --demo` from `README.md`.
- [ ] Confirm the browser opens automatically to `http://127.0.0.1:<port>/` and shows the **Demo Mode** banner.
- [ ] Confirm bundled synthetic sessions (Claude Code + Copilot CLI) load, the redacted payload preview displays redacted synthetic secrets, and **Generate Standup Draft** produces the 4-block standup draft.
- [ ] Toggle between **Slack (`mrkdwn`)** and **Microsoft Teams (Markdown)**, edit one line, and click **Copy** to confirm the formatted draft copies cleanly to the Windows clipboard.
- [ ] Click **Reset Demo** and confirm demo state resets cleanly.
- [ ] Confirm elapsed time from opening `README.md` to copying the demo draft is **under 5 minutes**.
- [ ] Stop the server with `Ctrl+C` and confirm `%APPDATA%\standup-from-ai-sessions` was **not** created or modified by Demo Mode.

---

## Stage 4: Real-Session Flow

- [ ] Run `standup-ai` (normal mode).
- [ ] Complete workspace allowlist setup in the UI (approve a real work folder or a local test workspace with real/synthetic sessions).
- [ ] Confirm only sessions from allowlisted workspaces appear, review the **Exact Compacted & Redacted Payload** preview, uncheck/recheck a session, and generate a draft with your configured provider (`copilot`, `claude`, API key, or Ollama).
- [ ] Confirm the run completes in **under 30 seconds**, the 4-block draft is editable, and **Copy** copies it to the clipboard.
- [ ] Stop the server with `Ctrl+C`.

---

## Stage 5: Update Flow

- [ ] Copy and run the single documented **Update** command from `README.md`.
- [ ] Confirm the upgrade completes cleanly and `standup-ai --version` succeeds while preserving existing `%APPDATA%\standup-from-ai-sessions` settings.

---

## Stage 6: Uninstall, Settings Removal & Credential Cleanup

- [ ] Follow the **Uninstall** command in `README.md` (`python -m pip uninstall -y standup-from-ai-sessions`).
- [ ] Confirm `standup-ai --version` is no longer installed.
- [ ] Follow the README steps to delete `%APPDATA%\standup-from-ai-sessions` and confirm the folder is gone.
- [ ] Follow the README steps to inspect and remove `standup-from-ai-sessions` entries in **Windows Credential Manager** (`cmdkey /list` or Control Panel → Credential Manager → Windows Credentials) and confirm zero residual credentials remain.

---

## Verification Sign-Off

| Field | Value |
|---|---|
| Release Version | `vX.Y.Z` |
| Date | `YYYY-MM-DD` |
| Windows Version | `Windows 11 / Windows 10` |
| Python Version | `3.11 / 3.12` |
| Install → Copied Demo Draft Time | `< 5 min` |
| Result | `PASS / FAIL` |
