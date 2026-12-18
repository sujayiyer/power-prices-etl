"""Open-Meteo hourly weather for five German locations (one request covers all five).

Days older than OPEN_METEO_ARCHIVE_LAG_DAYS come from the ERA5 archive, fetched a month at a
time and cached; recent days come from the forecast API, which also serves the past few days.
"""

from __future__ import annotations

import calendar
from datetime import UTC, date, datetime, timedelta

import httpx

from etl.config import (
    OPEN_METEO_ARCHIVE_LAG_DAYS,
    OPEN_METEO_ARCHIVE_URL,
    OPEN_METEO_FORECAST_URL,
    OPEN_METEO_HOURLY,
    WEATHER_LOCATIONS,
)
from etl.http import Fetcher
from etl.models import WeatherRecord
from etl.timeutils import local_day_bounds_utc, to_local_iso, today_local


def request_for(day: date, today: date | None = None) -> tuple[str, dict[str, str]]:
    """URL and params whose UTC window covers the whole German day `day`."""
    today = today or today_local()
    cutoff = today - timedelta(days=OPEN_METEO_ARCHIVE_LAG_DAYS)
    if day <= cutoff:
        url = OPEN_METEO_ARCHIVE_URL
        month_start = day.replace(day=1)
        month_end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
        start, end = month_start - timedelta(days=1), min(month_end, cutoff)
    else:
        # One request for the whole recent window (cached), not one per day.
        url = OPEN_METEO_FORECAST_URL
        start, end = cutoff, max(day, today - timedelta(days=1))
    params = {
        "latitude": ",".join(f"{loc.latitude}" for loc in WEATHER_LOCATIONS),
        "longitude": ",".join(f"{loc.longitude}" for loc in WEATHER_LOCATIONS),
        "hourly": ",".join(OPEN_METEO_HOURLY),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "timezone": "GMT",
        "wind_speed_unit": "ms",
    }
    return url, params


def parse(payload: list[dict] | dict, day: date) -> list[WeatherRecord]:
    """Keep the hours of the German day `day` from a (multi-location) response."""
    items = payload if isinstance(payload, list) else [payload]
    if len(items) != len(WEATHER_LOCATIONS):
        raise ValueError(f"expected {len(WEATHER_LOCATIONS)} locations, got {len(items)}")
    start, end = local_day_bounds_utc(day)
    records: list[WeatherRecord] = []
    for loc, item in zip(WEATHER_LOCATIONS, items, strict=True):
        hourly = item["hourly"]
        for i, t in enumerate(hourly["time"]):
            ts = datetime.fromisoformat(t).replace(tzinfo=UTC)
            if not start <= ts < end:
                continue
            records.append(
                WeatherRecord(
                    location=loc.name,
                    latitude=loc.latitude,
                    longitude=loc.longitude,
                    timestamp_utc=ts,
                    timestamp_local=to_local_iso(ts),
                    **{col: hourly[api][i] for api, col in OPEN_METEO_HOURLY.items()},
                )
            )
    return records


def extract_weather(
    day: date, fetcher: Fetcher, today: date | None = None
) -> tuple[list[WeatherRecord], list[str]]:
    url, params = request_for(day, today)
    payload = fetcher.get_json(url, params)
    return parse(payload, day), [str(httpx.URL(url, params=params))]
