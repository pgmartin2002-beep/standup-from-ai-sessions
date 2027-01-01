# standup-from-ai-sessions

**Draft your daily standup in seconds from your local AI coding sessions (Claude Code & GitHub Copilot CLI), local Git state, and optional sources — privately on your machine, ready to edit and paste into Slack or Microsoft Teams.**

> **Private by default • Local-only (`127.0.0.1`) • Human in the loop • Zero telemetry**

---

## What It Does (and What It Replaces)

Every morning, developers spend 10–15 minutes reconstructing yesterday's work across terminal scrollback, AI coding chats, Git branches, uncommitted diffs, and ticket trackers—especially the **ticketless debugging, refactoring, and research** that only happened inside Claude Code or GitHub Copilot CLI.

`standup-from-ai-sessions` replaces that manual morning archaeology:
1. Reads your local **Claude Code** and **GitHub Copilot CLI** transcripts for the right time window (automatically handling weekends/holidays via `previous_working_day`, or `24h` / `48h` / `72h` / `since last generated`).
2. Filters strictly to **workspaces you allowlist**, compacts transcripts locally, and **redacts secrets** before anything leaves your machine.
3. Enriches sessions with deterministic **local Git signals** to tell the difference between code that was *applied & validated*, *applied pending human review*, *proposed/research*, or *prose-only* (honestly tagged `[inferred]`).
4. Shows you the **exact redacted payload** so you can uncheck sessions before synthesis.
5. Produces a clean, editable **4-block standup draft** (*Completed yesterday*, *Planned today*, *Blockers / approvals / decisions*, *AI-specific note*) formatted for **Slack (`mrkdwn`)** or **Microsoft Teams (Markdown)** for you to copy and paste. It **never** auto-posts in your name.

---

## Screenshots

*Captured from built-in `--demo` mode using 100% anonymized synthetic data.*

### 1. Session Selection, Source Status & Redacted Payload Preview
![Session selection and redacted payload preview in Demo Mode](docs/screenshots/demo-sessions-preview.png)

### 2. Editable 4-Block Standup Draft with Slack / Teams Copy
![Generated 4-block standup draft editor in Demo Mode](docs/screenshots/demo-standup-draft.png)

---

## Quick Install & Launch on Windows (< 5 Minutes)

### Prerequisite: Python 3.11+

Check if Python 3.11 or newer is installed in PowerShell:

```powershell
python --version
```

If Python is missing or older than `3.11`, install it on Windows with **one** of these options, then **reopen PowerShell**:
- **Via Windows Package Manager (`winget`):**
  ```powershell
  winget install Python.Python.3.12
  ```
- **Or via official installer:** Download from [python.org/downloads/windows](https://www.python.org/downloads/windows/) and make sure to check **"Add python.exe to PATH"**.

> No C++ compiler, Node.js, or `git` installation is required.

### 1. Install (Single Command)

Run this in PowerShell:

```powershell
python -m pip install --user --upgrade https://github.com/pgmartin2002-beep/standup-from-ai-sessions/archive/refs/heads/main.zip
```

*(Prefer an isolated tool environment? You can also install with `uv tool install https://github.com/pgmartin2002-beep/standup-from-ai-sessions/archive/refs/heads/main.zip` or `pipx install https://github.com/pgmartin2002-beep/standup-from-ai-sessions/archive/refs/heads/main.zip`, or install a pinned `.whl` from [GitHub Releases](https://github.com/pgmartin2002-beep/standup-from-ai-sessions/releases).)*

Verify the installation:

```powershell
standup-ai --version
```

*(If PowerShell says `standup-ai` is not recognized yet, see [Troubleshooting](#windows-troubleshooting) or run `python -m standup_ai --version`.)*

### 2. Launch (Single Command)

```powershell
standup-ai
```

This starts a local-only web server on `http://127.0.0.1:<port>/` protected by a per-launch security token and opens your default browser automatically. Press `Ctrl+C` in PowerShell to stop it.

---

## Try Demo Mode Without Any Sessions

Want to explore the full workflow before connecting your own AI sessions or LLM provider? Run:

```powershell
standup-ai --demo
```

Demo Mode:
- Uses a **bundled anonymized synthetic dataset** (Claude Code + Copilot CLI sessions, local Git snapshots, and synthetic external context).
- Uses an **offline deterministic mock synthesizer**—no API keys, no internet calls, and no real sessions required.
- Demonstrates workspace allowlist/denylist filtering, secret redaction in the payload preview, `[inferred]` tagging, 4-block draft editing, Slack/Teams formatting, and **Reset Demo**.
- **Never reads or writes** your real `%APPDATA%\standup-from-ai-sessions` settings or Windows Credential Manager.

---

## How Privacy Works

`standup-from-ai-sessions` is built to be safe on work machines that mix company and personal projects:

- **Workspace Allowlist & Denylist First:** On first run, you approve the specific workspace folders the app is allowed to read. Folders outside your allowlist are never opened, and subfolders can be excluded with a denylist.
- **Local Compaction & Secret Redaction:** Raw transcripts are compacted locally and scrubbed for common secret patterns (API keys, bearer tokens, passwords, private keys, connection strings) *before* any model call.
- **Mandatory Payload Preview:** Before calling any LLM, you can inspect the **Exact Compacted & Redacted Payload** and uncheck individual sessions.
- **Your Chosen Model Only:** Synthesis only goes to the provider you explicitly choose—your authenticated agent CLI (`copilot` or `claude`), your own direct API key, or a local **Ollama** model.
- **Local-Only Binding (`127.0.0.1`):** The web server binds strictly to loopback (`127.0.0.1`) with a per-launch security token and `Origin`/`Host` validation.
- **OS Credential Storage:** Optional API keys/tokens are stored in **Windows Credential Manager** (via `keyring`, service name `standup-from-ai-sessions`) and never written to plain-text config files.
- **Zero Telemetry & No Auto-Posting:** No analytics, no central server, no manager reporting, and no automatic posting to Slack or Teams.

---

## Connecting LLM Providers & Optional Sources

### Core Sources (Required, Read Locally)
- **Claude Code:** Reads `%USERPROFILE%\.claude\projects\` (override with `--claude-dir`).
- **GitHub Copilot CLI:** Reads `%USERPROFILE%\.copilot\session-state\` or `%COPILOT_HOME%\session-state\` (override with `--copilot-home`).

### LLM Synthesis Providers (Configure in UI → Settings)
- **Authenticated Agent CLIs (Recommended):** Uses your locally authenticated `copilot` or `claude` CLI—zero extra API keys needed.
- **Direct API Key:** OpenAI, Anthropic, GitHub Models, or any OpenAI-compatible endpoint (API key saved securely in Windows Credential Manager).
- **Local Model (Ollama):** 100% offline synthesis via your local Ollama server.

### Optional Enrichment Sources (Graceful Degradation)

Every optional source is independent: if a source is unconfigured, unavailable, or fails, standup generation still succeeds and the UI clearly reports which source was skipped and why.

| Optional Source | Status | How to Connect |
|---|---|---|
| **Local Git** | **Available now** | Automatic & read-only on allowlisted workspaces (no credentials required; requires `git` on `PATH`). |
| **GitHub** (pushed commits, PRs, reviews) | Planned (Spec 009) | Will use `gh` CLI or a personal access token stored in Windows Credential Manager. |
| **Jira** (tickets moved/assigned/blocked) | Planned (Spec 010) | Will use Jira API token stored in Windows Credential Manager. |
| **Outlook 365 Calendar** (meetings) | Planned (Spec 011) | Will use Microsoft Graph OAuth 2.0 sign-in. |
| **Google Calendar** (meetings) | Planned (Spec 012) | Will use Google OAuth 2.0 sign-in. |

---

## Update & Uninstall (Including Settings & Credential Cleanup)

### Update to the Latest Version

Run the same single command in PowerShell—your local settings in `%APPDATA%\standup-from-ai-sessions` are preserved:

```powershell
python -m pip install --user --upgrade https://github.com/pgmartin2002-beep/standup-from-ai-sessions/archive/refs/heads/main.zip
```

### Uninstall Completely

1. **Remove the installed CLI package:**
   ```powershell
   python -m pip uninstall -y standup-from-ai-sessions
   ```
   *(If you installed with `uv` or `pipx`, run `uv tool uninstall standup-from-ai-sessions` or `pipx uninstall standup-from-ai-sessions`.)*

2. **Delete local settings and state files:**
   ```powershell
   Remove-Item -Recurse -Force "$env:APPDATA\standup-from-ai-sessions" -ErrorAction SilentlyContinue
   ```

3. **Remove stored credentials from Windows Credential Manager:**
   - **Via PowerShell (`cmdkey`):**
     ```powershell
     cmdkey /list | Select-String "standup-from-ai-sessions"
     ```
     For each listed `Target:` entry (e.g., `LegacyGeneric:target=...`), remove it with:
     ```powershell
     cmdkey /delete:<exact-target-name>
     ```
   - **Or via Windows UI:** Open **Control Panel → User Accounts → Credential Manager → Windows Credentials**, expand any **Generic Credentials** under `standup-from-ai-sessions`, and click **Remove**.

---

## Windows Troubleshooting

| Issue | Diagnosis & Fix |
|---|---|
| **`python` is not recognized** or **Python version < 3.11** | Install Python 3.12 with `winget install Python.Python.3.12` (or from [python.org](https://www.python.org/downloads/windows/) with *"Add python.exe to PATH"* checked), then close and reopen PowerShell. |
| **`standup-ai` is not recognized after install** | Python's user `Scripts` folder (`%APPDATA%\Python\Python3XX\Scripts`) may not be on `PATH` yet. Close and reopen PowerShell, or launch immediately using the built-in module fallback: `python -m standup_ai` (or `python -m standup_ai --demo`). |
| **Browser does not open automatically** | Copy the exact `http://127.0.0.1:<port>/?token=...` URL printed in PowerShell and paste it into your browser. (You can also pass `--no-browser` if you prefer opening it manually.) |
| **No sessions found on first launch** | Make sure you added your project root(s) to the **Workspace Allowlist** in Settings, widen the time window (e.g., `48h` or `72h`), or verify your Claude Code / Copilot CLI session folders exist (`--claude-dir` / `--copilot-home`). To test the app right away without sessions, run `standup-ai --demo`. |
| **Port already in use** | Omit `--port` so `standup-ai` automatically picks a free `127.0.0.1` port, or specify another free port with `standup-ai --port 8765`. |

---

## Releases & Verification

- See [`CHANGELOG.md`](./CHANGELOG.md) for concise versioned release notes.
- See [`docs/release-verification.md`](./docs/release-verification.md) for the clean-Windows release verification checklist.
- Automated tests run on Windows (`windows-latest`) for every pull request via `.github/workflows/ci.yml`.

## License

MIT — see repository license metadata.

---

## Would You Like to Contribute?

Clone the repository and set up a local development environment on Windows (Python 3.11+):

```powershell
git clone https://github.com/pgmartin2002-beep/standup-from-ai-sessions.git
cd standup-from-ai-sessions
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Run the test suite and launch the app in Demo Mode locally:

```powershell
python -m pytest -q
standup-ai --demo
```

Before opening a Pull Request:
- Read [`docs/intent.md`](./docs/intent.md), [`docs/adr/`](./docs/adr/), and [`AGENTS.md`](./AGENTS.md) for architecture decisions and our Spec-Driven Development workflow.
- Always work on a dedicated branch and open a Pull Request into `main`.
- Keep tests and fixtures 100% anonymized—never commit real session logs, tokens, or company-internal data.


