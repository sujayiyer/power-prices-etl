"""SMARD (Bundesnetzagentur) chart_data endpoints.

Each series has an index of weekly files:
  {base}/{filter}/{region}/index_hour.json             -> {"timestamps": [ms, ...]}
  {base}/{filter}/{region}/{filter}_{region}_hour_{ts}.json -> {"series": [[ms, value|null], ...]}
Timestamps are epoch milliseconds (absolute instants), each the start of an hour.
"""

from __future__ import annotations

import bisect
from datetime import date

from etl.config import (
    SMARD_BASE_URL,
    SMARD_GENERATION_FILTERS,
    SMARD_LOAD_FILTER,
    SMARD_PRICE_FILTER,
    SMARD_PRICE_REGION,
    SMARD_REGION,
)
from etl.http import Fetcher
from etl.models import SmardGenerationRecord, SmardLoadRecord, SmardPriceRecord
from etl.timeutils import from_epoch_ms, local_day_bounds_utc, to_epoch_ms
from etl.timeutils import to_local_iso as _local

RESOLUTION = "hour"


def index_url(filter_id: int, region: str) -> str:
    return f"{SMARD_BASE_URL}/{filter_id}/{region}/index_{RESOLUTION}.json"


def series_url(filter_id: int, region: str, week_ts: int) -> str:
    return f"{SMARD_BASE_URL}/{filter_id}/{region}/{filter_id}_{region}_{RESOLUTION}_{week_ts}.json"


def fetch_day_series(
    fetcher: Fetcher, filter_id: int, region: str, day: date
) -> tuple[dict[int, float | None], list[str]]:
    """Values keyed by epoch-ms hour start for one German day, plus the URLs used."""
    start, end = local_day_bounds_utc(day)
    start_ms, end_ms = to_epoch_ms(start), to_epoch_ms(end)
    idx_url = index_url(filter_id, region)
    weeks = sorted(fetcher.get_json(idx_url)["timestamps"])
    # Weekly files covering [start_ms, end_ms): the last week starting <= start, up to end.
    first = max(bisect.bisect_right(weeks, start_ms) - 1, 0)
    last = max(bisect.bisect_left(weeks, end_ms) - 1, first)
    urls = [idx_url]
    values: dict[int, float | None] = {}
    for week_ts in weeks[first : last + 1]:
        url = series_url(filter_id, region, week_ts)
        urls.append(url)
        for ts, value in fetcher.get_json(url)["series"]:
            if start_ms <= ts < end_ms:
                values[int(ts)] = None if value is None else float(value)
    return values, urls


def extract_generation(
    day: date, fetcher: Fetcher
) -> tuple[list[SmardGenerationRecord], list[str]]:
    by_source: dict[str, dict[int, float | None]] = {}
    urls: list[str] = []
    for name, filter_id in SMARD_GENERATION_FILTERS.items():
        by_source[name], u = fetch_day_series(fetcher, filter_id, SMARD_REGION, day)
        urls += u
    # Hours present in any series; a missing hour then fails the row-count check.
    hours = sorted(set().union(*by_source.values()))
    records = [
        SmardGenerationRecord(
            timestamp_utc=from_epoch_ms(ms),
            timestamp_local=_local(from_epoch_ms(ms)),
            **{name: series.get(ms) for name, series in by_source.items()},
        )
        for ms in hours
    ]
    return records, urls


def extract_prices(day: date, fetcher: Fetcher) -> tuple[list[SmardPriceRecord], list[str]]:
    values, urls = fetch_day_series(fetcher, SMARD_PRICE_FILTER, SMARD_PRICE_REGION, day)
    return [
        SmardPriceRecord(
            timestamp_utc=from_epoch_ms(ms),
            timestamp_local=_local(from_epoch_ms(ms)),
            price_eur_mwh=v,
        )
        for ms, v in sorted(values.items())
    ], urls


def extract_load(day: date, fetcher: Fetcher) -> tuple[list[SmardLoadRecord], list[str]]:
    values, urls = fetch_day_series(fetcher, SMARD_LOAD_FILTER, SMARD_REGION, day)
    return [
        SmardLoadRecord(
            timestamp_utc=from_epoch_ms(ms),
            timestamp_local=_local(from_epoch_ms(ms)),
            load_mwh=v,
        )
        for ms, v in sorted(values.items())
    ], urls
