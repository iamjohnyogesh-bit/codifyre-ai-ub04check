"""Rules, report totals and file reading."""

from __future__ import annotations

import csv
import datetime as dt
import os
import tempfile
import unittest

from ub04check.check import (
    ERROR, WARNING, ClaimError, build_claim, build_report, parse_date, parse_money, read_rows,
)

AS_OF = dt.date(2026, 12, 29)

CLEAN = {
    "claim_id": "C1", "bill_type": "111", "statement_from": "2026-12-01",
    "statement_to": "2026-12-05", "admit_date": "2026-12-01", "patient_status": "01",
    "revenue_code": "0110", "cpt": "", "charge": "4200.00", "units": "1", "total": "4200.00",
}


def row(**overrides):
    data = dict(CLEAN)
    data.update(overrides)
    return data


def rules(claim):
    found = [finding.rule for finding in claim.findings]
    for line in claim.lines:
        found.extend(finding.rule for finding in line.findings)
    return found


class ParseTests(unittest.TestCase):
    def test_money_plain(self):
        self.assertEqual(parse_money("4200.00"), 4200.0)

    def test_money_with_symbols_and_commas(self):
        self.assertEqual(parse_money(" $1,250.50 "), 1250.5)

    def test_money_blank_is_zero(self):
        self.assertEqual(parse_money(""), 0.0)

    def test_money_parentheses_are_negative(self):
        self.assertEqual(parse_money("(25.00)"), -25.0)

    def test_money_junk_raises(self):
        with self.assertRaises(ValueError):
            parse_money("abc")

    def test_date_iso(self):
        self.assertEqual(parse_date("2026-12-01"), dt.date(2026, 12, 1))

    def test_date_us_slash(self):
        self.assertEqual(parse_date("12/01/2026"), dt.date(2026, 12, 1))

    def test_date_us_dash(self):
        self.assertEqual(parse_date("12-01-2026"), dt.date(2026, 12, 1))

    def test_date_blank_raises(self):
        with self.assertRaises(ValueError):
            parse_date("")

    def test_date_junk_raises(self):
        with self.assertRaises(ValueError):
            parse_date("soon")


class CleanClaimTests(unittest.TestCase):
    def test_clean_claim_has_no_findings(self):
        claim = build_claim("C1", [row()], AS_OF)
        self.assertEqual(rules(claim), [])
        self.assertTrue(claim.clean)

    def test_clean_claim_charges(self):
        claim = build_claim("C1", [row()], AS_OF)
        self.assertEqual(claim.charges, 4200.0)

    def test_bill_type_label(self):
        claim = build_claim("C1", [row()], AS_OF)
        self.assertEqual(claim.bill_type_label(), "Hospital, inpatient, admit through discharge")

    def test_line_label_names_revenue_and_cpt(self):
        claim = build_claim("C1", [row(cpt="99213")], AS_OF)
        self.assertEqual(claim.lines[0].label, "0110 99213")

    def test_outpatient_claim_needs_no_admission(self):
        claim = build_claim("C2", [row(bill_type="131", admit_date="", patient_status="")], AS_OF)
        self.assertEqual(rules(claim), [])


class BillTypeRuleTests(unittest.TestCase):
    def test_bad_bill_type_is_an_error(self):
        claim = build_claim("C1", [row(bill_type="1X9")], AS_OF)
        self.assertIn("bad_bill_type", rules(claim))
        self.assertEqual(claim.errors[0].severity, ERROR)

    def test_missing_bill_type_is_an_error(self):
        claim = build_claim("C1", [row(bill_type="")], AS_OF)
        self.assertIn("bad_bill_type", rules(claim))


class DateRuleTests(unittest.TestCase):
    def test_missing_statement_dates_warn(self):
        claim = build_claim("C1", [row(statement_from="", statement_to="")], AS_OF)
        self.assertIn("missing_dates", rules(claim))

    def test_reversed_dates_error(self):
        claim = build_claim("C1", [row(statement_from="2026-12-08", statement_to="2026-12-03")], AS_OF)
        self.assertIn("dates_reversed", rules(claim))

    def test_future_statement_warns(self):
        claim = build_claim("C1", [row(statement_to="2027-01-15")], AS_OF)
        self.assertIn("future_statement", rules(claim))

    def test_bad_date_value_errors(self):
        claim = build_claim("C1", [row(statement_from="12/32/2026")], AS_OF)
        self.assertIn("bad_date", rules(claim))

    def test_admit_missing_on_inpatient(self):
        claim = build_claim("C1", [row(admit_date="")], AS_OF)
        self.assertIn("admit_missing", rules(claim))

    def test_admit_after_statement(self):
        claim = build_claim("C1", [row(admit_date="2026-12-03", statement_from="2026-12-01")], AS_OF)
        self.assertIn("admit_after_statement", rules(claim))

    def test_admit_before_statement_is_fine(self):
        claim = build_claim("C1", [row(admit_date="2026-11-20", statement_from="2026-12-01")], AS_OF)
        self.assertNotIn("admit_after_statement", rules(claim))


class StatusRuleTests(unittest.TestCase):
    def test_status_missing_on_inpatient(self):
        claim = build_claim("C1", [row(patient_status="")], AS_OF)
        self.assertIn("status_missing", rules(claim))

    def test_unknown_status_warns(self):
        claim = build_claim("C1", [row(patient_status="77")], AS_OF)
        finding = next(f for f in claim.findings if f.rule == "status_unknown")
        self.assertEqual(finding.severity, WARNING)

    def test_known_status_passes(self):
        for code in ("01", "03", "30"):
            claim = build_claim("C1", [row(patient_status=code)], AS_OF)
            self.assertNotIn("status_unknown", rules(claim))


class LineRuleTests(unittest.TestCase):
    def test_bad_revenue_is_an_error(self):
        claim = build_claim("C1", [row(revenue_code="0X99")], AS_OF)
        self.assertIn("bad_revenue", rules(claim))

    def test_cpt_missing_warns_on_coded_family(self):
        claim = build_claim("C1", [row(revenue_code="0450", cpt="")], AS_OF)
        self.assertIn("cpt_missing", rules(claim))

    def test_cpt_present_clears_the_warning(self):
        claim = build_claim("C1", [row(revenue_code="0450", cpt="99284")], AS_OF)
        self.assertNotIn("cpt_missing", rules(claim))

    def test_zero_charge_warns(self):
        claim = build_claim("C1", [row(charge="0")], AS_OF)
        self.assertIn("charge_missing", rules(claim))

    def test_non_numeric_charge_errors(self):
        claim = build_claim("C1", [row(charge="n/a")], AS_OF)
        self.assertIn("charge_missing", rules(claim))
        self.assertTrue(claim.errors)

    def test_zero_units_warns(self):
        claim = build_claim("C1", [row(units="0")], AS_OF)
        self.assertIn("units_bad", rules(claim))

    def test_blank_units_defaults_to_one(self):
        claim = build_claim("C1", [row(units="")], AS_OF)
        self.assertEqual(claim.lines[0].units, 1.0)
        self.assertNotIn("units_bad", rules(claim))

    def test_duplicate_line_warns_once(self):
        rows = [row(revenue_code="0300", cpt="71046", charge="180"), row(revenue_code="0300", cpt="71046", charge="180")]
        claim = build_claim("C1", rows, AS_OF)
        self.assertEqual(rules(claim).count("duplicate_line"), 1)

    def test_three_same_lines_warn_once(self):
        rows = [row(revenue_code="0300", cpt="71046") for _ in range(3)]
        claim = build_claim("C1", rows, AS_OF)
        self.assertEqual(rules(claim).count("duplicate_line"), 1)

    def test_different_cpt_is_not_a_duplicate(self):
        rows = [row(revenue_code="0300", cpt="71046"), row(revenue_code="0300", cpt="71047")]
        claim = build_claim("C1", rows, AS_OF)
        self.assertNotIn("duplicate_line", rules(claim))

    def test_total_mismatch_errors(self):
        claim = build_claim("C1", [row(charge="4200", total="4400")], AS_OF)
        self.assertIn("total_mismatch", rules(claim))

    def test_total_within_a_cent_is_fine(self):
        claim = build_claim("C1", [row(charge="4200.00", total="4200.01")], AS_OF)
        self.assertNotIn("total_mismatch", rules(claim))

    def test_total_junk_errors(self):
        claim = build_claim("C1", [row(total="lots")], AS_OF)
        self.assertIn("total_mismatch", rules(claim))


class ReportTests(unittest.TestCase):
    def build(self):
        rows = [
            row(claim_id="C1"),
            row(claim_id="C2", bill_type="1X9", charge="4200", total="4500"),
            row(claim_id="C2", revenue_code="0450", cpt="", charge="300", total=""),
        ]
        return build_report(rows, as_of=AS_OF)

    def test_claim_count(self):
        self.assertEqual(len(self.build().claims), 2)

    def test_counts_split_errors_and_warnings(self):
        counts = self.build().counts()
        self.assertEqual(counts[ERROR], 1)
        self.assertEqual(counts[WARNING], 1)

    def test_ready_false_with_errors(self):
        self.assertFalse(self.build().ready())

    def test_clean_claims(self):
        clean = self.build().clean_claims()
        self.assertEqual([claim.claim_id for claim in clean], ["C1"])

    def test_claims_with_error(self):
        self.assertEqual([c.claim_id for c in self.build().claims_with(ERROR)], ["C2"])

    def test_total_charges(self):
        self.assertAlmostEqual(self.build().total_charges(), 8700.0)

    def test_by_rule_is_sorted_and_counted(self):
        by_rule = self.build().by_rule()
        self.assertEqual(by_rule, sorted(by_rule))
        self.assertIn(("cpt_missing", WARNING, 1), by_rule)

    def test_sorted_claims_worst_first(self):
        order = [claim.claim_id for claim in self.build().sorted_claims()]
        self.assertEqual(order[0], "C2")

    def test_row_without_claim_id_is_a_problem(self):
        report = build_report([row(claim_id="")], as_of=AS_OF)
        self.assertEqual(len(report.problems), 1)
        self.assertIn("claim_id", report.problems[0])

    def test_empty_report_is_ready(self):
        report = build_report([], as_of=AS_OF)
        self.assertTrue(report.ready())
        self.assertEqual(report.total_charges(), 0.0)


class ReadRowsTests(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_reads_rows_and_lowercases_columns(self):
        path = self.write("Claim_ID,Bill_Type,Revenue_Code,Charge\nC1,111,0110,100\n")
        rows = read_rows(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["claim_id"], "C1")

    def test_blank_rows_are_skipped(self):
        path = self.write("claim_id,bill_type,revenue_code,charge\nC1,111,0110,100\n,,,\n")
        self.assertEqual(len(read_rows(path)), 1)

    def test_missing_column_raises(self):
        path = self.write("claim_id,revenue_code,charge\nC1,0110,100\n")
        with self.assertRaises(ClaimError) as caught:
            read_rows(path)
        self.assertIn("bill_type", str(caught.exception))

    def test_empty_file_raises(self):
        path = self.write("")
        with self.assertRaises(ClaimError):
            read_rows(path)

    def test_bom_is_stripped(self):
        path = self.write("\ufeffclaim_id,bill_type,revenue_code,charge\nC1,111,0110,100\n")
        self.assertEqual(read_rows(path)[0]["claim_id"], "C1")

    def test_round_trip_through_csv_writer(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        writer = csv.writer(handle)
        writer.writerow(["claim_id", "bill_type", "revenue_code", "charge"])
        writer.writerow(["C1", "111", "0110", "100"])
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        report = build_report(read_rows(handle.name), as_of=AS_OF)
        self.assertEqual(len(report.claims), 1)


if __name__ == "__main__":
    unittest.main()
