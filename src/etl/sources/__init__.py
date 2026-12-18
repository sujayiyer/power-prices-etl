"""One entry point per source: extract(source, date) -> validated pydantic records."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from etl.http import Fetcher
from etl.models import Record
from etl.sources.open_meteo import extract_weather
from etl.sources.smard import extract_generation, extract_load, extract_prices

Extractor = Callable[[date, Fetcher], tuple[list, list[str]]]

EXTRACTORS: dict[str, Extractor] = {
    "smard_generation": extract_generation,
    "smard_prices": extract_prices,
    "smard_load": extract_load,
    "open_meteo": extract_weather,
}


def extract(
    source: str, day: date, fetcher: Fetcher | None = None
) -> tuple[list[Record], list[str]]:
    """Records for one German day and the URLs they came from."""
    if source not in EXTRACTORS:
        raise ValueError(f"unknown source {source!r}; expected one of {sorted(EXTRACTORS)}")
    own = fetcher is None
    fetcher = fetcher or Fetcher()
    try:
        return EXTRACTORS[source](day, fetcher)
    finally:
        if own:
            fetcher.close()
