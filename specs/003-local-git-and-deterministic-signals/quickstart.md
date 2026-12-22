# Quickstart Validation: Local Git Inspection and Deterministic Signals

**Feature**: `003-local-git-and-deterministic-signals`  
**Date**: 2026-12-22

## Prerequisites

- Python 3.11+ installed in the active virtual environment
- `git` available on `PATH` (for real temporary-repo integration tests; missing-git degradation is also covered via mocked/empty PATH tests)
- Package installed in editable mode:
  ```powershell
  python -m pip install -e ".[dev]"
  ```

## Validation Commands

1. **Run unit tests for optional-source contract, local Git inspector, classifier, ticket matcher, and deduplicator**:
   ```powershell
   pytest tests/unit/test_source_contract.py tests/unit/test_local_git.py tests/unit/test_classifier.py tests/unit/test_tickets_and_dedup.py -v
   ```
2. **Run end-to-end enrichment integration tests (using ephemeral synthetic Git repos and Spec 002 compacted sessions)**:
   ```powershell
   pytest tests/integration/test_signals_pipeline.py -v
   ```
3. **Run the full test suite (Specs 001 + 002 + 003)**:
   ```powershell
   pytest -q
   ```

## Expected Validation Outcomes

- **All 4 evidence categories verified deterministically**:
  - Edited files committed and reachable from `origin/main` → `applied_validated`.
  - Edited files uncommitted (dirty), in unpushed commits, or on a pushed unmerged branch → `applied_pending_review`.
  - Read/search-only sessions or unchecked plan items → `proposed_research`.
  - Zero-tool, zero-plan conversational sessions → `prose_inferred` with `inferred=True`.
- **Never falsely validated**: With `enable_local_git=False`, missing `git`, non-Git folders, or repos without `origin/main`, zero items receive `applied_validated`, and `EnrichmentReport.sources` reports the exact `SourceStatus` and `skip_reason`.
- **Author & branch filtering**: Commits by other authors are excluded; commits by the user on another local branch within the window are included.
- **Multi-agent de-duplication**: Claude Code + Copilot CLI sessions + local commits for `PROJ-123` collapse into a single `WorkItem`; ticketless sessions remain grouped by workspace/branch.
- **Performance**: Enrichment across 10 temporary Git workspaces completes in `< 3.0s` on Windows.
