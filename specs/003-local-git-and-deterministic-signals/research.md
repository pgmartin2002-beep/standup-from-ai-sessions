# Research: Local Git Inspection and Deterministic Signals

**Feature**: `003-local-git-and-deterministic-signals`  
**Date**: 2026-12-22

## 1. Local Git Inspection Strategy on Windows

- **Decision**: Use Python standard-library `subprocess.run` invoking the system `git` executable with explicit arguments (`shell=False`), `-C <workspace>`, `GIT_OPTIONAL_LOCKS=0`, `GIT_TERMINAL_PROMPT=0`, UTF-8 decoding (`errors="replace"`), and a per-command timeout (default `2.0s`).
- **Rationale**:
  - Zero third-party dependencies (`GitPython` / `pygit2` add native build or handle-leak issues on Windows, violating ADR-001 and Constitution Principle V).
  - `GIT_OPTIONAL_LOCKS=0` prevents read-only `git status` / `git log` from contending with IDE or agent git locks on Windows.
  - `GIT_TERMINAL_PROMPT=0` guarantees zero-auth, zero-interactive-prompt execution.
  - `shutil.which("git")` cleanly detects missing Git installations and returns a standardized `OptionalSourceResult(status=SourceStatus.UNAVAILABLE / SKIPPED)`.
- **Alternatives considered**:
  - *GitPython*: Spawns git subprocesses anyway while adding a dependency and known Windows file-handle locking pitfalls.
  - *pygit2 (libgit2)*: Requires native C binaries/wheels and adds install risk on Windows.
  - *Parsing `.git/` files manually*: Brittle with packfiles, worktrees, packed-refs, and reftables.

## 2. Detecting Remote Default Branch, Unpushed Commits, and Merged Status Without Network

- **Decision**: Inspect only local refs (never run `git fetch`):
  1. Resolve remote default branch ref in order: `git symbolic-ref --quiet refs/remotes/origin/HEAD` → strip `refs/remotes/` (e.g., `origin/main`), else check `git show-ref --verify --quiet refs/remotes/origin/main`, else `refs/remotes/origin/master`. If none exists, `remote_default_branch = None`.
  2. Discover in-window commits across all local branches plus `remote_default_branch` (if present) using `git log --all --since=<start_iso> --until=<end_iso>` with NUL/unit-separator formatting (`%H`, `%aI`, `%ae`, `%an`, `%s`, `%D`), plus `--name-only` or per-commit file list.
  3. Filter commits by author: read `git config --get user.email` (case-insensitive match) and fallback to `git config --get user.name`; if neither is set, include in-window commits and emit a non-fatal warning.
  4. Determine `is_merged_to_default`: if `remote_default_branch` exists, check `git merge-base --is-ancestor <sha> <remote_default_branch>` (or collect all ancestors via `git rev-list <remote_default_branch>` once for the window).
  5. Determine `is_unpushed`: collect commits reachable from local branches but not from any remote-tracking ref via `git log --branches --not --remotes --format=%H`. Any in-window commit in this set has `is_unpushed = True`.
- **Rationale**:
  - Strictly zero-network and zero-auth (Constitution Principle IV, ADR-003).
  - Scanning `--all` catches commits made yesterday on a branch even if the developer switched branches this morning (Clarification Q2).
  - Author filtering prevents teammates' pulled commits from polluting the developer's standup (Clarification Q1).
  - Using `git log --branches --not --remotes` handles both tracked and untracked local branches in a single fast command.
- **Alternatives considered**:
  - *Running `git fetch`*: Violates zero-auth/zero-network requirement and can hang or prompt for credentials.
  - *Checking only `HEAD`*: Misses yesterday's commits if the user switched branches before running standup.

## 3. Deterministic Evidence Classification Boundary

- **Decision**:
  - Canonical file-editing tool names (case-insensitive): `edit`, `create`, `apply_patch`, `write`, `write_file`, `str_replace_editor`, `replace_string_in_file`, `multiedit`, `notebookedit`, `patch`. Also treat non-empty `CompactedSession.edited_files` as a file-editing signal.
  - **Category 1 (`applied_validated`)**: Session has file-editing signals AND either (a) a matching in-window commit in the workspace is verified `is_merged_to_default == True` (touching at least one edited file or matching the session's branch/ticket), OR (b) an `ExternalMergeSignal` (from future Spec 009 GitHub source) marks the session's branch/commit as merged.
  - **Category 2 (`applied_pending_review`)**: Session has file-editing signals without merge verification (dirty working tree, unpushed commit, pushed unmerged branch, local Git disabled/unavailable/non-Git/no remote default branch, or clean tree with no matching commit — in which case a warning notes no matching Git changes were found).
  - **Category 3 (`proposed_research`)**: Session has NO file-editing signals, AND has at least one tool call (`EventKind.TOOL_CALL` / `EventKind.TOOL_RESULT`) OR at least one unchecked `PlanItem` (`completed == False`).
  - **Category 4 (`prose_inferred`)**: Session has NO file-editing signals, NO tool calls, NO plan items, and NO matching Git signals → `EvidenceCategory.PROSE_INFERRED` with `inferred = True`.
  - Mixed sessions (file edits + unchecked plan items) keep the applied-edit evidence item as primary and emit an additional `proposed_research` evidence item for the unchecked plan items; prose-only suggestions inside mixed sessions are left for Spec 005 LLM synthesis (Clarification Q3).
- **Rationale**: 100% deterministic, language-independent, zero brittle prose regexes, and never falsely claims `applied_validated` when Git is absent or disabled.
- **Alternatives considered**:
  - *Regex scanning assistant prose for recommendation verbs*: Fragile across English/Spanish and prone to false positives.

## 4. Shared Optional Source Contract Design

- **Decision**: Define `standup_ai.sources.contract` with:
  - `SourceStatus(str, Enum)`: `OK = "ok"`, `SKIPPED = "skipped"`, `PARTIAL = "partial"`, `ERROR = "error"`.
  - `OptionalSourceResult(Generic[T])`: frozen dataclass with `source_id: str`, `status: SourceStatus`, `items: tuple[T, ...] = ()`, `skip_reason: str | None = None`, `warnings: tuple[IngestionWarning, ...] = ()`, `metadata: Mapping[str, Any] = MappingProxyType({})`.
  - `OptionalSource(Protocol[T])`: `source_id: str` and `collect(...) -> OptionalSourceResult[T]`.
- **Rationale**: Lightweight, stdlib-only, directly reusable by Local Git (Spec 003), GitHub (Spec 009), Jira (Spec 010), Outlook 365 Calendar (Spec 011), and Google Calendar (Spec 012) without coupling to any specific source payload.
- **Alternatives considered**:
  - *Untyped dicts*: Error-prone and inconsistent with the frozen-dataclass style established in Specs 001 and 002.

## 5. Ticket Matching & Multi-Agent De-duplication

- **Decision**:
  - Default ticket regex: `\b([A-Z][A-Z0-9]+-\d+)\b` (configurable via parameter), matching standard Jira/Linear/GitHub-project issue keys while ignoring common false-positive prefixes if needed (e.g., `UTF-8`, `SHA-256`, `HTTP-2` via length/numeric checks or standard `[A-Z]{2,10}-\d+` — wait: let's require `[A-Z][A-Z0-9]{1,9}-\d+` and exclude known technical tokens like `UTF-8`, `ISO-8601`, `SHA-256`, `TLS-1`, `AES-256`!).
  - Primary ticket precedence for a session: (1) ticket key found in the workspace's active/matched branch name, (2) ticket key in user prompts / session summary, (3) ticket key in matched local commits for that workspace in the window. Secondary distinct ticket keys are retained in `related_tickets`.
  - De-duplication grouping key:
    - If `primary_ticket` is present: group by `primary_ticket` (case-normalized uppercase), merging sessions from any agent (Claude Code, Copilot CLI) and matching local Git commits into one `WorkItem`.
    - If `primary_ticket` is `None` (ticketless): group by `(normalized_workspace_root, branch_name or "")` so multiple ticketless sessions on the same repo/branch merge cleanly while distinct repos/branches remain separate.
- **Rationale**: Prevents false ticket matches on `UTF-8`/`SHA-256`, guarantees deterministic grouping across agents, and keeps ticketless work visible for the `AI-specific note`.
