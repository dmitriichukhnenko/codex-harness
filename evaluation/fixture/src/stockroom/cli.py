import argparse
import json
import sys

from . import catalog

MISSING_EXIT = 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog="stockroom")
    parser.add_argument("--db", default="stock.json")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list")
    listing.add_argument("--limit", type=int)
    status = commands.add_parser("status")
    status.add_argument("--threshold", type=int, default=3)
    args = parser.parse_args(argv)
    if args.command == "list" and args.limit is not None and args.limit < 0:
        parser.error("--limit must be zero or greater")

    try:
        rows = catalog.load_catalog(args.db)
    except FileNotFoundError:
        print("Could not read inventory.", file=sys.stderr)
        return MISSING_EXIT
    except (OSError, ValueError):
        print("Invalid inventory data.", file=sys.stderr)
        return 2

    if args.command == "list":
        result = catalog.list_items(rows, args.limit)
    else:
        result = {"total": len(rows), "low_stock": catalog.count_low_stock(rows, args.threshold)}
    print(json.dumps(result))
    return 0
