"""Full reload of the raw tables into BigQuery with load jobs (sandbox-safe: no DML).

Each table is dropped and reloaded with WRITE_TRUNCATE from one Parquet upload, so its
60-day sandbox expiry restarts every run. Tables are clustered by timestamp, not partitioned:
sandbox partitions older than 60 days would expire at once.

Credentials: Application Default Credentials only (gcloud login in Codespaces, Workload
Identity Federation in GitHub Actions). No key files.
"""

from __future__ import annotations

import io
import logging
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from etl.config import AUDIT_TABLE, RAW_DIR, RAW_SCHEMA, RAW_TABLES
from etl.landing import lineage_schema, read_raw_table
from etl.loading import LoadResult, check_counts, new_run_id

log = logging.getLogger(__name__)

_BQ_TYPES = {
    pa.string(): "STRING",
    pa.float64(): "FLOAT64",
    pa.int64(): "INT64",
    pa.timestamp("us", tz="UTC"): "TIMESTAMP",
}


def bq_schema(schema: pa.Schema):
    from google.cloud import bigquery

    return [
        bigquery.SchemaField(
            f.name, _BQ_TYPES[f.type], mode="NULLABLE" if f.nullable else "REQUIRED"
        )
        for f in schema
    ]


def audit_schema():
    from google.cloud import bigquery

    return [
        bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("target", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("table_name", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("rows_loaded", "INT64", mode="REQUIRED"),
        bigquery.SchemaField("manifest_rows", "INT64", mode="REQUIRED"),
        bigquery.SchemaField("duration_seconds", "FLOAT64", mode="REQUIRED"),
        bigquery.SchemaField("loaded_at", "TIMESTAMP", mode="REQUIRED"),
    ]


def load(
    root: Path = RAW_DIR,
    project: str | None = None,
    location: str | None = None,
    run_id: str | None = None,
) -> list[LoadResult]:
    from google.cloud import bigquery

    project = project or os.environ.get("GCP_PROJECT")
    location = location or os.environ.get("BQ_LOCATION", "EU")
    run_id = run_id or new_run_id()
    client = bigquery.Client(project=project, location=location)
    dataset = bigquery.Dataset(f"{client.project}.{RAW_SCHEMA}")
    dataset.location = location
    client.create_dataset(dataset, exists_ok=True)

    results: list[LoadResult] = []
    for source, table_name in RAW_TABLES.items():
        t0 = time.monotonic()
        loaded_at = datetime.now(UTC)
        incoming, manifest_rows = read_raw_table(source, root, loaded_at)
        buf = io.BytesIO()
        pq.write_table(incoming, buf)
        buf.seek(0)
        table_id = f"{client.project}.{RAW_SCHEMA}.{table_name}"
        client.delete_table(table_id, not_found_ok=True)
        job_config = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.PARQUET,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            schema=bq_schema(lineage_schema(source)),
            clustering_fields=["timestamp_utc"],
        )
        client.load_table_from_file(buf, table_id, job_config=job_config).result()
        rows = client.get_table(table_id).num_rows
        results.append(
            LoadResult(
                run_id,
                "bigquery",
                table_name,
                rows,
                manifest_rows,
                round(time.monotonic() - t0, 3),
                loaded_at,
            )
        )
        log.info("loaded %s: %s rows", table_id, rows)

    # Audit rows go in with an append load job, since the sandbox allows no INSERT.
    audit_job = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        schema=audit_schema(),
    )
    client.load_table_from_json(
        [r.as_row() for r in results],
        f"{client.project}.{RAW_SCHEMA}.{AUDIT_TABLE}",
        job_config=audit_job,
    ).result()
    check_counts(results)
    return results
