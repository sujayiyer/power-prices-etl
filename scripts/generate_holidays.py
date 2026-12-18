"""Write dbt/seeds/de_public_holidays.csv: German nationwide public holidays.

Run once (or when extending the year range): uv run python scripts/generate_holidays.py
Uses the `holidays` package (dev dependency) without a state, so only holidays observed in
every German state are included (plus Reformation Day 2017, which was nationwide).
"""

from __future__ import annotations

import csv
from pathlib import Path

import holidays

OUT = Path(__file__).resolve().parents[1] / "dbt" / "seeds" / "de_public_holidays.csv"
YEARS = range(2015, 2031)


def main() -> None:
    de = holidays.Germany(years=YEARS, language="en_US")
    rows = sorted(de.items())
    with OUT.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["holiday_date", "holiday_name"])
        for day, name in rows:
            w.writerow([day.isoformat(), name])
    print(f"wrote {len(rows)} holidays to {OUT}")


if __name__ == "__main__":
    main()
