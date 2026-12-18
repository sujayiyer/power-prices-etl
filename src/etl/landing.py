"""Land records as Parquet partitions with a manifest, and read them back for loading.

data/raw/<source>/date=YYYY-MM-DD/part.parquet
data/raw/<source>/date=YYYY-MM-DD/_manifest.json
"""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from etl import checks
from etl.config import RAW_DIR
from etl.models import ARROW_SCHEMAS, Record, records_to_table

PART = "part.parquet"
MANIFEST = "_manifest.json"


@dataclass(frozen=True)
class Manifest:
    source: str
    date: str
    row_count: int
    extracted_at: str
    source_urls: list[str]
    sha256: str
    file: str


def partition_dir(source: str, day: date, root: Path = RAW_DIR) -> Path:
    return root / source / f"date={day.isoformat()}"


def to_parquet_bytes(table: pa.Table) -> bytes:
    """Deterministic Parquet: same rows in, same bytes out."""
    buf = io.BytesIO()
    pq.write_table(table, buf, compression="zstd", write_statistics=True, store_schema=True)
    return buf.getvalue()


def land(
    source: str,
    day: date,
    records: list[Record],
    source_urls: list[str],
    root: Path = RAW_DIR,
    now: datetime | None = None,
) -> tuple[Manifest, bool]:
    """Validate and write one partition. Returns the manifest and whether anything changed.

    Re-running with the same data rewrites nothing, so the file, its hash and its manifest
    (including extracted_at, the time this content was first extracted) stay the same.
    """
    table = records_to_table(source, records)
    checks.validate(source, day, table)
    payload = to_parquet_bytes(table)
    digest = hashlib.sha256(payload).hexdigest()
    pdir = partition_dir(source, day, root)
    existing = read_manifest(pdir)
    if existing and existing.sha256 == digest and (pdir / PART).exists():
        return existing, False
    pdir.mkdir(parents=True, exist_ok=True)
    tmp = pdir / f".{PART}.tmp"
    tmp.write_bytes(payload)
    tmp.replace(pdir / PART)
    manifest = Manifest(
        source=source,
        date=day.isoformat(),
        row_count=table.num_rows,
        extracted_at=(now or datetime.now(UTC)).isoformat(timespec="seconds"),
        source_urls=source_urls,
        sha256=digest,
        file=(pdir / PART).relative_to(root).as_posix(),
    )
    (pdir / MANIFEST).write_text(json.dumps(asdict(manifest), indent=2, sort_keys=True) + "\n")
    return manifest, True


def read_manifest(pdir: Path) -> Manifest | None:
    path = pdir / MANIFEST
    if not path.exists():
        return None
    return Manifest(**json.loads(path.read_text()))


def list_partitions(source: str, root: Path = RAW_DIR) -> list[Path]:
    return sorted(p for p in (root / source).glob("date=*") if (p / PART).exists())


def partition_date(pdir: Path) -> date:
    return date.fromisoformat(pdir.name.removeprefix("date="))


class SchemaMismatchError(RuntimeError):
    pass


def read_partition(source: str, pdir: Path) -> pa.Table:
    table = pq.read_table(pdir / PART)
    expected = ARROW_SCHEMAS[source]
    if not table.schema.equals(expected, check_metadata=False):
        raise SchemaMismatchError(
            f"{pdir / PART}: schema differs from the explicit {source} schema.\n"
            f"expected:\n{expected}\nfound:\n{table.schema}"
        )
    return table


def lineage_schema(source: str) -> pa.Schema:
    return (
        ARROW_SCHEMAS[source]
        .append(pa.field("_source_file", pa.string(), nullable=False))
        .append(pa.field("_extracted_at", pa.timestamp("us", tz="UTC"), nullable=False))
        .append(pa.field("_loaded_at", pa.timestamp("us", tz="UTC"), nullable=False))
    )


def read_raw_table(
    source: str, root: Path = RAW_DIR, loaded_at: datetime | None = None
) -> tuple[pa.Table, int]:
    """All partitions of a source as one table with lineage columns, and the manifest total."""
    loaded_at = loaded_at or datetime.now(UTC)
    tables, manifest_rows = [], 0
    for pdir in list_partitions(source, root):
        manifest = read_manifest(pdir)
        if manifest is None:
            raise FileNotFoundError(f"{pdir} has a Parquet file but no {MANIFEST}")
        t = read_partition(source, pdir)
        if t.num_rows != manifest.row_count:
            raise ValueError(f"{pdir}: {t.num_rows} rows but manifest says {manifest.row_count}")
        n = t.num_rows
        extracted = datetime.fromisoformat(manifest.extracted_at)
        t = t.append_column("_source_file", pa.array([manifest.file] * n, pa.string()))
        t = t.append_column(
            "_extracted_at", pa.array([extracted] * n, pa.timestamp("us", tz="UTC"))
        )
        t = t.append_column("_loaded_at", pa.array([loaded_at] * n, pa.timestamp("us", tz="UTC")))
        tables.append(t)
        manifest_rows += manifest.row_count
    schema = lineage_schema(source)
    if not tables:
        return schema.empty_table(), 0
    return pa.concat_tables(tables).cast(schema), manifest_rows
