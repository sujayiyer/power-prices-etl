"""Landing checks (pandera). Any failure raises, so bad data never reaches the warehouse."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pandera.pandas as pa
import pyarrow as pa_arrow

from etl.config import OPEN_METEO_HOURLY, SMARD_GENERATION_FILTERS, WEATHER_LOCATIONS
from etl.timeutils import expected_hours, local_day_bounds_utc

TS_DTYPE = pd.DatetimeTZDtype(unit="us", tz="UTC")
PRICE_MIN, PRICE_MAX = -500.0, 4000.0


def _ts_columns() -> dict[str, pa.Column]:
    return {
        "timestamp_utc": pa.Column(TS_DTYPE, nullable=False),
        "timestamp_local": pa.Column(str, nullable=False),
    }


def _value(*checks: pa.Check) -> pa.Column:
    return pa.Column(float, checks=list(checks), nullable=True)


COLUMNS: dict[str, dict[str, pa.Column]] = {
    "smard_generation": {
        **_ts_columns(),
        **{name: _value(pa.Check.ge(0)) for name in SMARD_GENERATION_FILTERS},
    },
    "smard_prices": {
        **_ts_columns(),
        "price_eur_mwh": _value(pa.Check.in_range(PRICE_MIN, PRICE_MAX)),
    },
    "smard_load": {**_ts_columns(), "load_mwh": _value(pa.Check.ge(0))},
    "open_meteo": {
        "location": pa.Column(str, pa.Check.isin([loc.name for loc in WEATHER_LOCATIONS])),
        "latitude": pa.Column(float, pa.Check.in_range(-90, 90)),
        "longitude": pa.Column(float, pa.Check.in_range(-180, 180)),
        **_ts_columns(),
        "temperature_2m_c": _value(pa.Check.in_range(-60, 60)),
        "wind_speed_100m_ms": _value(pa.Check.in_range(0, 120)),
        "shortwave_radiation_wm2": _value(pa.Check.in_range(0, 1500)),
        "sunshine_duration_s": _value(pa.Check.in_range(0, 3600)),
    },
}
assert set(COLUMNS["open_meteo"]) >= set(OPEN_METEO_HOURLY.values())

UNIQUE: dict[str, list[str]] = {
    "smard_generation": ["timestamp_utc"],
    "smard_prices": ["timestamp_utc"],
    "smard_load": ["timestamp_utc"],
    "open_meteo": ["location", "timestamp_utc"],
}


def expected_rows(source: str, day: date) -> int:
    per_series = len(WEATHER_LOCATIONS) if source == "open_meteo" else 1
    return expected_hours(day) * per_series


def schema_for(source: str, day: date) -> pa.DataFrameSchema:
    start, end = local_day_bounds_utc(day)
    n = expected_rows(source, day)
    return pa.DataFrameSchema(
        COLUMNS[source],
        strict=True,
        unique=UNIQUE[source],
        checks=[
            pa.Check(lambda df, n=n: len(df) == n, error=f"row count must be {n} for {day}"),
            pa.Check(
                lambda df: (df["timestamp_utc"] >= start) & (df["timestamp_utc"] < end),
                error=f"timestamp outside German day {day}",
            ),
        ],
        name=f"{source}:{day}",
    )


def validate(source: str, day: date, table: pa_arrow.Table) -> pd.DataFrame:
    """Validate one day's partition; raises pandera.errors.SchemaErrors listing every failure."""
    df = table.to_pandas()
    return schema_for(source, day).validate(df, lazy=True)
