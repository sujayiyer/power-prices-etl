"""Full reload of the raw tables into a local DuckDB file (CI and local development)."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from etl.config import AUDIT_TABLE, DUCKDB_PATH, RAW_DIR, RAW_SCHEMA, RAW_TABLES
from etl.landing import read_raw_table
from etl.loading import LoadResult, check_counts, new_run_id

log = logging.getLogger(__name__)

AUDIT_DDL = f"""
create table if not exists {RAW_SCHEMA}.{AUDIT_TABLE} (
    run_id varchar not null,
    target varchar not null,
    table_name varchar not null,
    rows_loaded bigint not null,
    manifest_rows bigint not null,
    duration_seconds double not null,
    loaded_at timestamptz not null
)
"""


def load(
    root: Path = RAW_DIR, db_path: Path = DUCKDB_PATH, run_id: str | None = None
) -> list[LoadResult]:
    run_id = run_id or new_run_id()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    results: list[LoadResult] = []
    with duckdb.connect(str(db_path)) as con:
        con.execute("set TimeZone = 'UTC'")
        con.execute(f"create schema if not exists {RAW_SCHEMA}")
        con.execute(AUDIT_DDL)
        for source, table_name in RAW_TABLES.items():
            t0 = time.monotonic()
            loaded_at = datetime.now(UTC)
            incoming, manifest_rows = read_raw_table(source, root, loaded_at)
            con.register("incoming", incoming)
            # Whole-table replace: the DuckDB equivalent of a WRITE_TRUNCATE load job.
            con.execute(
                f"create or replace table {RAW_SCHEMA}.{table_name} as select * from incoming"
            )
            con.unregister("incoming")
            (rows,) = con.execute(f"select count(*) from {RAW_SCHEMA}.{table_name}").fetchone()
            result = LoadResult(
                run_id,
                "duckdb",
                table_name,
                rows,
                manifest_rows,
                round(time.monotonic() - t0, 3),
                loaded_at,
            )
            con.execute(
                f"insert into {RAW_SCHEMA}.{AUDIT_TABLE} values (?, ?, ?, ?, ?, ?, ?)",
                list(result.as_row().values()),
            )
            log.info("loaded %s.%s: %s rows", RAW_SCHEMA, table_name, rows)
            results.append(result)
    check_counts(results)
    return results
