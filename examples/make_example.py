"""Write a small claims file with one of every problem ub04check catches.

Run it, then check the file:

    python examples/make_example.py
    python -m ub04check examples/claims.csv --as-of 2026-12-29
"""

from __future__ import annotations

import csv
import pathlib

COLUMNS = [
    "claim_id", "bill_type", "statement_from", "statement_to", "admit_date",
    "patient_status", "revenue_code", "cpt", "charge", "units", "total",
]

# C1 is clean. C2 to C12 each carry one or two problems, in the order a biller
# meets them: wrong bill type, reversed dates, missing admission, unknown
# patient status, a coded revenue line with no code, a duplicated line, and a
# total that does not match the lines.
ROWS = [
    ["C1", "111", "2026-12-01", "2026-12-05", "2026-12-01", "01", "0110", "", "4200.00", "1", "4830.00"],
    ["C1", "111", "", "", "", "", "0250", "99213", "250.00", "1", ""],
    ["C1", "111", "", "", "", "", "0270", "80053", "380.00", "1", ""],

    ["C2", "114", "2026-12-02", "2026-12-02", "2026-12-02", "01", "0450", "99284", "640.00", "1", "640.00"],

    ["C3", "1X9", "2026-12-08", "2026-12-03", "2026-12-08", "01", "0300", "71046", "180.00", "1", "180.00"],

    ["C4", "111", "2026-12-04", "2026-12-06", "", "", "0360", "74177", "900.00", "1", "900.00"],

    ["C5", "111", "2026-12-05", "2026-12-07", "2026-12-05", "77", "0450", "", "520.00", "1", "520.00"],

    ["C6", "111", "2026-12-06", "2026-12-06", "2026-12-06", "01", "0300", "71046", "180.00", "1", "360.00"],
    ["C6", "111", "", "", "", "", "0300", "71046", "180.00", "1", ""],

    ["C7", "111", "2026-12-07", "2026-12-07", "2026-12-07", "01", "0260", "93000", "95.00", "0", "95.00"],

    ["C8", "111", "2026-12-09", "2026-12-09", "2026-12-09", "01", "0X99", "99213", "0", "1", "0"],

    ["C9", "111", "2026-12-10", "not-a-date", "2026-12-10", "01", "0300", "71046", "180.00", "1", "180.00"],

    ["C10", "111", "", "", "2026-12-11", "01", "0260", "93000", "95.00", "1", "95.00"],

    ["C11", "111", "2026-12-12", "2027-01-20", "2026-12-20", "01", "0300", "71046", "180.00", "1", "180.00"],

    ["C12", "111", "2026-12-13", "2026-12-13", "2026-12-13", "01", "0260", "93000", "95.00", "1", "150.00"],
]


def main() -> int:
    target = pathlib.Path(__file__).with_name("claims.csv")
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(ROWS)
    print(f"wrote {target} ({len(ROWS)} lines, {len(set(row[0] for row in ROWS))} claims)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
