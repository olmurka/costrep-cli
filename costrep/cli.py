"""Command line entry point for the token cost reporter."""

from __future__ import annotations

import argparse
import json
import sys

from .report import PER_MILLION, UsageError, aggregate, load_prices, read_usage, render_table


def build_parser():
    parser = argparse.ArgumentParser(
        prog="costrep",
        description="Aggregate a jsonl usage log into per-day and per-model cost tables.",
    )
    parser.add_argument("usage", help="path to usage.jsonl")
    parser.add_argument("--prices", required=True, help="path to prices.json")
    parser.add_argument(
        "--model",
        action="append",
        default=[],
        metavar="NAME",
        help="keep only this model (repeatable)",
    )
    parser.add_argument("--json", action="store_true", help="print json instead of a table")
    parser.add_argument(
        "--per-million",
        type=float,
        default=PER_MILLION,
        help="token unit used by the price file",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        records = read_usage(args.usage)
        prices = load_prices(args.prices)
        if args.model:
            wanted = set(args.model)
            records = [record for record in records if record.model in wanted]
        rows = aggregate(records, prices, per_million=args.per_million)
    except (OSError, UsageError) as exc:
        print(f"costrep: {exc}", file=sys.stderr)
        return 2
    if args.json:
        payload = {"rows": rows, "total_cost": round(sum(row["cost"] for row in rows), 6)}
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(render_table(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
