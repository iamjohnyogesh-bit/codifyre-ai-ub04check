# ub04check

Field checks for a facility claim file, before you drop it on a payer's desk.

A UB-04 is three digits of bill type, four digits of revenue code, a statement period, an admission date and a patient status. Get one of those wrong and the claim comes back as a rejection nobody reads properly for a week. `ub04check` reads a plain CSV of claims, applies the field rules the biller is supposed to apply, and tells you which claim and which line needs fixing.

Built by [Codifyre AI](https://codifyre.ai).

## Why this exists

Most claim scrubs are priced per claim and live behind a login. The rules that catch the cheap mistakes are public and boring: the bill type must parse, the revenue family must exist, the statement period must not end before it starts, an inpatient claim needs an admission date and a patient status, a coded revenue line needs a code, and the claim total must equal the sum of its lines. This tool runs those checks locally, prints the finding with the claim and line it belongs to, and exits non-zero so a script can gate on it.

## Quickstart

```bash
git clone https://github.com/iamjohnyogesh-bit/codifyre-ai-ub04check.git
cd codifyre-ai-ub04check
python -m pip install -e .

# a small file with one of every problem in it
python examples/make_example.py

python -m ub04check examples/claims.csv --as-of 2026-12-29
```

Real output on the generated example file:

```
ub04check 1.0.0  as of 2026-12-29
12 claims, 15 lines, $8,075.00 in charges
8 errors, 8 warnings, 3 clean claims
verdict: fix the errors first

C4  111  Hospital, inpatient, admit through discharge  $900.00
  error   an inpatient claim with no admission date: an inpatient bill type needs an admission date
  error   an inpatient claim with no patient status: an inpatient claim needs a patient status code

C11  111  Hospital, inpatient, admit through discharge  $180.00
  warning the statement period is in the future: statement runs to 2027-01-20, after 2026-12-29
  error   the admission date is after the statement start: admitted 2026-12-20 after the statement starts 2026-12-12

C3  1X9  unknown bill type  $180.00
  error   the bill type does not parse: bill type '1X9' is not numeric
  error   the statement period ends before it starts: statement ends 2026-12-03 before it starts 2026-12-08

C12  111  Hospital, inpatient, admit through discharge  $95.00
  error   the claim total does not equal the sum of the lines: claim total 150.00 does not equal the line sum 95.00
```

Exit codes: `0` no errors, `1` findings at or above `--fail-on`, `2` the file could not be read.

## Input format

One row per revenue line. Claim-level columns repeat on the first row of each claim (or on every row; the first row wins).

| column | needed | example | notes |
| --- | --- | --- | --- |
| `claim_id` | yes | `C1` | your claim or encounter id, groups the rows |
| `bill_type` | yes | `111` | 3 digits: facility, care, frequency |
| `revenue_code` | yes | `0450` | 4 digits, `450` is padded to `0450` |
| `charge` | yes | `640.00` | `$1,234.50` and `(25.00)` are read |
| `statement_from` / `statement_to` | no | `2026-12-01` | `YYYY-MM-DD`, `MM/DD/YYYY`, `MM-DD-YYYY` |
| `admit_date` | inpatient | `2026-12-01` | required when the care digit is inpatient |
| `patient_status` | inpatient | `01` | required when the care digit is inpatient |
| `cpt` | no | `99284` | needed on coded revenue families |
| `units` | no | `1` | blank means 1, `0` is a finding |
| `total` | no | `4830.00` | compared against the sum of the lines |

## What it checks

| rule | severity | what it catches |
| --- | --- | --- |
| `bad_bill_type` | error | not 3 digits, not numeric, unknown facility / care / frequency digit |
| `bad_revenue` | error | not 4 digits, not numeric, not in a known revenue family |
| `bad_date` | error | a date that will not parse |
| `missing_dates` | warning | statement period not given |
| `dates_reversed` | error | statement ends before it starts |
| `future_statement` | warning | statement period runs past `--as-of` |
| `admit_missing` | error | inpatient bill type with no admission date |
| `admit_after_statement` | error | admitted after the statement starts |
| `status_missing` | error | inpatient claim with no patient status |
| `status_unknown` | warning | patient status not a known code |
| `cpt_missing` | warning | coded revenue family (ER, lab, radiology, ...) with no CPT or HCPCS |
| `charge_missing` | warning | line charge is zero or not a number |
| `units_bad` | warning | units zero or negative |
| `duplicate_line` | warning | same revenue code and CPT twice on one claim |
| `total_mismatch` | error | claim total does not equal the line sum |

## Other output

```bash
# machine readable
python -m ub04check claims.csv --format json > findings.json
python -m ub04check claims.csv --format csv  > findings.csv

# a dashboard you can open in a browser or attach to an email
python -m ub04check claims.csv --html dashboard.html

# use it as a gate in a script: fail on warnings too, print nothing on success
python -m ub04check claims.csv --fail-on warning --quiet
```

The dashboard is one self-contained file, light by default with a dark toggle, no network calls except the font.

## What it does not do

- It is not a payer scrubber. It does not know your contract, your fee schedule, NCCI edits, medical necessity or prior auth. A clean file here still needs the payer's own edits.
- It does not decide what a code means clinically. It checks that a code is present where one is normally expected.
- The bill type, revenue family and patient status tables are the standard code lists, not a full payer crosswalk. A local code a payer invented is not in the table and will read as unknown.
- It reads CSV, not the printed UB-04 or an 837 file. If you have an 837, parse it to CSV first.

## Tests

```bash
python -m unittest discover -s tests -t .
```

137 tests, standard library only, no network.

## License

MIT, Copyright (c) 2026 Yogesh Ramasubbu. See [LICENSE](LICENSE).
