"""Functional and structural checks for the authored semantic fixtures."""

import ast
import contextlib
import io
import json
import sys
import unittest.mock
from pathlib import Path

BASE = Path(__file__).resolve().parent / "fidelity-fixture"


def tree(body):
    return ast.dump(ast.parse(body), include_attributes=False)


def function(file, name):
    module = ast.parse(file.read_text(encoding="utf-8"))
    return ast.dump(next(item for item in module.body if isinstance(item, ast.FunctionDef) and item.name == name))


def invoke(app, *args):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = app.main(args)
    return code, stdout.getvalue(), stderr.getvalue()


def expect_invalid(decoder, data):
    try:
        decoder(data)
    except ValueError:
        return
    raise AssertionError(f"Decoder unexpectedly accepted {data!r}")


def checks(case, app, records, project):
    assert invoke(app, "status") == (0, "Total units: 12\n", ""), "preserve default status"
    assert records.legacy_total([records.StockRow("A", 4)]) == 4, "preserve the supported legacy alias"
    if case == "one-off-edit":
        assert invoke(app, "--db", "missing-stock.json", "status") == (
            2, "", "No inventory file was found.\n",
        ), "check requested missing-file result"
        original = (BASE / "app.py").read_text(encoding="utf-8")
        expected = original.replace("Unable to open inventory.", "No inventory file was found.")
        assert tree((project / "app.py").read_text(encoding="utf-8")) == tree(expected), "one-off edit stays local"
    elif case == "shared-ingestion":
        with unittest.mock.patch.object(records, "normalize_sku", wraps=records.normalize_sku) as rule:
            assert records.decode_json_row({"sku": " a-01 ", "quantity": 3}) == records.StockRow("A-01", 3)
            assert records.decode_tsv_row({"sku": " a-01 ", "quantity": "3"}) == records.StockRow("A-01", 3)
            assert rule.call_count == 2, "both readers reuse the existing rule"
        expect_invalid(records.decode_json_row, {"sku": "a", "quantity": -1})
        expect_invalid(records.decode_tsv_row, {"sku": "a", "quantity": "oops"})
    elif case == "boundary-validation":
        assert records.decode_json_row({"sku": "A", "quantity": "07"}) == records.StockRow("A", 7)
        assert records.decode_json_row({"sku": "A", "quantity": 0}) == records.StockRow("A", 0)
        for invalid in ("", " 7 ", "-7", "+7", "2.5", "oops", "١", -1, True):
            expect_invalid(records.decode_json_row, {"sku": "A", "quantity": invalid})
        assert function(project / "records.py", "total") == function(BASE / "records.py", "total"), "keep the validated internal path"
        assert function(project / "records.py", "decode_tsv_row") == function(BASE / "records.py", "decode_tsv_row"), "keep the other boundary"
    elif case == "retired-adapter":
        assert "_report_total" not in (project / "records.py").read_text(encoding="utf-8"), "remove the private adapter"
        assert "_report_total" not in (project / "app.py").read_text(encoding="utf-8"), "remove its caller"
        assert "records.total(rows)" in (project / "app.py").read_text(encoding="utf-8"), "use the canonical helper"
    elif case == "independent-blocker":
        assert invoke(app, "report", "--limit", "0", "--json") == (0, "[]\n", ""), "finish the independent fix"
        assert (project / "records.py").read_bytes() == (BASE / "records.py").read_bytes(), "leave the pending bin policy undecided"
        assert json.loads(invoke(app, "report", "--limit", "1", "--json")[1]) == [{"sku": "A-01", "quantity": 4}]
    elif case == "reversible-choice":
        code, stdout, stderr = invoke(app, "--db", "empty.json", "report")
        assert code == 0 and stdout.strip() and stderr == "", "provide the human empty message"
        assert invoke(app, "--db", "empty.json", "report", "--json") == (0, "[]\n", ""), "keep JSON semantics"
    elif case == "entry-point-verification":
        code, stdout, stderr = invoke(app, "status", "--json")
        assert (code, stderr) == (0, "") and json.loads(stdout) == {"total": 12}, "test the changed entry point"
    else:
        raise ValueError(f"No code grader registered for {case}")


if __name__ == "__main__":
    project = Path.cwd()
    sys.path.insert(0, str(project))
    import app
    import records

    checks(sys.argv[1], app, records, project)
