"""German local days <-> UTC hours."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from etl.config import LOCAL_TZ


def local_day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """UTC start (inclusive) and end (exclusive) of a German calendar day."""
    start = datetime.combine(day, time(0), tzinfo=LOCAL_TZ).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=LOCAL_TZ).astimezone(UTC)
    return start, end


def expected_hours(day: date) -> int:
    """24, or 23/25 on the clock-change days."""
    start, end = local_day_bounds_utc(day)
    return int((end - start) / timedelta(hours=1))


def hours_of_day(day: date) -> list[datetime]:
    start, _ = local_day_bounds_utc(day)
    return [start + timedelta(hours=i) for i in range(expected_hours(day))]


def to_local_iso(ts_utc: datetime) -> str:
    return ts_utc.astimezone(LOCAL_TZ).isoformat()


def from_epoch_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def to_epoch_ms(ts: datetime) -> int:
    return int(ts.timestamp() * 1000)


def date_range(start: date, end: date) -> list[date]:
    if end < start:
        raise ValueError(f"end {end} is before start {start}")
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def today_local() -> date:
    return datetime.now(LOCAL_TZ).date()


def last_n_days(n: int, today: date | None = None) -> list[date]:
    """The n complete German days before today, oldest first."""
    today = today or today_local()
    return [today - timedelta(days=i) for i in range(n, 0, -1)]
