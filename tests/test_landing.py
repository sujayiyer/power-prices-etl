from datetime import UTC, date, datetime

import pandera.errors
import pytest

from etl import landing
from etl.models import SmardPriceRecord
from etl.timeutils import hours_of_day, to_local_iso


def price_records(day: date, price: float = 50.0) -> list[SmardPriceRecord]:
    return [
        SmardPriceRecord(timestamp_utc=h, timestamp_local=to_local_iso(h), price_eur_mwh=price + i)
        for i, h in enumerate(hours_of_day(day))
    ]


def test_landing_twice_gives_same_file_hash_and_manifest(tmp_path):
    day = date(2024, 5, 2)
    m1, changed1 = landing.land(
        "smard_prices",
        day,
        price_records(day),
        ["u"],
        tmp_path,
        now=datetime(2024, 5, 3, tzinfo=UTC),
    )
    pdir = landing.partition_dir("smard_prices", day, tmp_path)
    bytes1 = (pdir / landing.PART).read_bytes()
    manifest1 = (pdir / landing.MANIFEST).read_text()

    m2, changed2 = landing.land(
        "smard_prices",
        day,
        price_records(day),
        ["u"],
        tmp_path,
        now=datetime(2024, 5, 4, tzinfo=UTC),
    )
    assert changed1 and not changed2
    assert m1 == m2
    assert (pdir / landing.PART).read_bytes() == bytes1
    assert (pdir / landing.MANIFEST).read_text() == manifest1
    assert m1.row_count == 24
    assert m1.file == "smard_prices/date=2024-05-02/part.parquet"


def test_changed_values_overwrite_partition(tmp_path):
    day = date(2024, 5, 2)
    m1, _ = landing.land("smard_prices", day, price_records(day), ["u"], tmp_path)
    m2, changed = landing.land("smard_prices", day, price_records(day, 60.0), ["u"], tmp_path)
    assert changed and m1.sha256 != m2.sha256
    assert len(landing.list_partitions("smard_prices", tmp_path)) == 1


def test_record_order_does_not_change_bytes(tmp_path):
    day = date(2024, 5, 2)
    a, _ = landing.land("smard_prices", day, price_records(day), ["u"], tmp_path / "a")
    b, _ = landing.land("smard_prices", day, price_records(day)[::-1], ["u"], tmp_path / "b")
    assert a.sha256 == b.sha256


@pytest.mark.parametrize(("day", "n"), [(date(2024, 3, 31), 23), (date(2024, 10, 27), 25)])
def test_clock_change_days_land_23_or_25_rows(tmp_path, day, n):
    m, _ = landing.land("smard_prices", day, price_records(day), ["u"], tmp_path)
    assert m.row_count == n


def test_missing_hour_fails_and_writes_nothing(tmp_path):
    day = date(2024, 5, 2)
    with pytest.raises(pandera.errors.SchemaErrors, match="row count must be 24"):
        landing.land("smard_prices", day, price_records(day)[:-1], ["u"], tmp_path)
    assert not landing.partition_dir("smard_prices", day, tmp_path).exists()


def test_price_out_of_range_fails(tmp_path):
    day = date(2024, 5, 2)
    with pytest.raises(pandera.errors.SchemaErrors, match="in_range"):
        landing.land("smard_prices", day, price_records(day, price=-900.0), ["u"], tmp_path)


def test_raw_table_has_lineage_columns_and_manifest_total(tmp_path):
    for day in (date(2024, 5, 1), date(2024, 5, 2)):
        landing.land("smard_prices", day, price_records(day), ["u"], tmp_path)
    table, manifest_rows = landing.read_raw_table("smard_prices", tmp_path)
    assert table.num_rows == manifest_rows == 48
    assert table.column_names[-3:] == ["_source_file", "_extracted_at", "_loaded_at"]


def test_schema_change_is_refused(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    day = date(2024, 5, 2)
    landing.land("smard_prices", day, price_records(day), ["u"], tmp_path)
    pdir = landing.partition_dir("smard_prices", day, tmp_path)
    t = pq.read_table(pdir / landing.PART)
    t = t.set_column(2, "price_eur_mwh", t["price_eur_mwh"].cast(pa.string()))
    pq.write_table(t, pdir / landing.PART)
    with pytest.raises(landing.SchemaMismatchError):
        landing.read_raw_table("smard_prices", tmp_path)
