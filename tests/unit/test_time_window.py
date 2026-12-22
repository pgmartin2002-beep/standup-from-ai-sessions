from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from standup_ai import models
from standup_ai.models import TimeWindowMode, WarningCode, WorkingSchedule
from standup_ai.time_window import compute_time_window


def test_previous_workday_weekday_monday_holiday_and_custom_schedule():
    standard = WorkingSchedule(timezone="UTC")
    window, warnings = compute_time_window(
        schedule=standard, now=datetime(2026, 12, 22, 9, tzinfo=timezone.utc)
    )
    assert (window.start.day, window.start.hour) == (21, 0)
    assert window.end.hour == 23 and window.end.microsecond == 999999
    assert not warnings

    monday, _ = compute_time_window(
        schedule=standard, now=datetime(2026, 12, 21, 9, tzinfo=timezone.utc)
    )
    assert monday.start.date() == date(2026, 12, 18)
    assert monday.end == datetime(2026, 12, 20, 23, 59, 59, 999999, tzinfo=timezone.utc)
    holiday, _ = compute_time_window(
        schedule=WorkingSchedule(timezone="UTC", holidays=frozenset({date(2026, 12, 18)})),
        now=datetime(2026, 12, 21, 9, tzinfo=timezone.utc),
    )
    assert holiday.start.date() == date(2026, 12, 17)
    assert holiday.end.date() == date(2026, 12, 20)
    four_day, _ = compute_time_window(
        schedule=WorkingSchedule(working_days=frozenset({0, 1, 2, 3}), timezone="UTC"),
        now=datetime(2026, 12, 21, 9, tzinfo=timezone.utc),
    )
    assert four_day.start.date() == date(2026, 12, 17)
    assert four_day.end.date() == date(2026, 12, 20)


def test_consecutive_default_windows_neither_overlap_nor_leave_gaps():
    schedule = WorkingSchedule(timezone="Europe/Madrid", holidays=frozenset({date(2026, 12, 25)}))
    zone = ZoneInfo("Europe/Madrid")
    # Thursday, then Monday (Friday is a holiday), then Tuesday.
    windows = [
        compute_time_window(schedule=schedule, now=datetime(2026, 12, day, 9, tzinfo=zone))[0]
        for day in (24, 28, 29)
    ]
    for earlier, later in zip(windows, windows[1:]):
        assert later.start - earlier.end == timedelta(microseconds=1)


@pytest.mark.parametrize(
    ("mode", "hours"),
    [
        (TimeWindowMode.LAST_24H, 24),
        (TimeWindowMode.LAST_48H, 48),
        (TimeWindowMode.LAST_72H, 72),
    ],
)
def test_relative_windows(mode, hours):
    now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
    window, _ = compute_time_window(mode, WorkingSchedule(timezone="UTC"), now)
    assert window.end == now
    assert window.start == now - timedelta(hours=hours)


def test_relative_window_uses_elapsed_hours_across_dst():
    now = datetime(2026, 3, 9, 8, tzinfo=ZoneInfo("America/New_York"))
    window, _ = compute_time_window(
        TimeWindowMode.LAST_24H,
        WorkingSchedule(timezone="America/New_York"),
        now,
    )
    assert now.astimezone(timezone.utc) - window.start.astimezone(timezone.utc) == timedelta(hours=24)


def test_since_last_generated_valid_and_fallback():
    now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
    previous = now - timedelta(hours=8)
    valid, warnings = compute_time_window(
        TimeWindowMode.SINCE_LAST_GENERATED,
        WorkingSchedule(timezone="UTC"),
        now,
        previous,
    )
    assert valid.start == previous and valid.mode is TimeWindowMode.SINCE_LAST_GENERATED
    assert not warnings
    fallback, warnings = compute_time_window(
        TimeWindowMode.SINCE_LAST_GENERATED,
        WorkingSchedule(timezone="UTC"),
        now,
    )
    assert fallback.start.date() == date(2026, 12, 21)
    assert fallback.fallback_used
    assert warnings[0].code is WarningCode.FALLBACK_WINDOW_USED


def test_default_schedule_uses_host_timezone(monkeypatch):
    monkeypatch.setattr(models, "get_localzone_name", lambda: "Europe/Madrid")
    assert WorkingSchedule().timezone == "Europe/Madrid"
    window, _ = compute_time_window(now=datetime(2026, 12, 22, 9, tzinfo=timezone.utc))
    assert window.start == datetime(2026, 12, 20, 23, tzinfo=timezone.utc)


def test_default_schedule_falls_back_to_utc_when_host_timezone_is_unknown(monkeypatch):
    def unknown():
        raise LookupError("no timezone")

    monkeypatch.setattr(models, "get_localzone_name", unknown)
    assert WorkingSchedule().timezone == "UTC"


def test_dst_calendar_day_windows_have_23_and_25_hours():
    spring, _ = compute_time_window(
        schedule=WorkingSchedule(
            working_days=frozenset(range(7)), timezone="America/New_York"
        ),
        now=datetime(2026, 3, 9, 12, tzinfo=timezone.utc),
    )
    fall, _ = compute_time_window(
        schedule=WorkingSchedule(
            working_days=frozenset(range(7)), timezone="America/New_York"
        ),
        now=datetime(2026, 11, 2, 12, tzinfo=timezone.utc),
    )
    assert spring.end.astimezone(timezone.utc) - spring.start.astimezone(timezone.utc) + timedelta(microseconds=1) == timedelta(hours=23)
    assert fall.end.astimezone(timezone.utc) - fall.start.astimezone(timezone.utc) + timedelta(microseconds=1) == timedelta(hours=25)


def test_invalid_schedule_and_holiday_cap():
    with pytest.raises(ValueError, match="working_days"):
        WorkingSchedule(working_days=frozenset(), timezone="UTC")
    with pytest.raises(ValueError, match="0 through 6"):
        WorkingSchedule(working_days=frozenset({7}), timezone="UTC")
    with pytest.raises(ValueError, match="timezone"):
        WorkingSchedule(timezone="Not/AZone")
    today = date(2026, 12, 22)
    holidays = frozenset(today - timedelta(days=offset) for offset in range(1, 366))
    window, warnings = compute_time_window(
        schedule=WorkingSchedule(timezone="UTC", holidays=holidays),
        now=datetime(2026, 12, 22, 12, tzinfo=timezone.utc),
    )
    assert window.start.date() == today - timedelta(days=1)
    assert warnings[0].code is WarningCode.HOLIDAY_LOOKBACK_EXCEEDED
