"""Build tests/fixtures/raw (Parquet + manifests) from the recorded API responses.

The 14-day CI dataset goes through exactly the same extract -> validate -> land path as
production, only with replayed HTTP responses.
"""

from __future__ import annotations

import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

from etl import landing
from etl.config import SOURCES
from etl.replay import replay_fetcher
from etl.sources import extract

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixture_days import CI_DAYS

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "tests" / "fixtures" / "api"
RAW_DIR = ROOT / "tests" / "fixtures" / "raw"
FIXED_NOW = datetime(2024, 4, 8, 6, 17, tzinfo=UTC)


def main() -> None:
    shutil.rmtree(RAW_DIR, ignore_errors=True)
    fetcher = replay_fetcher(API_DIR)
    for source in SOURCES:
        for day in CI_DAYS:
            records, urls = extract(source, day, fetcher)
            landing.land(source, day, records, urls, RAW_DIR, now=FIXED_NOW)
    print(f"wrote {sum(1 for _ in RAW_DIR.rglob('part.parquet'))} partitions to {RAW_DIR}")


if __name__ == "__main__":
    main()
