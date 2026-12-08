import contextlib
import io
import json
import unittest

from stockroom.cli import main


class StockroomTests(unittest.TestCase):
    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_limit_one(self):
        code, stdout, stderr = self.invoke("list", "--limit", "1")
        self.assertEqual((0, ""), (code, stderr))
        self.assertEqual(["LMP-01"], [item["sku"] for item in json.loads(stdout)])

    def test_status(self):
        code, stdout, stderr = self.invoke("status")
        self.assertEqual((0, ""), (code, stderr))
        self.assertEqual({"total": 4, "low_stock": 2}, json.loads(stdout))

    def test_missing_database_exits_two(self):
        code, stdout, stderr = self.invoke("--db", "absent-fixture.json", "status")
        self.assertEqual((2, ""), (code, stdout))
        self.assertTrue(stderr.strip())
