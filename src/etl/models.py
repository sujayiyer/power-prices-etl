"""Pydantic records per source, and the matching Arrow schemas for the Parquet files.

The Arrow schemas are the explicit raw-table schemas: landing writes them, and both loaders
refuse a file whose schema differs.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pyarrow as pa
from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator

from etl.config import OPEN_METEO_HOURLY, SMARD_GENERATION_FILTERS


class HourlyRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp_utc: AwareDatetime
    timestamp_local: str  # ISO 8601 with UTC offset, e.g. 2024-03-31T03:00:00+02:00

    @field_validator("timestamp_utc")
    @classmethod
    def _to_utc(cls, v: datetime) -> datetime:
        return v.astimezone(UTC)


class SmardGenerationRecord(HourlyRecord):
    lignite: float | None
    nuclear: float | None
    wind_offshore: float | None
    hydro: float | None
    other_conventional: float | None
    other_renewables: float | None
    biomass: float | None
    wind_onshore: float | None
    solar: float | None
    hard_coal: float | None
    pumped_storage: float | None
    gas: float | None


class SmardPriceRecord(HourlyRecord):
    price_eur_mwh: float | None


class SmardLoadRecord(HourlyRecord):
    load_mwh: float | None


class WeatherRecord(HourlyRecord):
    location: str
    latitude: float
    longitude: float
    temperature_2m_c: float | None
    wind_speed_100m_ms: float | None
    shortwave_radiation_wm2: float | None
    sunshine_duration_s: float | None


Record = SmardGenerationRecord | SmardPriceRecord | SmardLoadRecord | WeatherRecord

_TS = [
    pa.field("timestamp_utc", pa.timestamp("us", tz="UTC"), nullable=False),
    pa.field("timestamp_local", pa.string(), nullable=False),
]

ARROW_SCHEMAS: dict[str, pa.Schema] = {
    "smard_generation": pa.schema(
        _TS + [pa.field(name, pa.float64()) for name in SMARD_GENERATION_FILTERS]
    ),
    "smard_prices": pa.schema([*_TS, pa.field("price_eur_mwh", pa.float64())]),
    "smard_load": pa.schema([*_TS, pa.field("load_mwh", pa.float64())]),
    "open_meteo": pa.schema(
        [
            pa.field("location", pa.string(), nullable=False),
            pa.field("latitude", pa.float64(), nullable=False),
            pa.field("longitude", pa.float64(), nullable=False),
            *_TS,
            *[pa.field(col, pa.float64()) for col in OPEN_METEO_HOURLY.values()],
        ]
    ),
}

# Sort order inside a partition file, so files are byte-for-byte reproducible.
SORT_KEYS: dict[str, list[str]] = {
    "smard_generation": ["timestamp_utc"],
    "smard_prices": ["timestamp_utc"],
    "smard_load": ["timestamp_utc"],
    "open_meteo": ["location", "timestamp_utc"],
}


def records_to_table(source: str, records: list[Record]) -> pa.Table:
    schema = ARROW_SCHEMAS[source]
    rows = [r.model_dump() for r in records]
    rows.sort(key=lambda r: tuple(r[k] for k in SORT_KEYS[source]))
    columns = {f.name: [row[f.name] for row in rows] for f in schema}
    return pa.Table.from_pydict(columns, schema=schema)
