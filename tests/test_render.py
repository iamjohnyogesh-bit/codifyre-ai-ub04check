"""Text, JSON, CSV and HTML output."""

from __future__ import annotations

import datetime as dt
import json
import unittest

from ub04check.check import build_report
from ub04check.render import build_html, money, render_csv, render_json, render_text

AS_OF = dt.date(2026, 12, 29)

ROWS = [
    {"claim_id": "C1", "bill_type": "111", "statement_from": "2026-12-01", "statement_to": "2026-12-05",
     "admit_date": "2026-12-01", "patient_status": "01", "revenue_code": "0110", "cpt": "",
     "charge": "4200", "units": "1", "total": "4500"},
    {"claim_id": "C1", "bill_type": "111", "revenue_code": "0450", "cpt": "", "charge": "300"},
    {"claim_id": "C2", "bill_type": "1X9", "statement_from": "2026-12-08", "statement_to": "2026-12-03",
     "admit_date": "2026-12-08", "patient_status": "77", "revenue_code": "0300", "cpt": "71046",
     "charge": "180", "units": "1", "total": "180"},
]


def report():
    return build_report([dict(row) for row in ROWS], as_of=AS_OF)


class MoneyTests(unittest.TestCase):
    def test_thousands_separator(self):
        self.assertEqual(money(1234.5), "$1,234.50")

    def test_zero(self):
        self.assertEqual(money(0), "$0.00")

    def test_negative(self):
        self.assertEqual(money(-25), "$-25.00")


class TextTests(unittest.TestCase):
    def setUp(self):
        self.text = render_text(report())

    def test_names_the_tool_and_date(self):
        self.assertIn("ub04check", self.text)
        self.assertIn("2026-12-29", self.text)

    def test_counts_claims_and_lines(self):
        self.assertIn("2 claims, 3 lines", self.text)

    def test_totals_charges(self):
        self.assertIn("$4,680.00", self.text)

    def test_verdict_line_when_errors(self):
        self.assertIn("fix the errors first", self.text)

    def test_findings_are_indented_under_the_claim(self):
        self.assertIn("  error   ", self.text)

    def test_clean_claim_is_not_listed(self):
        clean_row = dict(ROWS[0], total="4200")
        clean_text = render_text(build_report([clean_row], as_of=AS_OF))
        self.assertIn("clean enough to submit", clean_text)
        self.assertNotIn("  error", clean_text)

    def test_line_findings_name_the_line(self):
        self.assertIn("line 0450", self.text)

    def test_unreadable_rows_are_reported(self):
        text = render_text(build_report([{"claim_id": "", "bill_type": "111"}], as_of=AS_OF))
        self.assertIn("could not be read", text)


class JsonTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(render_json(report()))

    def test_tool_and_version(self):
        self.assertEqual(self.payload["tool"], "ub04check")
        self.assertRegex(self.payload["version"], r"^\d+\.\d+\.\d+$")

    def test_totals_block(self):
        totals = self.payload["totals"]
        self.assertEqual(totals["claims"], 2)
        self.assertEqual(totals["lines"], 3)
        self.assertEqual(totals["errors"], 2)
        self.assertEqual(totals["warnings"], 2)
        self.assertFalse(totals["ready"])

    def test_claims_carry_findings(self):
        claim = next(c for c in self.payload["claims"] if c["claim_id"] == "C2")
        self.assertIn("bad_bill_type", [f["rule"] for f in claim["findings"]])

    def test_lines_carry_findings(self):
        claim = next(c for c in self.payload["claims"] if c["claim_id"] == "C1")
        self.assertTrue(any(line["findings"] for line in claim["lines"]))

    def test_by_rule_entries(self):
        for entry in self.payload["by_rule"]:
            self.assertEqual(set(entry), {"rule", "severity", "count"})

    def test_dates_are_iso_strings(self):
        claim = self.payload["claims"][0]
        self.assertRegex(claim["statement_from"], r"^\d{4}-\d{2}-\d{2}$")

    def test_round_trip_stable(self):
        self.assertEqual(render_json(report()), render_json(report()))


class CsvTests(unittest.TestCase):
    def setUp(self):
        self.rows = [line.split(",") for line in render_csv(report()).splitlines()]

    def test_header(self):
        self.assertEqual(self.rows[0], ["claim_id", "where", "severity", "rule", "message"])

    def test_one_row_per_finding(self):
        self.assertEqual(len(self.rows) - 1, 4)

    def test_claim_and_line_rows(self):
        places = [row[1] for row in self.rows[1:]]
        self.assertEqual(places.count("claim"), 3)
        self.assertIn("0450", places)


class HtmlTests(unittest.TestCase):
    def setUp(self):
        self.html = build_html(report(), source="claims.csv",
                               generated_at=dt.datetime(2026, 12, 29, 21, 50))

    def test_is_a_complete_document(self):
        self.assertTrue(self.html.startswith("<!DOCTYPE html>"))
        self.assertIn("</html>", self.html)

    def test_theme_css_is_inlined(self):
        self.assertIn("--accent", self.html)
        self.assertIn(".page{max-width", self.html)

    def test_uses_page_and_cellwrap_classes(self):
        self.assertIn('class="page"', self.html)
        self.assertIn("cellwrap", self.html)

    def test_dark_toggle_is_wired(self):
        self.assertIn('id="theme-toggle"', self.html)
        self.assertIn("codifyre-ub04check-theme", self.html)
        self.assertIn("localStorage", self.html)

    def test_summary_cards(self):
        for label in ("Claims", "Errors", "Warnings", "Verdict"):
            self.assertIn(f'<div class="k">{label}</div>', self.html)

    def test_error_pill_shows(self):
        self.assertIn('class="pill error"', self.html)

    def test_source_and_date_are_shown(self):
        self.assertIn("claims.csv", self.html)
        self.assertIn("2026-12-29 21:50", self.html)

    def test_rule_table_lists_fired_rules(self):
        self.assertIn("bad_bill_type", self.html)
        self.assertIn("Findings by rule", self.html)

    def test_caveat_is_present(self):
        self.assertIn("not payer policy", self.html.lower().replace("field checks, ", ""))

    def test_html_escapes_values(self):
        dirty = build_report([{"claim_id": "<script>x</script>", "bill_type": "111",
                               "revenue_code": "0110", "charge": "10"}], as_of=AS_OF)
        html = build_html(dirty)
        self.assertNotIn("<script>x</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_empty_report_still_renders(self):
        html = build_html(build_report([], as_of=AS_OF))
        self.assertIn("No claims in the file.", html)


if __name__ == "__main__":
    unittest.main()
