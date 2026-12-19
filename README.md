# de-power-market-etl

**A daily batch pipeline that measures how much wind and solar lower German power prices, and when prices go negative.**
It pulls SMARD and Open-Meteo data, lands it as Parquet, loads it into BigQuery, models it with dbt into a star schema, tests it and serves a dashboard.

[![ci](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
[![pipeline](../../actions/workflows/pipeline.yml/badge.svg)](../../actions/workflows/pipeline.yml)
[![docs](../../actions/workflows/docs.yml/badge.svg)](../../actions/workflows/docs.yml)

**Live links:** Looker Studio dashboard: _add the public view link after you create it (see [Dashboard](#dashboard))_ ·
[dbt docs and lineage](https://sujayiyer.github.io/power-prices-etl/) ·
[static findings report](https://sujayiyer.github.io/power-prices-etl/report/) ·
[pipeline run history](../../actions/workflows/pipeline.yml)

<!-- Dashboard screenshot: save it as docs/dashboard.png and uncomment.
![Dashboard](docs/dashboard.png) -->

## 1. Business question and key findings

**How much do wind and solar lower German day-ahead power prices, and when do prices go negative?**

Hourly data, 2023-01-01 to 2026-12-18 (34,752 market hours; DE-LU day-ahead prices).

<!-- FINDINGS:START -->
1. **Renewables push prices down.** Hours with a renewable share of 60% or more averaged **57.6 EUR/MWh**; hours under 30% averaged **169.6 EUR/MWh**, about three times as much. Across all hours, each extra percentage point of renewable share goes with about **2.35 EUR/MWh** lower prices (simple linear fit, not a causal estimate).
2. **Negative prices are growing.** Negative-price hours per year: **301 (2023), 457 (2024), 573 (2025), 462 (2026 to 18 Dec)**.
3. **They happen at solar noon.** The most common negative-price hours are 13:00, 14:00 and 12:00 German time, and 13:00 is the cheapest hour of the day on average in 2026 (69.8 EUR/MWh), the midday solar dip.
<!-- FINDINGS:END -->

## 2. Architecture

![Architecture](docs/architecture.png)

```
SMARD + Open-Meteo -> Python extract + pandera checks -> data/raw Parquet + manifests (committed, source of truth)
  -> BigQuery sandbox (load jobs, full reload, keyless auth)  -> dbt (staging -> intermediate -> marts) -> Looker Studio
  -> DuckDB (CI and local)                                    -> same dbt models + tests            -> dbt docs on GitHub Pages
```

The raw Parquet files in `data/raw/` are the single source of truth. Every run rebuilds the warehouse from them, so if the BigQuery sandbox deletes or changes a table, one run puts everything back.

| Step | Code | What it does |
| --- | --- | --- |
| Extract | `src/etl/sources/smard.py`, `open_meteo.py` | `extract(source, date)` returns pydantic records for one German day. Retries with backoff on 5xx, 429 and timeouts; any other 4xx fails the run. Timestamps are converted to UTC and the local time is kept. |
| Validate | `src/etl/checks.py` | pandera: types, non-null timestamps, generation ≥ 0, price between −500 and 4,000 EUR/MWh, exactly 24 rows per day (23 or 25 on clock-change days). |
| Land | `src/etl/landing.py` | `data/raw/<source>/date=YYYY-MM-DD/part.parquet` plus `_manifest.json` (row count, extract time, source URLs, sha256). Files are byte-for-byte reproducible, so a re-run changes nothing. |
| Load | `src/etl/load_bigquery.py`, `load_duckdb.py` | Full reload of each raw table from all partitions, adding the lineage columns `_source_file`, `_extracted_at` and `_loaded_at`. Writes a `raw.load_audit` row per table and fails if warehouse counts differ from the manifests. |
| Transform | `dbt/` | Staging → intermediate → marts (star schema) → reports; dbt tests and contracts. |
| Orchestrate | `.github/workflows/pipeline.yml` | Daily 06:17 UTC; `workflow_dispatch` with `start_date`/`end_date` backfills a range. |

## 3. Data model

Star schema at hourly grain. German local time drives the calendar keys: the hour 00:00–01:00 on 1 April belongs to 1 April.

```mermaid
erDiagram
    dim_date ||--o{ fct_power_hourly : date_key
    dim_hour ||--o{ fct_power_hourly : hour_of_day
    dim_date ||--o{ fct_generation_by_source : date_key
    dim_hour ||--o{ fct_generation_by_source : hour_of_day
    dim_energy_source ||--o{ fct_generation_by_source : energy_source
    fct_power_hourly ||--o{ fct_generation_by_source : hour_utc
    fct_power_hourly ||--o{ rpt_negative_price_hours : "price < 0"
    fct_power_hourly ||--o{ rpt_daily_summary : "per day"

    fct_power_hourly {
        timestamp hour_utc PK
        date date_key FK
        int hour_of_day FK
        float price_eur_mwh
        float load_mwh
        float wind_onshore_mwh
        float solar_mwh
        float renewable_share
        float avg_wind_speed_100m_ms
    }
    fct_generation_by_source {
        string hour_source_key PK
        timestamp hour_utc FK
        string energy_source FK
        float generation_mwh
        float share_of_generation
    }
    dim_date {
        date date_day PK
        int iso_week
        string day_name
        bool is_public_holiday
    }
    dim_hour {
        int hour_of_day PK
        bool is_peak_hour
    }
    dim_energy_source {
        string energy_source PK
        bool is_renewable
        string fuel_group
    }
```

| Layer | Model | Grain / purpose |
| --- | --- | --- |
| Staging | `stg_smard__generation` | Hour × energy source (unpivoted), MWh |
| Staging | `stg_smard__prices`, `stg_smard__load` | Hour |
| Staging | `stg_open_meteo__weather` | Hour × location |
| Intermediate | `int_generation_hourly_wide` | Hour; a column per source, totals, renewable share |
| Intermediate | `int_weather_hourly_de` | Hour; mean of the five locations |
| Mart | `fct_power_hourly` | **One hour**: price, load, generation by source, renewable share, weather |
| Mart | `fct_generation_by_source` | **Hour × source**, for stacked charts |
| Mart | `dim_date`, `dim_hour`, `dim_energy_source` | Calendar with German public holidays (seed), hours with peak flag, sources |
| Report | `rpt_negative_price_hours` | Every hour with a price below 0 |
| Report | `rpt_daily_summary` | One row per day |

All models are full tables (`CREATE TABLE AS SELECT`). Engine differences (date spine, ISO weeks, safe divide) live in `dbt/macros/cross_db.sql` with BigQuery and DuckDB versions.

## 4. Quick start

### DuckDB in Codespaces (3 commands)

Open the repo in a Codespace; the dev container installs Python 3.12, uv and the gcloud CLI, then runs `make setup`.

```bash
make load
```

```bash
make dbt-build
```

```bash
make report
```

This loads the committed Parquet history into `data/warehouse.duckdb`, builds and tests every model, and writes `site/report/index.html`. `make help` lists every target. `make backfill START=2023-01-01` re-extracts a range from the APIs and rebuilds locally; `make ci` runs what CI runs.

### BigQuery

BigQuery is optional. Until the three repository variables below exist, the daily pipeline still extracts, validates and commits data, and skips the BigQuery load and dbt build with a notice.

1. Create a Google Cloud project and open BigQuery. With no billing account it runs as the **sandbox**: free, no card.
2. In Codespaces, sign in with your own Google account. Nothing is written to the repo.
   ```bash
   gcloud auth application-default login
   ```
3. Load and build:
   ```bash
   export GCP_PROJECT=your-project-id
   ```
   ```bash
   make load dbt-build TARGET=bigquery
   ```
4. **Keyless sign-in for GitHub Actions** (Workload Identity Federation, no JSON key):
   ```bash
   gcloud iam service-accounts create de-power-etl --project "$GCP_PROJECT"
   ```
   ```bash
   SA="de-power-etl@$GCP_PROJECT.iam.gserviceaccount.com"
   for role in roles/bigquery.dataEditor roles/bigquery.jobUser; do
     gcloud projects add-iam-policy-binding "$GCP_PROJECT" --member "serviceAccount:$SA" --role "$role"
   done
   ```
   ```bash
   gcloud iam workload-identity-pools create github --project "$GCP_PROJECT" --location global
   ```
   ```bash
   gcloud iam workload-identity-pools providers create-oidc github-repo --project "$GCP_PROJECT" \
     --location global --workload-identity-pool github \
     --issuer-uri "https://token.actions.githubusercontent.com" \
     --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
     --attribute-condition "assertion.repository == 'sujayiyer/power-prices-etl' && assertion.ref == 'refs/heads/main'"
   ```
   ```bash
   POOL=$(gcloud iam workload-identity-pools describe github --project "$GCP_PROJECT" --location global --format 'value(name)')
   gcloud iam service-accounts add-iam-policy-binding "$SA" --project "$GCP_PROJECT" \
     --role roles/iam.workloadIdentityUser --member "principalSet://iam.googleapis.com/$POOL/attribute.repository/sujayiyer/power-prices-etl"
   ```
   Then add these as repository **variables** (Settings → Secrets and variables → Actions → Variables). They are identifiers, not secrets: `GCP_PROJECT`, `GCP_SERVICE_ACCOUNT` (the `$SA` email), `GCP_WORKLOAD_IDENTITY_PROVIDER` (`$POOL/providers/github-repo`) and, optionally, `BQ_LOCATION` (default `EU`).
   `roles/bigquery.dataEditor` can be narrowed to the `raw`, `staging`, `intermediate`, `marts`, `reports` and `seeds` datasets once they exist.
5. Enable GitHub Pages with source **GitHub Actions** for the docs site.

## 5. Data quality

Any error-level failure stops the run before bad data reaches the marts.

| Where | Check | Level |
| --- | --- | --- |
| Landing (pandera) | Types, non-null timestamps, generation ≥ 0, price −500…4,000 EUR/MWh, weather ranges | Error |
| Landing | 24 rows per source per day (23 or 25 on clock-change days; × 5 locations for weather) | Error |
| Load | Explicit Arrow schema per table: a changed column type fails the load | Error |
| After load | Warehouse row counts match the manifests | Error |
| dbt staging | `unique` + `not_null` on each hour key | Error |
| dbt marts | `relationships` from both facts to every dimension | Error |
| dbt marts | Price range; generation ≥ 0 | Error |
| dbt marts | Renewable share between 0 and 1; total generation within 20% of load | Warn |
| dbt sources | Freshness: newest hour not older than 36 hours | Warn |
| dbt marts | `fct_power_hourly` has 24 ± 1 rows per day (`dbt-expectations`) | Warn |
| Contracts | `contract: enforced` on `fct_power_hourly`, `fct_generation_by_source` and both reports | Error |

The generation-vs-load check warns often by design: SMARD generation is net generation inside Germany, and the gap to grid load is mostly cross-border trade. Code tests (`pytest`) replay **recorded API responses** in `tests/fixtures/api`: 23/25-row clock-change days, UTC conversion, retries on 5xx/429 and none on other 4xx, idempotent landing (same bytes and hash twice), schema-drift refusal, and a scan for credential-looking strings. CI builds and tests every dbt model on a 14-day fixture dataset built from those recordings. Every run uploads `run_results.json` as an artifact and writes a summary to the job page.

## 6. Design decisions

- **Full reloads, not incremental.** The data is a few MB, the sandbox allows no DML (`INSERT`, `MERGE`), and a full reload is correct by construction. Load jobs with `WRITE_TRUNCATE` are free.
- **No date partitioning in the sandbox.** Sandbox partitions expire 60 days after their partition date, so history would vanish at once. Tables are clustered by `timestamp_utc` instead, and each raw table is dropped and reloaded every run, which also restarts its 60-day table expiry (dbt's `CREATE OR REPLACE` does the same for models).
- **Parquet in git as the source of truth.** Rebuilding the warehouse is one command, and the daily data commit keeps GitHub from switching off the schedule in a quiet repo. Unchanged days produce identical bytes, so commits carry only real changes.
- **German calendar days as partitions.** The business works in local time; UTC is the join key (`hour_utc`), and local time is kept for keys and display.
- **SMARD revises recent values,** so each run re-extracts the last 3 complete days.
- **Keyless auth everywhere.** Workload Identity Federation in Actions, limited to this repo's `main` branch; your own Google login in Codespaces. `profiles.yml` holds only names.
- **DuckDB for CI.** Pull requests never touch the cloud; the same models run on both engines via dispatch macros and target-specific contract types.

## 7. Limitations and what I'd improve

- Open-Meteo's archive (ERA5) lags about five days, so the last few days come from the forecast API and are not re-fetched from the archive once they are older than 3 days. Radiation and sunshine are averages over the *preceding* hour, while SMARD stamps the start of the hour; the marts do not shift them.
- Weather is a simple mean of five cities, not a capacity-weighted wind/solar index.
- Generation is net and Germany only; prices are for the DE-LU zone. No cross-border flows (ENTSO-E is a stretch goal).
- Since October 2025 the day-ahead market clears in 15-minute products; the pipeline uses SMARD's hourly series.
- Open-Meteo's free tier is rate-limited per IP; a 429 is retried with backoff (instead of failing at once like other 4xx errors).
- `raw.load_audit` lives in the sandbox too, so rows older than 60 days expire.
- Four years of committed Parquet plus manifests take about 80 MB (5,792 small partitions), above the spec's 50 MB estimate; per-file Parquet overhead dominates. Monthly files or a release asset would shrink it.
- Stretch goals: Snowflake as a second target (a `snowflake` profile with browser SSO is already in `profiles.yml`), incremental `MERGE` models on a billed warehouse, Dagster/Prefect for comparison.

## Dashboard

Build a one-page Looker Studio report on the BigQuery marts (never raw or staging) and share it as "anyone with the link can view". It uses your Google login as the data credential, so no key is stored.

| Chart | Built from | Shows |
| --- | --- | --- |
| Price vs renewable share | `marts.fct_power_hourly` | Scatter: higher share, lower price |
| Generation mix over time | `marts.fct_generation_by_source` + `dim_energy_source` | Stacked area by fuel group, daily |
| Negative-price hours per month | `reports.rpt_negative_price_hours` | Bars by `month_start_date`, year on year |
| Average price by hour of day | `marts.fct_power_hourly` + `dim_hour` | Midday solar dip |
| Daily summary table | `reports.rpt_daily_summary` | Latest 14 days |
| Data freshness | `raw.load_audit` | Last successful load time |

If the sandbox is unavailable, the static report on GitHub Pages (built by `docs.yml` from DuckDB) shows the same findings.

## Repository layout

```
.devcontainer/           Python 3.12, uv, gcloud CLI
.github/workflows/       ci.yml (DuckDB), pipeline.yml (daily + backfill to BigQuery), docs.yml (Pages)
src/etl/                 sources/, models.py, checks.py, landing.py, load_bigquery.py, load_duckdb.py, cli.py
data/raw/                Parquet by source and date + manifests (committed)
dbt/                     models/{staging,intermediate,marts,reports}, macros/, seeds/de_public_holidays.csv
tests/                   pytest; fixtures/api (recorded responses), fixtures/raw (14-day CI dataset)
scripts/                 fixture recording, holiday seed generation, job summary
```

## 8. Data credits

- Electricity market data: **Bundesnetzagentur | SMARD.de**, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Weather data: **[Open-Meteo.com](https://open-meteo.com/)** (ERA5 reanalysis and forecast models), licensed CC BY 4.0.
