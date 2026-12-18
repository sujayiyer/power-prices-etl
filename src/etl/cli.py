"""Command line: etl extract | validate | load | backfill | report."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from etl import checks, landing
from etl.config import DUCKDB_PATH, RAW_DIR, SOURCES
from etl.http import Fetcher
from etl.sources import extract
from etl.timeutils import date_range, last_n_days

log = logging.getLogger("etl")


def _days(args: argparse.Namespace) -> list[date]:
    if args.start:
        return date_range(args.start, args.end or args.start)
    return last_n_days(args.last_days)


def cmd_extract(args: argparse.Namespace) -> int:
    days, sources = _days(args), args.source or list(SOURCES)
    log.info(
        "extracting %s source(s) for %s day(s): %s .. %s",
        len(sources),
        len(days),
        days[0],
        days[-1],
    )
    failures: list[str] = []
    changed = 0
    fetcher = Fetcher()
    try:
        for source in sources:
            for day in days:
                try:
                    records, urls = extract(source, day, fetcher)
                    manifest, did_change = landing.land(source, day, records, urls, args.raw_dir)
                    changed += did_change
                    log.info(
                        "%s %s: %s rows%s",
                        source,
                        day,
                        manifest.row_count,
                        " (changed)" if did_change else "",
                    )
                except Exception as exc:  # collect, report all, then fail the run
                    log.error("%s %s failed: %s", source, day, exc)
                    failures.append(f"{source} {day}: {type(exc).__name__}: {exc}")
    finally:
        fetcher.close()
    log.info("%s partition(s) changed, %s HTTP request(s)", changed, fetcher.calls)
    if failures:
        print("\n".join(["EXTRACT FAILED:", *failures]), file=sys.stderr)
        return 1
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Re-run the landing checks on partitions already on disk."""
    wanted = set(_days(args)) if (args.start or not args.all) else None
    failures, n = [], 0
    for source in args.source or list(SOURCES):
        for pdir in landing.list_partitions(source, args.raw_dir):
            day = landing.partition_date(pdir)
            if wanted is not None and day not in wanted:
                continue
            n += 1
            try:
                table = landing.read_partition(source, pdir)
                checks.validate(source, day, table)
                manifest = landing.read_manifest(pdir)
                if manifest is None or manifest.row_count != table.num_rows:
                    raise ValueError("manifest missing or row count differs")
            except Exception as exc:
                failures.append(f"{source} {day}: {exc}")
    log.info("validated %s partition(s), %s failure(s)", n, len(failures))
    if failures:
        print("\n".join(["VALIDATION FAILED:", *failures]), file=sys.stderr)
        return 1
    return 0


def cmd_load(args: argparse.Namespace) -> int:
    if args.target == "duckdb":
        from etl.load_duckdb import load

        results = load(args.raw_dir, args.db_path)
    else:
        from etl.load_bigquery import load

        results = load(args.raw_dir)
    for r in results:
        print(
            f"{r.target}: raw.{r.table_name:<17} {r.rows_loaded:>8} rows "
            f"(manifests {r.manifest_rows}) in {r.duration_seconds:.1f}s"
        )
    return 0


def cmd_backfill(args: argparse.Namespace) -> int:
    rc = cmd_extract(args)
    if rc:
        return rc
    rc = cmd_validate(args)
    if rc or args.target == "none":
        return rc
    return cmd_load(args)


def cmd_report(args: argparse.Namespace) -> int:
    from etl.report import build_report

    path = build_report(args.db_path, args.out)
    print(f"wrote {path}")
    return 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="etl", description=__doc__)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--raw-dir", type=Path, default=RAW_DIR)
        sp.add_argument("--db-path", type=Path, default=DUCKDB_PATH)

    def add_range(sp: argparse.ArgumentParser, required: bool = False) -> None:
        sp.add_argument("--start", type=date.fromisoformat, required=required)
        sp.add_argument("--end", type=date.fromisoformat, required=required)
        sp.add_argument(
            "--last-days",
            type=int,
            default=3,
            help="without --start: the N complete German days before today",
        )
        sp.add_argument("--source", action="append", choices=SOURCES)

    sp = sub.add_parser("extract", help="extract days to Parquet (default: last 3 days)")
    add_common(sp)
    add_range(sp)
    sp.set_defaults(func=cmd_extract)

    sp = sub.add_parser("validate", help="re-check landed partitions")
    add_common(sp)
    add_range(sp)
    sp.add_argument("--all", action="store_true", help="every partition on disk")
    sp.set_defaults(func=cmd_validate)

    sp = sub.add_parser("load", help="full reload of raw tables")
    add_common(sp)
    sp.add_argument("--target", choices=["duckdb", "bigquery"], default="duckdb")
    sp.set_defaults(func=cmd_load)

    sp = sub.add_parser("backfill", help="extract a date range, validate, then load")
    add_common(sp)
    add_range(sp, required=True)
    sp.add_argument("--target", choices=["duckdb", "bigquery", "none"], default="duckdb")
    sp.set_defaults(func=cmd_backfill, all=False)

    sp = sub.add_parser("report", help="static HTML findings report from DuckDB")
    add_common(sp)
    sp.add_argument("--out", type=Path, default=Path("site/report/index.html"))
    sp.set_defaults(func=cmd_report)
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
