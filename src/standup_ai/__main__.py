"""Allow running the local standup web UI via `python -m standup_ai`."""

from standup_ai.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
