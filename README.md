# de-power-market-etl

**How much do wind and solar lower German power prices, and when do prices go negative?**
This repo answers that with a daily batch pipeline: SMARD and Open-Meteo data → Parquet → BigQuery or DuckDB → dbt star schema → dashboard.

[![ci](https://github.com/sujayiyer/power-prices-etl/actions/workflows/ci.yml/badge.svg)](https://github.com/sujayiyer/power-prices-etl/actions/workflows/ci.yml)
[![pipeline](https://github.com/sujayiyer/power-prices-etl/actions/workflows/pipeline.yml/badge.svg)](https://github.com/sujayiyer/power-prices-etl/actions/workflows/pipeline.yml)
[![docs](https://github.com/sujayiyer/power-prices-etl/actions/workflows/docs.yml/badge.svg)](https://github.com/sujayiyer/power-prices-etl/actions/workflows/docs.yml)

**[Findings report](https://sujayiyer.github.io/power-prices-etl/report/)** · **[dbt docs and lineage](https://sujayiyer.github.io/power-prices-etl/)** · **[Pipeline runs](https://github.com/sujayiyer/power-prices-etl/actions/workflows/pipeline.yml)**

![Average day-ahead price by renewable share](docs/price_vs_renewables.png)

## Key findings

Hourly data from 1 January 2023 to 18 December 2026: 34,752 market hours in the DE-LU bidding zone.

1. **Renewables push prices down.** Hours with at least 60% renewable generation averaged **57.6 EUR/MWh**; hours under 30% averaged **169.6 EUR/MWh**, about three times as much. Each extra percentage point of renewable share goes with about **2.35 EUR/MWh** lower prices (a linear fit, not a causal estimate).
2. **Negative prices are becoming more common.** Hours below zero per year: **301** (2023), **457** (2024), **573** (2025), **462** (2026, to 18 December).
3. **They come at solar noon.** Most negative hours fall between 12:00 and 14:00 German time, and 13:00 is the cheapest hour of the day on average.

## Architecture

![Architecture](docs/architecture.png)

- **Extract:** one function per source, `extract(source, date)`. It uses httpx with retries and returns pydantic records with UTC timestamps; the local time is kept in its own column. Each run re-extracts the last 3 days, because SMARD revises recent values.
- **Land:** `data/raw/<source>/date=YYYY-MM-DD/part.parquet` plus a manifest (row count, extract time, source URLs, hash). The files are committed and are the source of truth.
- **Load:** a full reload of each raw table: `WRITE_TRUNCATE` load jobs on BigQuery, or the DuckDB equivalent. Each row gets lineage columns, and warehouse row counts are checked against the manifests.
- **Transform:** dbt staging → intermediate → marts → reports, all as full tables.
- **Orchestrate:** GitHub Actions runs daily at 06:17 UTC; you can also start it by hand with `start_date` and `end_date` to backfill a range.

## Data model

A star schema at hourly grain, keyed on German local date and hour.

```mermaid
erDiagram
    dim_date ||--o{ fct_power_hourly : date_key
    dim_hour ||--o{ fct_power_hourly : hour_of_day
    dim_date ||--o{ fct_generation_by_source : date_key
    dim_hour ||--o{ fct_generation_by_source : hour_of_day
    dim_energy_source ||--o{ fct_generation_by_source : energy_source
```

| Model | Grain | Contents |
| --- | --- | --- |
| `fct_power_hourly` | 1 hour | Price, load, generation by source, renewable share, weather |
| `fct_generation_by_source` | hour × source | Generation and share, for stacked charts |
| `dim_date` | 1 day | ISO week, weekday, German public holidays (seed) |
| `dim_hour` | 1 hour of day | Peak / off-peak |
| `dim_energy_source` | 1 source | Renewable flag, fuel group |
| `rpt_negative_price_hours` | 1 hour | Hours below 0 EUR/MWh, with conditions |
| `rpt_daily_summary` | 1 day | Price range, negative hours, renewable share |

## Quick start

In a Codespace (the dev container installs everything), run these one after another:

```bash
make load
```

```bash
make dbt-build
```

```bash
make report
```

These load the committed data into DuckDB, build and test every model, and write `site/report/index.html`. Run `make help` for every target, and `make backfill START=2023-01-01` to re-extract a date range from the APIs.

**BigQuery is optional.** Without it, the daily pipeline still extracts, validates and commits data. To turn it on:

1. Create a Google Cloud project; with no billing account it runs as the free BigQuery sandbox.
2. Create a service account with BigQuery Data Editor and BigQuery Job User, plus a Workload Identity pool and GitHub provider limited to this repo's `main` branch ([Google's guide](https://github.com/google-github-actions/auth)).
3. Add these repository variables (they are identifiers, not secrets): `GCP_PROJECT`, `GCP_SERVICE_ACCOUNT` and `GCP_WORKLOAD_IDENTITY_PROVIDER`.

There is no JSON key anywhere. Locally, sign in with your own Google account instead:

```bash
gcloud auth application-default login
```

## Data quality

Checks run at three points, and any error-level failure stops the run before bad data reaches the marts.

| Where | Check | Level |
| --- | --- | --- |
| Landing (pandera) | Types, non-null timestamps, generation ≥ 0, price −500 to 4,000 EUR/MWh | Error |
| Landing | 24 rows per day (23 or 25 on clock-change days) | Error |
| After load | Warehouse row counts match the manifests; schema changes are refused | Error |
| dbt | `unique` + `not_null` on keys, `relationships` from facts to dimensions, contracts on facts and reports | Error |
| dbt | Renewable share 0–1, generation within 20% of load, 24 ± 1 rows per day, freshness under 36 h | Warn |

pytest replays recorded API responses: clock-change days, retries, idempotent landing (same bytes twice) and a scan for anything that looks like a credential. CI runs every dbt model and test on a 14-day fixture dataset in DuckDB, with no cloud access.

## Design decisions

- **Full reloads, not incremental.** The data is a few MB, and the BigQuery sandbox allows no `INSERT` or `MERGE`.
- **No partitioning.** Sandbox partitions expire 60 days after their date, so tables are clustered by timestamp instead and rebuilt daily.
- **Parquet in git.** One command rebuilds the warehouse, and the daily data commit keeps the scheduled workflow active.
- **Keyless authentication.** Workload Identity Federation in GitHub Actions; your own Google login locally.
- **DuckDB for CI.** The same dbt models run on both engines, with macros for the SQL that differs.

## Limitations

- The last few days of weather come from Open-Meteo's forecast API, because the archive lags about five days.
- Weather is the mean of five cities, not weighted by where wind and solar capacity sits.
- Data covers Germany only; cross-border flows (for example from ENTSO-E) are a next step.
- Since October 2025 the day-ahead market trades 15-minute products; this pipeline uses SMARD's hourly series.
- About 80 MB of small Parquet files; monthly files would shrink that.

## Data credits

Market data: **Bundesnetzagentur | SMARD.de**, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Weather: **[Open-Meteo.com](https://open-meteo.com/)**, CC BY 4.0.
