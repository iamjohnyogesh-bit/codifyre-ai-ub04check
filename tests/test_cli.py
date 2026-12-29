"""Command line behaviour, exit codes and the example file."""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import io
import os
import pathlib
import sys
import tempfile
import unittest

from ub04check import __version__
from ub04check.cli import build_parser, main

HEADER = ["claim_id", "bill_type", "statement_from", "statement_to", "admit_date",
          "patient_status", "revenue_code", "cpt", "charge", "units", "total"]
CLEAN = ["C1", "111", "2026-12-01", "2026-12-05", "2026-12-01", "01", "0110", "", "4200", "1", "4200"]
BAD = ["C2", "1X9", "2026-12-02", "2026-12-02", "2026-12-02", "01", "0450", "99284", "640", "1", "640"]
WARN = ["C3", "111", "2026-12-03", "2026-12-03", "2026-12-03", "01", "0300", "71046", "180", "0", "180"]


class CliCase(unittest.TestCase):
    def write(self, rows):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows(rows)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()


class ParserTests(unittest.TestCase):
    def test_defaults(self):
        args = build_parser().parse_args(["claims.csv"])
        self.assertEqual(args.format, "text")
        self.assertEqual(args.fail_on, "error")
        self.assertFalse(args.quiet)
        self.assertIsNone(args.html)

    def test_version_flag(self):
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stdout(io.StringIO()):
            build_parser().parse_args(["--version"])
        self.assertEqual(caught.exception.code, 0)

    def test_unknown_format_is_rejected(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            build_parser().parse_args(["claims.csv", "--format", "xml"])

    def test_quiet_and_fail_on_parse(self):
        args = build_parser().parse_args(["claims.csv", "--quiet", "--fail-on", "never"])
        self.assertTrue(args.quiet)
        self.assertEqual(args.fail_on, "never")


class ExitCodeTests(CliCase):
    def test_clean_file_exits_zero(self):
        code, out, _ = self.run_cli(self.write([CLEAN]), "--as-of", "2026-12-29")
        self.assertEqual(code, 0)
        self.assertIn("clean enough to submit", out)

    def test_error_exits_one(self):
        code, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-29")
        self.assertEqual(code, 1)
        self.assertIn("fix the errors first", out)

    def test_warning_only_exits_zero_by_default(self):
        code, _, _ = self.run_cli(self.write([WARN]), "--as-of", "2026-12-29")
        self.assertEqual(code, 0)

    def test_fail_on_warning_exits_one(self):
        code, _, _ = self.run_cli(self.write([WARN]), "--as-of", "2026-12-29", "--fail-on", "warning")
        self.assertEqual(code, 1)

    def test_fail_on_never_exits_zero(self):
        code, _, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-29", "--fail-on", "never")
        self.assertEqual(code, 0)

    def test_missing_file_exits_two(self):
        code, _, err = self.run_cli("/nope/missing.csv")
        self.assertEqual(code, 2)
        self.assertIn("ub04check: error:", err)

    def test_missing_argument_exits_two(self):
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("claims CSV is required", err)

    def test_bad_as_of_exits_two(self):
        code, _, err = self.run_cli(self.write([CLEAN]), "--as-of", "yesterday")
        self.assertEqual(code, 2)
        self.assertIn("unrecognised date", err)

    def test_missing_column_exits_two(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        handle.write("claim_id,charge\nC1,10\n")
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        code, _, err = self.run_cli(handle.name)
        self.assertEqual(code, 2)
        self.assertIn("missing column", err)


class OutputTests(CliCase):
    def test_json_output_parses(self):
        import json

        code, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-29", "--format", "json")
        payload = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(payload["totals"]["claims"], 1)

    def test_csv_output_header(self):
        _, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-29", "--format", "csv")
        self.assertTrue(out.startswith("claim_id,where,severity,rule,message"))

    def test_quiet_prints_nothing(self):
        _, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-29", "--quiet")
        self.assertEqual(out, "")

    def test_html_file_is_written(self):
        target = pathlib.Path(tempfile.mkdtemp()) / "dashboard.html"
        code, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-29", "--html", str(target))
        self.assertEqual(code, 1)
        self.assertTrue(target.exists())
        self.assertIn("<!DOCTYPE html>", target.read_text(encoding="utf-8"))
        self.assertIn("dashboard written to", out)

    def test_html_write_failure_exits_two(self):
        code, _, err = self.run_cli(self.write([CLEAN]), "--html", "/nope/dir/dashboard.html")
        self.assertEqual(code, 2)
        self.assertIn("could not write", err)

    def test_version_constant_is_semver(self):
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")


class ExampleTests(unittest.TestCase):
    def test_example_script_writes_a_file_that_loads(self):
        import subprocess
        import sys

        root = pathlib.Path(__file__).resolve().parent.parent
        script = root / "examples" / "make_example.py"
        target = root / "examples" / "claims.csv"
        before = target.stat().st_mtime if target.exists() else None
        result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, cwd=str(root))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(target.exists())
        self.assertNotEqual(before, target.stat().st_mtime)

        code, out, _ = CliCase.run_cli(self, str(target), "--as-of", "2026-12-29")
        self.assertEqual(code, 1)
        for rule_phrase in ("admission date", "does not parse", "no charge", "more than once"):
            self.assertIn(rule_phrase, out)

    def test_example_covers_every_rule(self):
        from ub04check.check import RULE_LABEL, build_report

        root = pathlib.Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(root / "examples"))
        try:
            import make_example
        finally:
            sys.path.pop(0)
        columns = [name.lower() for name in make_example.COLUMNS]
        rows = [dict(zip(columns, values)) for values in make_example.ROWS]
        report = build_report(rows, as_of=dt.date(2026, 12, 29))
        fired = {rule for rule, _, _ in report.by_rule()}
        self.assertEqual(fired, set(RULE_LABEL))


if __name__ == "__main__":
    unittest.main()
