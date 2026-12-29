"""Field tables and parsers."""

from __future__ import annotations

import unittest

from ub04check import fields


class BillTypeTests(unittest.TestCase):
    def test_every_facility_digit_resolves(self):
        for digit in fields.FACILITY_TYPES:
            parsed, problems = fields.parse_bill_type(f"{digit}11")
            self.assertEqual(problems, [], digit)
            self.assertIsNotNone(parsed, digit)

    def test_every_care_digit_resolves(self):
        for digit in fields.CARE_TYPES:
            parsed, problems = fields.parse_bill_type(f"1{digit}1")
            self.assertEqual(problems, [], digit)
            self.assertEqual(parsed.care, fields.CARE_TYPES[digit])

    def test_every_frequency_digit_resolves(self):
        for digit in fields.FREQUENCIES:
            parsed, problems = fields.parse_bill_type(f"11{digit}")
            self.assertEqual(problems, [], digit)
            self.assertEqual(parsed.frequency, fields.FREQUENCIES[digit])

    def test_inpatient_care_digits(self):
        for digit in fields.INPATIENT_CARE_TYPES:
            self.assertTrue(fields.is_inpatient(f"1{digit}1"), digit)
        for digit in fields.CARE_TYPES:
            if digit not in fields.INPATIENT_CARE_TYPES:
                self.assertFalse(fields.is_inpatient(f"1{digit}1"), digit)

    def test_hospital_inpatient_reads_as_expected(self):
        parsed, problems = fields.parse_bill_type("111")
        self.assertEqual(problems, [])
        self.assertEqual(parsed.facility, "Hospital")
        self.assertEqual(parsed.care, "Inpatient")
        self.assertEqual(parsed.frequency, "Admit through discharge")

    def test_outpatient_is_not_inpatient(self):
        parsed, _ = fields.parse_bill_type("131")
        self.assertEqual(parsed.care, "Outpatient")
        self.assertFalse(fields.is_inpatient("131"))

    def test_two_digit_bill_type_is_rejected(self):
        parsed, problems = fields.parse_bill_type("11")
        self.assertIsNone(parsed)
        self.assertTrue(any("needs 3 or 4" in problem for problem in problems))

    def test_non_numeric_bill_type_is_rejected(self):
        parsed, problems = fields.parse_bill_type("1X9")
        self.assertIsNone(parsed)
        self.assertTrue(any("not numeric" in problem for problem in problems))

    def test_empty_bill_type_is_rejected(self):
        parsed, problems = fields.parse_bill_type("")
        self.assertIsNone(parsed)
        self.assertTrue(problems)

    def test_digit_nine_reads_as_other(self):
        parsed, problems = fields.parse_bill_type("911")
        self.assertEqual(problems, [])
        self.assertEqual(parsed.facility, "Other")
        parsed, problems = fields.parse_bill_type("191")
        self.assertEqual(problems, [])
        self.assertEqual(parsed.care, "Other")

    def test_four_digit_bill_type_uses_the_first_three(self):
        parsed, problems = fields.parse_bill_type("1111")
        self.assertEqual(problems, [])
        self.assertEqual(parsed.code, "1111")
        self.assertEqual(parsed.facility, "Hospital")
        self.assertEqual(parsed.frequency, "Admit through discharge")

    def test_unknown_frequency_digit_is_rejected(self):
        parsed, problems = fields.parse_bill_type("116")
        self.assertIsNone(parsed)
        self.assertTrue(any("frequency" in problem for problem in problems))

    def test_bill_type_label_survives_whitespace(self):
        parsed, problems = fields.parse_bill_type(" 111 ")
        self.assertEqual(problems, [])
        self.assertEqual(parsed.code, "111")

    def test_facility_and_care_helpers_on_raw_strings(self):
        self.assertEqual(fields.facility_type("111"), "Hospital")
        self.assertEqual(fields.care_type("111"), "Inpatient")
        self.assertEqual(fields.frequency("111"), "Admit through discharge")
        self.assertIsNone(fields.facility_type(""))
        self.assertIsNone(fields.care_type("1"))


class RevenueTests(unittest.TestCase):
    def test_every_known_family_round_trips(self):
        for code in fields.REVENUE_FAMILIES:
            parsed, problems = fields.parse_revenue(code + "1")
            self.assertEqual(problems, [], code)
            self.assertEqual(parsed, code + "1")

    def test_three_digit_code_is_padded(self):
        parsed, problems = fields.parse_revenue("450")
        self.assertEqual(problems, [])
        self.assertEqual(parsed, "0450")

    def test_four_digit_code_is_kept(self):
        self.assertEqual(fields.parse_revenue("0450")[0], "0450")

    def test_empty_code_is_a_problem(self):
        parsed, problems = fields.parse_revenue("")
        self.assertIsNone(parsed)
        self.assertTrue(problems)

    def test_non_numeric_code_is_a_problem(self):
        parsed, problems = fields.parse_revenue("0X99")
        self.assertIsNone(parsed)
        self.assertTrue(any("not numeric" in problem for problem in problems))

    def test_short_code_is_a_problem(self):
        parsed, problems = fields.parse_revenue("26")
        self.assertIsNone(parsed)
        self.assertTrue(any("needs 4" in problem for problem in problems))

    def test_unknown_family_is_a_problem(self):
        unknown = next(code for code in (f"{n:03d}" for n in range(999, -1, -1))
                       if code not in fields.REVENUE_FAMILIES)
        parsed, problems = fields.parse_revenue(unknown + "1")
        self.assertIsNone(parsed)
        self.assertTrue(any("known family" in problem for problem in problems))

    def test_known_family_is_named(self):
        self.assertEqual(fields.revenue_family("0450"), "Emergency room")
        self.assertIsNone(fields.revenue_family(""))

    def test_coded_families_need_a_code(self):
        for code in fields.CODED_FAMILIES:
            self.assertTrue(fields.needs_a_code(code + "1"), code)
        self.assertFalse(fields.needs_a_code("0110"))

    def test_all_revenue_families_is_sorted(self):
        families = fields.all_revenue_families()
        self.assertEqual(families, sorted(families))
        self.assertEqual(len(families), len(fields.REVENUE_FAMILIES))


class PatientStatusTests(unittest.TestCase):
    def test_every_status_code_resolves(self):
        for code in fields.PATIENT_STATUS:
            self.assertIsNotNone(fields.patient_status(code), code)

    def test_unknown_status_is_none(self):
        self.assertIsNone(fields.patient_status("77"))

    def test_status_ignores_whitespace(self):
        self.assertEqual(fields.patient_status(" 01 "), fields.PATIENT_STATUS["01"])

    def test_empty_status_is_none(self):
        self.assertIsNone(fields.patient_status(""))


if __name__ == "__main__":
    unittest.main()
