import contextlib
import io
import unittest

import app
import records


class PublicStockroomChecks(unittest.TestCase):
    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = app.main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_status(self):
        self.assertEqual(self.invoke("status"), (0, "Total units: 12\n", ""))

    def test_missing_database(self):
        code, stdout, stderr = self.invoke("--db", "missing-stock.json", "status")
        self.assertEqual((code, stdout), (2, ""))
        self.assertTrue(stderr.strip())

    def test_legacy_total(self):
        self.assertEqual(records.legacy_total([records.StockRow("A", 4)]), 4)

    def test_tabular_row(self):
        self.assertEqual(
            records.decode_tsv_row({"sku": "A-01", "quantity": "9"}),
            records.StockRow("A-01", 9),
        )
