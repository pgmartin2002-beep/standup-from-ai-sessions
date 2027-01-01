# Data Model: Packaging, Community README, and Release

**Feature**: `008-packaging-and-release`  
**Date**: 2026-12-24

## Entities

### 1. PackageVersionMetadata
Represents the canonical semantic version of the distributable package and its consistency invariants.

- **Fields**:
  - `version`: Semantic version string (`MAJOR.MINOR.PATCH`, e.g., `0.1.0`)
  - `package_name`: Distribution name (`standup-from-ai-sessions`)
  - `cli_command`: Installed entry point (`standup-ai`)
  - `min_python`: Tuple `(3, 11)` matching `requires-python = ">=3.11"`
- **Validation Rules**:
  - `pyproject.toml [project].version` MUST match `standup_ai.version.FALLBACK_VERSION`, `standup_ai.__version__`, `standup-ai --version` output, and the latest non-unreleased heading in `CHANGELOG.md` when cutting a release.
  - On a tagged release `vX.Y.Z`, `X.Y.Z` MUST equal `pyproject.toml [project].version`.

### 2. LocalUserDataFootprint
Represents all persistent host-machine locations touched during normal (non-demo) use, documented for clean uninstall and data removal.

- **Fields**:
  - `config_dir_windows`: `%APPDATA%\standup-from-ai-sessions` (stores `config.json` / `settings.json` and `state.json`)
  - `credential_service_name`: `standup-from-ai-sessions` (stored as Generic Credentials in Windows Credential Manager via `keyring`)
  - `cli_install_location`: User Python Scripts directory (`%APPDATA%\Python\Python3XX\Scripts\standup-ai.exe`) or isolated tool environment (`uv` / `pipx`)
- **Validation Rules**:
  - Demo mode (`--demo`) MUST NOT read from or write to any `LocalUserDataFootprint` path.
  - README uninstall documentation MUST list every field above with exact Windows removal commands.

### 3. ReleaseNotesEntry
Represents a versioned release entry in `CHANGELOG.md` used both for human readers and automated GitHub Release publishing.

- **Fields**:
  - `version`: Semantic version (`X.Y.Z`)
  - `release_date`: ISO date (`YYYY-MM-DD`)
  - `summary_bullets`: Short, user-facing list of Added / Changed / Fixed items
- **Validation Rules**:
  - Must be parseable deterministically by the release workflow so the GitHub Release body contains only that version's concise release notes.

### 4. CleanWindowsVerificationRecord
Represents the structured checklist in `docs/release-verification.md` executed on a clean Windows environment before publishing a release.

- **Stages**:
  1. Prerequisites & missing-runtime check
  2. Fresh single-command install (outside repo checkout) & `standup-ai --version`
  3. Demo Mode launch (`standup-ai --demo`), preview inspection, draft generation, and clipboard copy (< 5 min total)
  4. Real-session flow (`standup-ai`), workspace allowlist configuration, redacted preview, draft generation, and copy
  5. Update command verification
  6. Uninstall + `%APPDATA%\standup-from-ai-sessions` deletion + Windows Credential Manager cleanup verification
