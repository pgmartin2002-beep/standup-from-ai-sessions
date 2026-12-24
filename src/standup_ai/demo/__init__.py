"""Bundled anonymized synthetic demo mode dataset and offline deterministic provider."""

from standup_ai.demo.loader import load_demo_dataset
from standup_ai.demo.models import (
    DemoCalendarItem,
    DemoDataset,
    DemoGitHubItem,
    DemoJiraItem,
    DemoOptionalContext,
)
from standup_ai.demo.provider import DemoOfflineProvider

__all__ = [
    "DemoCalendarItem",
    "DemoDataset",
    "DemoGitHubItem",
    "DemoJiraItem",
    "DemoOfflineProvider",
    "DemoOptionalContext",
    "load_demo_dataset",
]
