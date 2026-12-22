import subprocess
import os
from datetime import datetime, timedelta, timezone

import pytest

from standup_ai.models import TimeWindow, TimeWindowMode
from standup_ai.signals.local_git import inspect_local_git_workspaces
from standup_ai.sources.contract import SourceStatus


def _git(repo, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=check,
        capture_output=True,
        text=True,
    )


def _repo(tmp_path, *, remote=False):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Synthetic Developer")
    _git(repo, "config", "user.email", "dev@example.test")
    (repo / "README.md").write_text("synthetic\n")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial")
    if remote:
        bare = tmp_path / "origin.git"
        _git(tmp_path, "init", "--bare", str(bare))
        _git(repo, "remote", "add", "origin", str(bare))
        _git(repo, "push", "-u", "origin", "main")
        _git(repo, "remote", "set-head", "origin", "main")
    return repo


def _window():
    now = datetime.now(timezone.utc)
    return TimeWindow(
        start=now - timedelta(days=2),
        end=now + timedelta(seconds=2),
        mode=TimeWindowMode.LAST_48H,
        timezone="UTC",
    )


def test_inspection_reports_branch_dirty_paths_and_deduplicates_workspace(tmp_path):
    repo = _repo(tmp_path)
    (repo / "changed.txt").write_text("dirty\n")

    result = inspect_local_git_workspaces([str(repo), str(repo / ".")], _window())

    assert result.status == SourceStatus.PARTIAL
    assert len(result.items) == 1
    snapshot = result.items[0]
    assert snapshot.active_branch == "main"
    assert snapshot.is_dirty
    assert "changed.txt" in snapshot.uncommitted_files
    assert snapshot.commits


def test_inspection_finds_commit_on_other_local_branch_and_author_filters(tmp_path):
    repo = _repo(tmp_path)
    _git(repo, "checkout", "-b", "feature/PROJ-123")
    (repo / "feature.txt").write_text("work\n")
    _git(repo, "add", "feature.txt")
    _git(repo, "commit", "-m", "PROJ-123 implement feature")
    _git(repo, "checkout", "main")

    result = inspect_local_git_workspaces([str(repo)], _window())

    commit = next(item for item in result.items[0].commits if "PROJ-123" in item.subject)
    assert commit.is_unpushed
    assert not commit.is_merged_to_default
    assert "feature.txt" in commit.changed_files


def test_inspection_redacts_git_subject_and_branch_name(tmp_path):
    repo = _repo(tmp_path, remote=True)
    secret_branch = "feature/ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    _git(repo, "checkout", "-b", secret_branch)
    secret_path = "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ.py"
    (repo / secret_path).write_text("x\n")
    _git(repo, "add", secret_path)
    _git(repo, "commit", "-m", "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    _git(repo, "push", "-u", "origin", secret_branch)
    _git(repo, "remote", "set-head", "origin", secret_branch)
    dirty_path = "dirty_ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ.py"
    (repo / dirty_path).write_text("dirty\n")

    result = inspect_local_git_workspaces([str(repo)], _window())
    snapshot = result.items[0]

    assert "ghp_" not in snapshot.active_branch
    assert "ghp_" not in snapshot.remote_default_branch
    assert all("ghp_" not in path for path in snapshot.uncommitted_files)
    assert all("ghp_" not in path for commit in snapshot.commits for path in commit.changed_files)
    assert all("ghp_" not in ref for commit in snapshot.commits for ref in commit.branch_refs)
    assert all("ghp_" not in commit.subject for commit in snapshot.commits)


def test_inspection_redacts_repo_paths_commit_identity_and_error_output(tmp_path):
    secret_token = "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    repo = tmp_path / f"repo_{secret_token}"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", f"Dev {secret_token}")
    _git(repo, "config", "user.email", f"{secret_token}@example.test")
    (repo / "README.md").write_text("synthetic\n")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial")

    result = inspect_local_git_workspaces([str(repo)], _window())
    snapshot = result.items[0]

    assert secret_token not in snapshot.workspace_path
    assert snapshot.repo_root is not None
    assert secret_token not in snapshot.repo_root
    assert snapshot.commits
    assert all(secret_token not in commit.author_name for commit in snapshot.commits)
    assert all(secret_token not in commit.author_email for commit in snapshot.commits)
    assert all(
        secret_token not in (warning.source_path or "") and secret_token not in warning.message
        for warning in snapshot.warnings
    )

    non_git = tmp_path / f"non_git_{secret_token}"
    non_git.mkdir()
    degraded = inspect_local_git_workspaces([str(non_git)], _window())
    degraded_snapshot = degraded.items[0]

    assert secret_token not in degraded_snapshot.workspace_path
    assert secret_token not in (degraded_snapshot.skip_reason or "")
    assert all(
        secret_token not in (warning.source_path or "") and secret_token not in warning.message
        for warning in degraded_snapshot.warnings
    )


def test_inspection_selects_commits_by_author_timestamp_not_committer_date(tmp_path):
    repo = _repo(tmp_path)
    now = datetime.now(timezone.utc)
    old = now - timedelta(days=3)

    def commit_with_dates(filename, message, author_date, committer_date):
        (repo / filename).write_text("synthetic\n")
        _git(repo, "add", filename)
        env = os.environ.copy()
        env["GIT_AUTHOR_DATE"] = author_date.isoformat()
        env["GIT_COMMITTER_DATE"] = committer_date.isoformat()
        subprocess.run(
            ["git", "-C", str(repo), "commit", "-m", message],
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )

    commit_with_dates("author-in-window.txt", "author timestamp is in", now, old)
    commit_with_dates("author-out-window.txt", "author timestamp is out", old, now)

    result = inspect_local_git_workspaces([str(repo)], _window())
    subjects = {commit.subject for commit in result.items[0].commits}

    assert "author timestamp is in" in subjects
    assert "author timestamp is out" not in subjects


def test_inspection_filters_other_authors_and_reports_identity_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty-global-config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = _repo(tmp_path)
    _git(repo, "config", "user.email", "other@example.test")
    (repo / "other.txt").write_text("other author\n")
    _git(repo, "add", "other.txt")
    _git(repo, "commit", "-m", "other author work")
    _git(repo, "config", "user.email", "dev@example.test")

    filtered = inspect_local_git_workspaces([str(repo)], _window())
    assert all(commit.author_email == "dev@example.test" for commit in filtered.items[0].commits)
    assert not any(commit.subject == "other author work" for commit in filtered.items[0].commits)

    _git(repo, "config", "--unset", "user.email")
    _git(repo, "config", "--unset", "user.name")
    fallback = inspect_local_git_workspaces([str(repo)], _window())
    assert any("identity is not configured" in warning.message for warning in fallback.warnings)


def test_inspection_detects_commit_merged_to_origin_default(tmp_path):
    repo = _repo(tmp_path, remote=True)
    (repo / "merged.txt").write_text("merged\n")
    _git(repo, "add", "merged.txt")
    _git(repo, "commit", "-m", "PROJ-123 merged change")
    _git(repo, "push")
    result = inspect_local_git_workspaces([str(repo)], _window())

    commit = next(item for item in result.items[0].commits if "PROJ-123" in item.subject)
    assert commit.is_merged_to_default
    assert not commit.is_unpushed


def test_inspection_degrades_for_non_git_and_disabled_source(tmp_path):
    non_repo = tmp_path / "not-a-repository"
    non_repo.mkdir()

    degraded = inspect_local_git_workspaces([str(non_repo)], _window())
    disabled = inspect_local_git_workspaces([str(non_repo)], _window(), enabled=False)

    assert degraded.status == SourceStatus.ERROR
    assert degraded.skip_reason
    assert disabled.status == SourceStatus.SKIPPED
    assert disabled.skip_reason


def test_inspection_handles_corrupted_git_metadata(tmp_path):
    repo = tmp_path / "corrupted"
    repo.mkdir()
    (repo / ".git").mkdir()

    result = inspect_local_git_workspaces([str(repo)], _window())

    assert result.status == SourceStatus.ERROR
    assert result.items[0].skip_reason
    assert result.items[0].warnings


def test_inspection_reports_missing_git_and_timeout(tmp_path, monkeypatch):
    import standup_ai.signals.local_git as local_git

    monkeypatch.setattr(local_git.shutil, "which", lambda _: None)
    missing = inspect_local_git_workspaces([str(tmp_path)], _window())
    assert missing.status == SourceStatus.ERROR
    assert "not found" in missing.skip_reason

    monkeypatch.undo()
    monkeypatch.setattr(
        local_git.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            subprocess.TimeoutExpired("git", 0.001)
        ),
    )
    timed_out = inspect_local_git_workspaces([str(tmp_path)], _window())
    assert timed_out.status == SourceStatus.ERROR
    assert "timed out" in timed_out.items[0].skip_reason


def test_inspection_handles_detached_and_unborn_head(tmp_path):
    repo = _repo(tmp_path)
    _git(repo, "checkout", "--detach")
    detached = inspect_local_git_workspaces([str(repo)], _window()).items[0]

    unborn_repo = tmp_path / "unborn"
    unborn_repo.mkdir()
    _git(unborn_repo, "init", "-b", "main")
    unborn = inspect_local_git_workspaces([str(unborn_repo)], _window()).items[0]

    assert detached.is_detached_head
    assert detached.active_branch is None
    assert unborn.is_unborn_branch
    assert unborn.active_branch == "main"

