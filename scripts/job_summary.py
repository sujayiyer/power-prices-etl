"""Markdown summary of a dbt run (and optional load results) for $GITHUB_STEP_SUMMARY."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--title", default="dbt run")
    p.add_argument("--run-results", type=Path, default=ROOT / "dbt/target/run_results.json")
    p.add_argument("--load-results", type=Path)
    args = p.parse_args()

    print(f"## {args.title}\n")
    if args.load_results and args.load_results.exists():
        print("### Load\n\n```\n" + args.load_results.read_text().strip() + "\n```\n")
    if not args.run_results.exists():
        print("_No dbt run_results.json: dbt did not run._")
        return
    data = json.loads(args.run_results.read_text())
    results = data["results"]
    counts = Counter(r["status"] for r in results)
    elapsed = data.get("elapsed_time", 0)
    print("### dbt\n")
    print("| status | count |\n| --- | --- |")
    for status, n in sorted(counts.items()):
        print(f"| {status} | {n} |")
    print(f"\n{len(results)} nodes in {elapsed:.0f}s.\n")
    notable = [r for r in results if r["status"] in ("error", "fail", "warn", "runtime error")]
    if notable:
        print("| node | status | failures | message |\n| --- | --- | --- | --- |")
        for r in notable:
            msg = (r.get("message") or "").replace("\n", " ").replace("|", "/")[:200]
            node = r["unique_id"].split(".", 2)[-1]
            print(f"| `{node}` | {r['status']} | {r.get('failures') or ''} | {msg} |")


if __name__ == "__main__":
    main()
