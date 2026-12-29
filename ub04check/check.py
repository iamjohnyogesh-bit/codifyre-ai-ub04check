"""Read facility claim lines and find the field mistakes that stop payment."""

from __future__ import annotations

import csv
import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import fields

REQUIRED_COLUMNS = ("claim_id", "bill_type", "revenue_code", "charge")
KNOWN_COLUMNS = ("claim_id", "bill_type", "statement_from", "statement_to", "admit_date",
                 "patient_status", "revenue_code", "cpt", "units", "charge")

ERROR = "error"
WARNING = "warning"
SEVERITIES = (ERROR, WARNING)

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%m-%d-%Y")

RULE_LABEL = {
    "bad_bill_type": "the bill type does not parse",
    "bad_revenue": "the revenue code does not parse",
    "bad_date": "a date that will not parse",
    "missing_dates": "statement dates missing",
    "dates_reversed": "the statement period ends before it starts",
    "future_statement": "the statement period is in the future",
    "admit_missing": "an inpatient claim with no admission date",
    "admit_after_statement": "the admission date is after the statement start",
    "status_missing": "an inpatient claim with no patient status",
    "status_unknown": "the patient status is not a known code",
    "cpt_missing": "a revenue code that normally carries a CPT or HCPCS",
    "charge_missing": "the line has no charge",
    "units_bad": "units are missing or not positive",
    "duplicate_line": "the same revenue code and CPT twice on one claim",
    "total_mismatch": "the claim total does not equal the sum of the lines",
}


class ClaimError(ValueError):
    """Raised when the claim file cannot be read."""


def parse_money(value: str) -> float:
    text = (value or "").strip().replace(",", "").replace("$", "")
    if not text:
        return 0.0
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    return float(text)


def parse_date(value: str) -> dt.date:
    text = (value or "").strip()
    if not text:
        raise ValueError("empty date")
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date {text!r}")


@dataclass(frozen=True)
class Finding:
    severity: str
    rule: str
    message: str

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")

    @property
    def label(self) -> str:
        return RULE_LABEL.get(self.rule, self.rule)


@dataclass
class Line:
    claim_id: str
    bill_type: str
    revenue_code: str
    cpt: str
    charge: float
    units: float
    row_number: int
    findings: List[Finding] = field(default_factory=list)

    @property
    def errors(self) -> List[Finding]:
        return [item for item in self.findings if item.severity == ERROR]

    @property
    def warnings(self) -> List[Finding]:
        return [item for item in self.findings if item.severity == WARNING]

    @property
    def clean(self) -> bool:
        return not self.findings

    @property
    def label(self) -> str:
        return f"{self.revenue_code}{' ' + self.cpt if self.cpt else ''}"


@dataclass
class Claim:
    claim_id: str
    bill_type: str
    statement_from: Optional[dt.date] = None
    statement_to: Optional[dt.date] = None
    admit_date: Optional[dt.date] = None
    patient_status: str = ""
    total: Optional[float] = None
    lines: List[Line] = field(default_factory=list)
    findings: List[Finding] = field(default_factory=list)

    @property
    def errors(self) -> List[Finding]:
        return [item for item in self.findings if item.severity == ERROR]

    @property
    def warnings(self) -> List[Finding]:
        return [item for item in self.findings if item.severity == WARNING]

    @property
    def charges(self) -> float:
        return round(sum(line.charge for line in self.lines), 2)

    @property
    def clean(self) -> bool:
        return not self.errors

    def bill_type_label(self) -> str:
        parsed, _ = fields.parse_bill_type(self.bill_type)
        return parsed.label if parsed else "unknown bill type"


@dataclass
class Report:
    claims: List[Claim] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    as_of: dt.date = field(default_factory=dt.date.today)

    def counts(self) -> Dict[str, int]:
        counts = Counter()
        for claim in self.claims:
            for finding in claim.findings:
                counts[finding.severity] += 1
            for line in claim.lines:
                for finding in line.findings:
                    counts[finding.severity] += 1
        return dict(counts)

    def by_rule(self) -> List[Tuple[str, str, int]]:
        counts: Counter = Counter()
        severity: Dict[str, str] = {}
        for claim in self.claims:
            for finding in claim.findings + [f for line in claim.lines for f in line.findings]:
                counts[finding.rule] += 1
                severity[finding.rule] = finding.severity
        return sorted(((rule, severity[rule], count) for rule, count in counts.items()),
                      key=lambda row: (-row[2], row[0]))

    def clean_claims(self) -> List[Claim]:
        return [claim for claim in self.claims if claim.clean and all(line.clean for line in claim.lines)]

    def claims_with(self, severity: str) -> List[Claim]:
        return [claim for claim in self.claims
                if any(f.severity == severity for f in claim.findings)
                or any(f.severity == severity for line in claim.lines for f in line.findings)]

    def ready(self) -> bool:
        return not self.claims_with(ERROR)

    def total_charges(self) -> float:
        return round(sum(claim.charges for claim in self.claims), 2)

    def sorted_claims(self) -> List[Claim]:
        return sorted(
            self.claims,
            key=lambda claim: (
                0 if claim.errors or any(line.errors for line in claim.lines) else
                (1 if claim.warnings or any(line.warnings for line in claim.lines) else 2),
                -claim.charges,
                claim.claim_id,
            ),
        )


def read_rows(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ClaimError(f"{path} is empty")
        names = [name.strip().lower() for name in reader.fieldnames]
        missing = [name for name in REQUIRED_COLUMNS if name not in names]
        if missing:
            raise ClaimError(
                f"{path} is missing column(s): {', '.join(missing)}. "
                f"Needed at least: {', '.join(REQUIRED_COLUMNS)}. Useful: {', '.join(KNOWN_COLUMNS)}"
            )
        rows = []
        for raw in reader:
            row = {}
            for key, value in raw.items():
                if isinstance(value, list):
                    value = " ".join(part for part in value if part)
                row[(key or "").strip().lower()] = value or ""
            if not any(value.strip() for value in row.values()):
                continue
            rows.append(row)
        return rows


def _optional_date(value: str, label: str, findings: List[Finding]) -> Optional[dt.date]:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return parse_date(text)
    except ValueError:
        findings.append(Finding(ERROR, "bad_date", f"{label} {text!r} is not a date"))
        return None


def build_claim(claim_id: str, rows: Sequence[Dict[str, str]], as_of: dt.date) -> Claim:
    first = rows[0]
    claim = Claim(claim_id=claim_id, bill_type=(first.get("bill_type") or "").strip())

    parsed, problems = fields.parse_bill_type(claim.bill_type)
    for problem in problems:
        claim.findings.append(Finding(ERROR, "bad_bill_type", problem))

    claim.statement_from = _optional_date(first.get("statement_from", ""), "statement_from", claim.findings)
    claim.statement_to = _optional_date(first.get("statement_to", ""), "statement_to", claim.findings)
    claim.admit_date = _optional_date(first.get("admit_date", ""), "admit_date", claim.findings)
    claim.patient_status = (first.get("patient_status") or "").strip()

    if claim.statement_from is None or claim.statement_to is None:
        claim.findings.append(Finding(WARNING, "missing_dates", "statement_from and statement_to are both needed"))
    else:
        if claim.statement_to < claim.statement_from:
            claim.findings.append(Finding(
                ERROR, "dates_reversed",
                f"statement ends {claim.statement_to.isoformat()} before it starts {claim.statement_from.isoformat()}",
            ))
        if claim.statement_to > as_of:
            claim.findings.append(Finding(
                WARNING, "future_statement",
                f"statement runs to {claim.statement_to.isoformat()}, after {as_of.isoformat()}",
            ))

    inpatient = fields.is_inpatient(claim.bill_type)
    if inpatient and claim.admit_date is None:
        claim.findings.append(Finding(ERROR, "admit_missing", "an inpatient bill type needs an admission date"))
    if claim.admit_date and claim.statement_from and claim.admit_date > claim.statement_from:
        claim.findings.append(Finding(
            ERROR, "admit_after_statement",
            f"admitted {claim.admit_date.isoformat()} after the statement starts {claim.statement_from.isoformat()}",
        ))
    if inpatient and not claim.patient_status:
        claim.findings.append(Finding(ERROR, "status_missing", "an inpatient claim needs a patient status code"))
    elif claim.patient_status and fields.patient_status(claim.patient_status) is None:
        claim.findings.append(Finding(
            WARNING, "status_unknown", f"patient status {claim.patient_status!r} is not a known code",
        ))

    total_raw = (first.get("total") or "").strip()
    if total_raw:
        try:
            claim.total = parse_money(total_raw)
        except ValueError:
            claim.findings.append(Finding(ERROR, "total_mismatch", f"claim total {total_raw!r} is not a number"))

    seen: Counter = Counter()
    for row in rows:
        findings: List[Finding] = []
        revenue, revenue_problems = fields.parse_revenue(row.get("revenue_code", ""))
        for problem in revenue_problems:
            findings.append(Finding(ERROR, "bad_revenue", problem))
        cpt = (row.get("cpt") or "").strip().upper()
        try:
            charge = parse_money(row.get("charge", ""))
        except ValueError:
            findings.append(Finding(ERROR, "charge_missing", f"charge {row.get('charge')!r} is not a number"))
            charge = 0.0
        units_raw = (row.get("units") or "").strip()
        if not units_raw:
            units = 1.0
        else:
            try:
                units = parse_money(units_raw)
            except ValueError:
                findings.append(Finding(WARNING, "units_bad", f"units {row.get('units')!r} is not a number"))
                units = 1.0

        if revenue and fields.needs_a_code(revenue) and not cpt:
            findings.append(Finding(
                WARNING, "cpt_missing",
                f"{revenue} ({fields.revenue_family(revenue)}) normally carries a CPT or HCPCS code",
            ))
        if charge == 0:
            findings.append(Finding(WARNING, "charge_missing", "the line has no charge"))
        if units <= 0:
            findings.append(Finding(WARNING, "units_bad", "units should be a positive number"))

        line = Line(
            claim_id=claim_id,
            bill_type=claim.bill_type,
            revenue_code=revenue or (row.get("revenue_code") or "").strip(),
            cpt=cpt,
            charge=charge,
            units=units,
            row_number=0,
            findings=findings,
        )
        key = (line.revenue_code, line.cpt)
        seen[key] += 1
        if seen[key] == 2:
            line.findings.append(Finding(
                WARNING, "duplicate_line",
                f"{line.revenue_code}{' ' + cpt if cpt else ''} appears more than once on this claim",
            ))
        claim.lines.append(line)

    if claim.total is not None and round(abs(claim.total - claim.charges), 2) > 0.01:
        claim.findings.append(Finding(
            ERROR, "total_mismatch",
            f"claim total {claim.total:,.2f} does not equal the line sum {claim.charges:,.2f}",
        ))
    return claim


def build_report(rows: Sequence[Dict[str, str]], as_of: Optional[dt.date] = None) -> Report:
    as_of = as_of or dt.date.today()
    report = Report(as_of=as_of)
    grouped: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for index, row in enumerate(rows, start=2):
        claim_id = (row.get("claim_id") or "").strip()
        if not claim_id:
            report.problems.append(f"row {index}: no claim_id")
            continue
        grouped[claim_id].append(row)
    for claim_id in sorted(grouped):
        report.claims.append(build_claim(claim_id, grouped[claim_id], as_of))
    return report
