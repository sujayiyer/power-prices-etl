"""Extractors against recorded SMARD and Open-Meteo responses (tests/fixtures/api)."""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from etl.checks import validate
from etl.config import SMARD_GENERATION_FILTERS, WEATHER_LOCATIONS
from etl.models import SmardGenerationRecord, SmardPriceRecord, WeatherRecord, records_to_table
from etl.replay import replay_fetcher
from etl.sources import extract
from etl.sources.open_meteo import request_for

API = Path(__file__).parent / "fixtures" / "api"
NORMAL, SPRING, AUTUMN = date(2024, 4, 3), date(2024, 3, 31), date(2024, 10, 27)


@pytest.fixture(scope="module")
def fetcher():
    return replay_fetcher(API)


@pytest.mark.parametrize("source", ["smard_generation", "smard_prices", "smard_load"])
@pytest.mark.parametrize(("day", "hours"), [(NORMAL, 24), (SPRING, 23), (AUTUMN, 25)])
def test_smard_rows_per_day(fetcher, source, day, hours):
    records, urls = extract(source, day, fetcher)
    assert len(records) == hours
    assert all(u.startswith("https://www.smard.de/app/chart_data/") for u in urls)
    validate(source, day, records_to_table(source, records))


@pytest.mark.parametrize(("day", "hours"), [(NORMAL, 24), (SPRING, 23), (AUTUMN, 25)])
def test_open_meteo_rows_per_day(fetcher, day, hours):
    records, urls = extract("open_meteo", day, fetcher)
    assert urls and "open-meteo.com" in urls[0]
    assert len(records) == hours * len(WEATHER_LOCATIONS)
    assert {r.location for r in records} == {loc.name for loc in WEATHER_LOCATIONS}
    assert isinstance(records[0], WeatherRecord)
    validate("open_meteo", day, records_to_table("open_meteo", records))


def test_timestamps_are_utc_with_local_time_kept(fetcher):
    records, _ = extract("smard_prices", NORMAL, fetcher)
    first = records[0]
    assert isinstance(first, SmardPriceRecord)
    # German midnight in summer time (UTC+2) is 22:00 UTC the day before.
    assert first.timestamp_utc == datetime(2024, 4, 2, 22, tzinfo=UTC)
    assert first.timestamp_local == "2024-04-03T00:00:00+02:00"


def test_autumn_clock_change_repeats_local_hour_with_distinct_utc(fetcher):
    records, _ = extract("smard_load", AUTUMN, fetcher)
    locals_ = [r.timestamp_local for r in records]
    assert "2024-10-27T02:00:00+02:00" in locals_ and "2024-10-27T02:00:00+01:00" in locals_
    assert len({r.timestamp_utc for r in records}) == 25


def test_generation_has_every_source_and_plausible_values(fetcher):
    records, _ = extract("smard_generation", NORMAL, fetcher)
    r = records[12]
    assert isinstance(r, SmardGenerationRecord)
    for name in SMARD_GENERATION_FILTERS:
        if name == "nuclear":  # Germany's last reactors closed on 15 April 2023: no value
            assert r.nuclear is None
            continue
        assert getattr(r, name) is not None and getattr(r, name) >= 0, name
    assert r.solar > 0  # midday in April


def test_prices_contain_known_negative_hours(fetcher):
    records, _ = extract("smard_prices", date(2024, 4, 7), fetcher)
    assert sum(r.price_eur_mwh < 0 for r in records) > 0


def test_weekly_files_are_fetched_once_per_run(fetcher):
    before = fetcher.calls
    extract("smard_prices", date(2024, 4, 4), fetcher)
    extract("smard_prices", date(2024, 4, 5), fetcher)
    assert fetcher.calls == before  # cached from earlier tests or the first call above


def test_open_meteo_uses_archive_for_old_days_and_forecast_for_recent():
    url, params = request_for(date(2024, 3, 31), today=date(2024, 6, 1))
    assert "archive-api" in url and params["start_date"] == "2024-02-29"
    url, params = request_for(date(2024, 5, 30), today=date(2024, 6, 1))
    assert "api.open-meteo.com/v1/forecast" in url
    assert (params["start_date"], params["end_date"]) == ("2024-05-25", "2024-05-31")
    # Every recent day maps to the same request, so a run fetches it once.
    assert request_for(date(2024, 5, 27), today=date(2024, 6, 1)) == (url, params)


def test_unknown_source_is_rejected():
    with pytest.raises(ValueError, match="unknown source"):
        extract("entsoe", NORMAL)
