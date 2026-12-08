import json
from pathlib import Path


def load_catalog(path):
    with Path(path).open(encoding="utf-8") as file:
        rows = json.load(file)
    if not isinstance(rows, list):
        raise ValueError("expected an array of stock records")
    return rows


def list_items(rows, limit=None):
    if limit is not None:
        return rows[:limit]
    return rows


def count_low_stock(rows, threshold):
    return sum(row["quantity"] < threshold for row in rows)
