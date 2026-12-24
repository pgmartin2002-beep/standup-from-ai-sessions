# Quickstart: Demo Mode (`007-demo-mode`)

## Run Interactive Demo Mode (Zero Setup, Offline)
```powershell
standup-ai --demo
```
Or without opening a browser automatically:
```powershell
standup-ai --demo --no-browser
```

## What to Verify in Under 60 Seconds
1. Browser opens directly to the populated workspace preview (onboarding skipped) with a visible **Demo Mode** banner.
2. Synthetic Claude Code and Copilot CLI sessions appear for `acme-payments` and `acme-analytics`; `scratch-experiments` (denylisted) and `weekend-chess-bot` (non-allowlisted) are excluded.
3. Open **Payload Inspector** and verify the synthetic API token is redacted (`[REDACTED:...]`) with a visible redaction count.
4. Uncheck a session and confirm the payload updates immediately to omit that session.
5. Click **Generate Standup** (with `Demo Offline (Deterministic)` selected, zero API keys, zero network) and verify a 4-block standup appears with grounded `AI-specific note` classifications.
6. Toggle **Slack ↔ Teams** format (instant, zero regeneration), switch language to **Spanish (`es`)** and regenerate, edit the text, and click **Copy**.
7. Optionally click **Reset Demo** to restore default demo state at any time.

## Run Automated End-to-End Verification Suite
```powershell
pytest tests/e2e/test_demo_mode_e2e.py
```
