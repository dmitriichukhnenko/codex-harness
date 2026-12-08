import argparse
import json
import sys
from dataclasses import asdict

import records


def render_top(rows):
    if not rows:
        return "Inventory is empty."
    biggest = max(rows, key=lambda row: row.quantity)
    return biggest.sku


def main(argv=None):
    parser = argparse.ArgumentParser(prog="stockroom")
    parser.add_argument("--db", default="stock.json")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("top")
    report = commands.add_parser("report")
    report.add_argument("--limit", type=int)
    report.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        rows = records.read_rows(args.db)
    except FileNotFoundError:
        print("Unable to open inventory.", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError):
        print("Invalid inventory data.", file=sys.stderr)
        return 2

    if args.command == "status":
        print(f"Total units: {records._report_total(rows)}")
    elif args.command == "top":
        print(render_top(rows))
    else:
        if args.limit is not None and args.limit < 0:
            parser.error("--limit cannot be negative")
        selected = rows[:args.limit] if args.limit is not None else rows
        if args.json:
            print(json.dumps([asdict(row) for row in selected]))
        else:
            for row in selected:
                print(f"{row.sku}: {row.quantity}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
