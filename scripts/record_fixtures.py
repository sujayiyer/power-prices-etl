"""Record real SMARD and Open-Meteo responses for the fixture days (needs network).

uv run python scripts/record_fixtures.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from etl.config import SOURCES
from etl.replay import RecordingFetcher
from etl.sources import extract

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_days import ALL_DAYS

API_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "api"


def main() -> None:
    tmp = API_DIR.with_name("api.tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    fetcher = RecordingFetcher(tmp)
    for source in SOURCES:
        for day in ALL_DAYS:
            records, _ = extract(source, day, fetcher)
            print(source, day, len(records))
    shutil.rmtree(API_DIR, ignore_errors=True)
    tmp.rename(API_DIR)
    print(f"recorded {fetcher.calls} responses into {API_DIR}")


if __name__ == "__main__":
    main()
