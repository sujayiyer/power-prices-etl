"""Shared pieces of the BigQuery and DuckDB loaders."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class LoadResult:
    run_id: str
    target: str
    table_name: str
    rows_loaded: int
    manifest_rows: int
    duration_seconds: float
    loaded_at: datetime

    def as_row(self) -> dict:
        row = asdict(self)
        row["loaded_at"] = self.loaded_at.isoformat()
        return row


class RowCountMismatchError(RuntimeError):
    pass


def new_run_id() -> str:
    return f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


def check_counts(results: list[LoadResult]) -> None:
    bad = [r for r in results if r.rows_loaded != r.manifest_rows]
    if bad:
        lines = [
            f"{r.table_name}: warehouse {r.rows_loaded} vs manifests {r.manifest_rows}" for r in bad
        ]
        raise RowCountMismatchError("row counts differ from manifests:\n" + "\n".join(lines))
