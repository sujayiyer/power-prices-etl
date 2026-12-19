# German Power Market ETL

**How much do wind and solar lower German electricity prices, and when do prices go negative?**

[![ci](https://github.com/sujayiyer/power-prices-etl/actions/workflows/ci.yml/badge.svg)](https://github.com/sujayiyer/power-prices-etl/actions/workflows/ci.yml)
[![pipeline](https://github.com/sujayiyer/power-prices-etl/actions/workflows/pipeline.yml/badge.svg)](https://github.com/sujayiyer/power-prices-etl/actions/workflows/pipeline.yml)
[![docs](https://github.com/sujayiyer/power-prices-etl/actions/workflows/docs.yml/badge.svg)](https://github.com/sujayiyer/power-prices-etl/actions/workflows/docs.yml)

**[Report](https://sujayiyer.github.io/power-prices-etl/report/)** · **[dbt docs](https://sujayiyer.github.io/power-prices-etl/)** · **[Pipeline runs](https://github.com/sujayiyer/power-prices-etl/actions/workflows/pipeline.yml)**

**Stack:** Python · SQL · dbt · BigQuery · DuckDB · Parquet · pandera · GitHub Actions

![Average price by renewable share](docs/price_vs_renewables.png)

## Findings

Hourly data from 2023 to 2026 (34,752 hours, DE-LU day-ahead market):

- **Renewables cut prices.** With at least 60% renewables, prices averaged **58 EUR/MWh**; below 30%, **170 EUR/MWh**.
- **Negative prices are rising:** 301 hours (2023) → 457 (2024) → 573 (2025).
- **They come at solar noon:** most fall between 12:00 and 14:00.

## How it works

![Architecture](docs/architecture.png)

| Step | What happens |
| --- | --- |
| Extract | Pull SMARD and Open-Meteo APIs daily, with retries and UTC timestamps |
| Validate | pandera checks on types, ranges and 24 rows per day |
| Land | Parquet files and manifests in `data/raw/`, committed to git |
| Load | Full reload into BigQuery or DuckDB, with row counts checked |
| Transform | dbt: staging → intermediate → star schema → reports |
| Orchestrate | GitHub Actions daily at 06:17 UTC, plus on-demand backfill |

## Data model

| Table | Grain |
| --- | --- |
| `fct_power_hourly` | One hour: price, load, generation, renewable share, weather |
| `fct_generation_by_source` | One hour × one energy source |
| `dim_date` · `dim_hour` · `dim_energy_source` | Calendar and holidays · peak hours · fuel type |
| `rpt_negative_price_hours` · `rpt_daily_summary` | Dashboard reports |

## Run it

Run these in order:

```bash
make load
```

```bash
make dbt-build
```

```bash
make report
```

They load the data into DuckDB, build and test every model, and write the HTML report. BigQuery is optional; the daily pipeline turns it on once `GCP_PROJECT`, `GCP_SERVICE_ACCOUNT` and `GCP_WORKLOAD_IDENTITY_PROVIDER` are set as repository variables.

## Quality and design

- **Tested at three stages:** landing (pandera), after load (row counts) and in dbt (keys, relationships, contracts, freshness).
- **CI** runs lint, pytest and every dbt model on DuckDB, with no cloud access.
- **Idempotent:** re-running any day gives the same files and tables.
- **Keyless:** Workload Identity Federation, no stored credentials.
- **Free to run:** BigQuery sandbox, public GitHub Actions and free APIs.

## Credits

Data: [SMARD.de](https://www.smard.de) (Bundesnetzagentur, CC BY 4.0) and [Open-Meteo](https://open-meteo.com) (CC BY 4.0).
