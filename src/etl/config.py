"""Static configuration: paths, time zone, source definitions."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = Path(os.environ.get("ETL_RAW_DIR", REPO_ROOT / "data" / "raw"))
DUCKDB_PATH = Path(os.environ.get("ETL_DUCKDB_PATH", REPO_ROOT / "data" / "warehouse.duckdb"))

# Partitions are German calendar days: a day has 24 hours, 23 or 25 on clock-change days.
LOCAL_TZ = ZoneInfo("Europe/Berlin")

SOURCES = ("smard_generation", "smard_prices", "smard_load", "open_meteo")

# SMARD chart_data filter ids -> column name. Values are MWh per hour at hourly resolution.
SMARD_BASE_URL = "https://www.smard.de/app/chart_data"
SMARD_GENERATION_FILTERS: dict[str, int] = {
    "lignite": 1223,
    "nuclear": 1224,
    "wind_offshore": 1225,
    "hydro": 1226,
    "other_conventional": 1227,
    "other_renewables": 1228,
    "biomass": 4066,
    "wind_onshore": 4067,
    "solar": 4068,
    "hard_coal": 4069,
    "pumped_storage": 4070,
    "gas": 4071,
}
SMARD_LOAD_FILTER = 410  # Stromverbrauch: Gesamt (Netzlast)
SMARD_PRICE_FILTER = 4169  # Marktpreis: Deutschland/Luxemburg, day-ahead
SMARD_REGION = "DE"
SMARD_PRICE_REGION = "DE-LU"


@dataclass(frozen=True)
class Location:
    name: str
    latitude: float
    longitude: float


# Five locations spread across Germany: windy north, central, sunny south.
WEATHER_LOCATIONS: tuple[Location, ...] = (
    Location("hamburg", 53.55, 9.99),
    Location("berlin", 52.52, 13.41),
    Location("cologne", 50.94, 6.96),
    Location("frankfurt", 50.11, 8.68),
    Location("munich", 48.14, 11.58),
)
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# The archive (ERA5) lags by about 5 days; more recent days come from the forecast API.
OPEN_METEO_ARCHIVE_LAG_DAYS = 7
OPEN_METEO_HOURLY = {
    "temperature_2m": "temperature_2m_c",
    "wind_speed_100m": "wind_speed_100m_ms",
    "shortwave_radiation": "shortwave_radiation_wm2",
    "sunshine_duration": "sunshine_duration_s",
}

# Landing source -> raw warehouse table (schema/dataset "raw").
RAW_TABLES: dict[str, str] = {
    "smard_generation": "smard_generation",
    "smard_prices": "smard_prices",
    "smard_load": "smard_load",
    "open_meteo": "weather_hourly",
}
RAW_SCHEMA = "raw"
AUDIT_TABLE = "load_audit"
