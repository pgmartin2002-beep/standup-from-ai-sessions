"""Deterministic local-time standup window calculation."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from standup_ai.models import (
    IngestionWarning,
    TimeWindow,
    TimeWindowMode,
    WarningCode,
    WorkingSchedule,
)

MAX_HOLIDAY_LOOKBACK_DAYS = 365
_OVERRIDE_HOURS = {
    TimeWindowMode.LAST_24H: 24,
    TimeWindowMode.LAST_48H: 48,
    TimeWindowMode.LAST_72H: 72,
}


def _aware(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value


def _previous_working_day(
    local_now: datetime, schedule: WorkingSchedule
) -> tuple[date, IngestionWarning | None]:
    for offset in range(1, MAX_HOLIDAY_LOOKBACK_DAYS + 1):
        candidate = local_now.date() - timedelta(days=offset)
        if candidate.weekday() in schedule.working_days and candidate not in schedule.holidays:
            return candidate, None
    return local_now.date() - timedelta(days=1), IngestionWarning(
        code=WarningCode.HOLIDAY_LOOKBACK_EXCEEDED,
        message=(
            f"No working day found within {MAX_HOLIDAY_LOOKBACK_DAYS} days; "
            "using the previous calendar day."
        ),
    )


def compute_time_window(
    mode: TimeWindowMode = TimeWindowMode.PREVIOUS_WORKING_DAY,
    schedule: WorkingSchedule | None = None,
    now: datetime | None = None,
    last_generated_at: datetime | None = None,
) -> tuple[TimeWindow, list[IngestionWarning]]:
    schedule = schedule or WorkingSchedule()
    try:
        zone = ZoneInfo(schedule.timezone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Invalid IANA timezone: {schedule.timezone}") from exc

    current = _aware(now or datetime.now(timezone.utc), "now").astimezone(zone)
    warnings: list[IngestionWarning] = []

    if mode in _OVERRIDE_HOURS:
        start = (
            current.astimezone(timezone.utc) - timedelta(hours=_OVERRIDE_HOURS[mode])
        ).astimezone(zone)
        return TimeWindow(start, current, mode, schedule.timezone), warnings

    fallback_used = False
    if mode is TimeWindowMode.SINCE_LAST_GENERATED:
        current_utc = current.astimezone(timezone.utc)
        if (
            last_generated_at is not None
            and last_generated_at.tzinfo is not None
            and last_generated_at.utcoffset() is not None
            and last_generated_at <= current_utc.astimezone(last_generated_at.tzinfo)
        ):
            return (
                TimeWindow(
                    last_generated_at.astimezone(zone),
                    current,
                    mode,
                    schedule.timezone,
                ),
                warnings,
            )
        mode = TimeWindowMode.PREVIOUS_WORKING_DAY
        fallback_used = True
        warnings.append(
            IngestionWarning(
                code=WarningCode.FALLBACK_WINDOW_USED,
                message="No valid last-generated timestamp; using the previous working day.",
            )
        )

    target_day, warning = _previous_working_day(current, schedule)
    if warning is not None:
        warnings.append(warning)
    start = datetime.combine(target_day, time.min, tzinfo=zone)
    # End just before today so weekend or holiday work done since then is kept.
    end = datetime.combine(current.date() - timedelta(days=1), time.max, tzinfo=zone)
    return (
        TimeWindow(
            start=start,
            end=end,
            mode=mode,
            timezone=schedule.timezone,
            fallback_used=fallback_used,
        ),
        warnings,
    )
