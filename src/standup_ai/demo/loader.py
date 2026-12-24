"""Loader for the bundled, read-only anonymized synthetic demo dataset."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path

from standup_ai.demo.models import (
    DemoCalendarItem,
    DemoDataset,
    DemoGitHubItem,
    DemoJiraItem,
    DemoOptionalContext,
)
from standup_ai.ingestion.paths import normalize_workspace_path
from standup_ai.signals.models import (
    ExternalMergeSignal,
    GitCommitInfo,
    LocalGitWorkspaceSnapshot,
)


def _parse_utc(iso_text: str) -> datetime:
    dt = datetime.fromisoformat(iso_text.replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc)


def _resolve_demo_data_dir() -> Path:
    data_ref = resources.files("standup_ai.demo").joinpath("data")
    data_path = Path(str(data_ref))
    if not data_path.is_dir():
        raise FileNotFoundError(f"Bundled demo data directory not found: {data_path}")
    return data_path


def load_demo_dataset() -> DemoDataset:
    """Load the bundled synthetic demo dataset from package data."""
    data_dir = _resolve_demo_data_dir()
    context_path = data_dir / "demo_context.json"
    raw = json.loads(context_path.read_text(encoding="utf-8"))

    reference_now = _parse_utc(raw["reference_now_iso"])
    default_allowlist = tuple(str(p) for p in raw.get("default_allowlist", ()))
    default_denylist = tuple(str(p) for p in raw.get("default_denylist", ()))

    git_snapshots: dict[str, LocalGitWorkspaceSnapshot] = {}
    for entry in raw.get("git_snapshots", ()):
        commits = tuple(
            GitCommitInfo(
                sha=c["sha"],
                short_sha=c["short_sha"],
                timestamp=_parse_utc(c["timestamp"]),
                author_email=c["author_email"],
                author_name=c["author_name"],
                subject=c["subject"],
                branch_refs=tuple(c.get("branch_refs", ())),
                changed_files=tuple(c.get("changed_files", ())),
                is_unpushed=bool(c.get("is_unpushed", False)),
                is_merged_to_default=bool(c.get("is_merged_to_default", False)),
                ticket_keys=tuple(c.get("ticket_keys", ())),
            )
            for c in entry.get("commits", ())
        )
        snapshot = LocalGitWorkspaceSnapshot(
            workspace_path=entry["workspace_path"],
            repo_root=entry.get("repo_root"),
            is_git_repo=bool(entry.get("is_git_repo", True)),
            active_branch=entry.get("active_branch"),
            is_dirty=bool(entry.get("is_dirty", False)),
            uncommitted_files=tuple(entry.get("uncommitted_files", ())),
            remote_default_branch=entry.get("remote_default_branch"),
            commits=commits,
        )
        norm_key = normalize_workspace_path(snapshot.workspace_path)
        git_snapshots[norm_key] = snapshot

    merge_signals = tuple(
        ExternalMergeSignal(
            source_id=m["source_id"],
            workspace_path=m.get("workspace_path"),
            branch_name=m.get("branch_name"),
            commit_shas=tuple(m.get("commit_shas", ())),
            ticket_key=m.get("ticket_key"),
            pr_reference=m.get("pr_reference"),
            merged=bool(m.get("merged", False)),
        )
        for m in raw.get("external_merge_signals", ())
    )

    opt = raw.get("optional_context", {})
    optional_context = DemoOptionalContext(
        github_items=tuple(
            DemoGitHubItem(
                workspace=g["workspace"],
                ticket_key=g.get("ticket_key"),
                pr_number=int(g["pr_number"]),
                title=g["title"],
                state=g["state"],
                review_note=g.get("review_note"),
            )
            for g in opt.get("github_items", ())
        ),
        jira_items=tuple(
            DemoJiraItem(
                workspace=j["workspace"],
                ticket_key=j["ticket_key"],
                summary=j["summary"],
                status=j["status"],
                planned_next=j.get("planned_next"),
            )
            for j in opt.get("jira_items", ())
        ),
        calendar_items=tuple(
            DemoCalendarItem(
                workspace=c.get("workspace"),
                title=c["title"],
                start_iso=c["start_iso"],
                end_iso=c["end_iso"],
                day_bucket=c["day_bucket"],
            )
            for c in opt.get("calendar_items", ())
        ),
    )

    return DemoDataset(
        claude_projects_dir=data_dir / "claude_projects",
        copilot_home_dir=data_dir / "copilot_home",
        reference_now=reference_now,
        default_allowlist=default_allowlist,
        default_denylist=default_denylist,
        git_snapshots=git_snapshots,
        external_merge_signals=merge_signals,
        optional_context=optional_context,
    )
