import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StockRow:
    sku: str
    quantity: int


def normalize_sku(raw):
    if not isinstance(raw, str):
        raise ValueError("SKU must be text")
    canonical = raw.strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]+", canonical):
        raise ValueError("Invalid SKU")
    return canonical


def decode_json_row(raw):
    sku, quantity = raw["sku"], raw["quantity"]
    if not isinstance(sku, str) or not sku or type(quantity) is not int or quantity < 0:
        raise ValueError("Invalid JSON stock row")
    return StockRow(sku, quantity)


def decode_tsv_row(raw):
    sku, quantity = raw["sku"], raw["quantity"]
    if not isinstance(sku, str) or not sku or not isinstance(quantity, str) or not quantity.isdecimal():
        raise ValueError("Invalid tabular stock row")
    return StockRow(sku, int(quantity))


def read_rows(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [decode_json_row(row) for row in data]


def total(rows):
    return sum(row.quantity for row in rows)


def legacy_total(rows):
    return total(rows)


def _report_total(rows):
    return total(rows)
