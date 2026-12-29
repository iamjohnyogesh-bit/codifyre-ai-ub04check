"""The UB-04 facts the checks need: bill types, revenue code ranges, status codes.

This is the working part of the NUBC field set that catches most facility claim
rejections, not the whole data dictionary. Anything the table cannot vouch for
is reported as unknown rather than guessed at.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

# Facility type, the first digit of the bill type.
FACILITY_TYPES: Dict[str, str] = {
    "1": "Hospital",
    "2": "Skilled nursing facility",
    "3": "Home health agency",
    "4": "Religious non-medical health care institution",
    "5": "Intermediate care facility",
    "6": "Clinic or hospital-based outpatient",
    "7": "Comprehensive outpatient rehabilitation facility",
    "8": "Special facility",
    "9": "Other",
}

# Care type, the second digit of the bill type.
CARE_TYPES: Dict[str, str] = {
    "1": "Inpatient",
    "2": "Inpatient or home health, part B",
    "3": "Outpatient",
    "4": "Outpatient, other",
    "5": "Intermediate care level I",
    "6": "Intermediate care level II",
    "7": "Subacute inpatient",
    "8": "Swing bed",
    "9": "Other",
}

# Frequency, the third digit of the bill type.
FREQUENCIES: Dict[str, str] = {
    "0": "Non-payment or zero claim",
    "1": "Admit through discharge",
    "2": "Interim, first claim",
    "3": "Interim, continuing",
    "4": "Interim, last claim",
    "5": "Late charge only",
    "7": "Replacement of prior claim",
    "8": "Void or cancel of prior claim",
    "9": "Final claim, home health or hospice",
}

INPATIENT_CARE_TYPES = ("1", "2", "7", "8")

# Revenue code families, the first three digits of a four-digit code.
REVENUE_FAMILIES: Dict[str, str] = {
    "010": "Room and board, all inclusive",
    "011": "Room and board, private",
    "012": "Room and board, semi-private",
    "013": "Room and board, ward",
    "014": "Room and board, private, deluxe",
    "015": "Room and board, private, other",
    "016": "Room and board, other",
    "017": "Room and board, nursery",
    "018": "Room and board, leave of absence",
    "019": "Room and board, subacute",
    "020": "Intensive care",
    "021": "Coronary care",
    "022": "Special charges",
    "023": "Incremental nursing charge",
    "024": "All inclusive ancillary",
    "025": "Pharmacy",
    "026": "IV therapy",
    "027": "Medical or surgical supplies",
    "028": "Oncology",
    "029": "Durable medical equipment",
    "030": "Laboratory",
    "031": "Laboratory, pathological",
    "032": "Radiology, diagnostic",
    "033": "Radiology, therapeutic",
    "034": "Nuclear medicine",
    "035": "CT scan",
    "036": "Operating room",
    "037": "Anesthesia",
    "038": "Blood",
    "039": "Blood administration",
    "040": "Other imaging",
    "041": "Respiratory services",
    "042": "Physical therapy",
    "043": "Occupational therapy",
    "044": "Speech therapy",
    "045": "Emergency room",
    "046": "Pulmonary function",
    "047": "Audiology",
    "048": "Cardiology",
    "049": "Ambulatory surgical care",
    "050": "Outpatient services",
    "051": "Clinic",
    "052": "Free-standing clinic",
    "053": "Osteopathic services",
    "054": "Ambulance",
    "055": "Skilled nursing",
    "056": "Home health",
    "057": "Home health, IV",
    "058": "Home health, other",
    "059": "Home health, other",
    "060": "Oxygen",
    "061": "Magnetic resonance",
    "062": "Medical or surgical supplies, extension",
    "063": "Pharmacy, extension",
    "064": "IV therapy, extension",
    "065": "Hospice",
    "066": "Respite care",
    "067": "Outpatient special residence",
    "068": "Trauma response",
    "070": "Cast room",
    "071": "Recovery room",
    "072": "Labor room",
    "073": "Labor room, extension",
    "074": "EEG",
    "075": "Gastrointestinal services",
    "076": "Treatment or observation room",
    "077": "Preventive care services",
    "078": "Telemedicine",
    "079": "Lithotripsy",
    "080": "Inpatient renal dialysis",
    "081": "Organ acquisition",
    "082": "Hemodialysis, outpatient",
    "083": "Peritoneal dialysis, outpatient",
    "084": "Continuous ambulatory peritoneal dialysis",
    "085": "Continuous cycling peritoneal dialysis",
    "088": "Miscellaneous",
    "090": "Psychiatric",
    "091": "Psychiatric, extension",
    "092": "Other diagnostic services",
    "093": "Medical rehabilitation day program",
    "094": "Other therapeutic services",
    "095": "Other therapeutic services, extension",
    "096": "Professional fees",
    "097": "Professional fees, extension",
    "098": "Professional fees, extension",
    "099": "Patient convenience items",
}

# Families whose lines normally carry a CPT or HCPCS code.
CODED_FAMILIES = frozenset({
    "025", "026", "027", "028", "029", "030", "031", "032", "033", "034", "035", "036",
    "037", "038", "039", "040", "041", "042", "043", "044", "045", "046", "047", "048",
    "049", "051", "052", "061", "063", "064", "074", "075", "078", "079", "082", "083",
    "084", "085", "090", "091", "092", "094", "095", "096",
})

# Patient discharge status: the two-digit codes a claim actually uses.
PATIENT_STATUS: Dict[str, str] = {
    "01": "Discharged to home or self care",
    "02": "Discharged to another short-term hospital",
    "03": "Discharged to a skilled nursing facility",
    "04": "Discharged to an intermediate care facility",
    "05": "Discharged to another type of institution",
    "06": "Discharged to home under a home health plan",
    "07": "Left against medical advice",
    "20": "Expired",
    "21": "Expired in a medical facility",
    "30": "Still a patient",
    "40": "Expired at home, hospice",
    "41": "Expired in a medical facility, hospice",
    "42": "Expired, place unknown, hospice",
    "43": "Discharged to a federal health care facility",
    "50": "Discharged to a hospice, home",
    "51": "Discharged to a hospice, medical facility",
    "61": "Discharged to a hospital-based Medicare-approved swing bed",
    "62": "Discharged to an inpatient rehabilitation facility",
    "63": "Discharged to a long-term care hospital",
    "64": "Discharged to a nursing facility certified by Medicaid",
    "65": "Discharged to a psychiatric hospital",
    "66": "Discharged to a critical access hospital",
    "69": "Discharged to a designated disaster alternative care site",
    "70": "Discharged to another institution",
    "81": "Discharged to home with a planned readmission",
    "82": "Discharged to a short-term hospital with a planned readmission",
    "83": "Discharged to a skilled nursing facility with a planned readmission",
    "84": "Discharged to an intermediate care facility with a planned readmission",
    "85": "Discharged to another institution with a planned readmission",
    "86": "Discharged to home under a home health plan with a planned readmission",
    "87": "Discharged to a federal facility with a planned readmission",
    "88": "Discharged to a psychiatric hospital with a planned readmission",
    "89": "Discharged to a critical access hospital with a planned readmission",
    "90": "Discharged to a long-term care hospital with a planned readmission",
    "91": "Discharged to a nursing facility with a planned readmission",
    "92": "Discharged to an inpatient rehabilitation facility with a planned readmission",
    "93": "Discharged to a hospital-based swing bed with a planned readmission",
    "94": "Discharged to another health care institution with a planned readmission",
    "95": "Discharged to a hospice with a planned readmission",
}


def facility_type(bill_type: str) -> Optional[str]:
    return FACILITY_TYPES.get((bill_type or "")[:1])


def care_type(bill_type: str) -> Optional[str]:
    return CARE_TYPES.get((bill_type or "")[1:2])


def frequency(bill_type: str) -> Optional[str]:
    return FREQUENCIES.get((bill_type or "")[2:3])


def is_inpatient(bill_type: str) -> bool:
    return (bill_type or "")[1:2] in INPATIENT_CARE_TYPES


def revenue_family(revenue_code: str) -> Optional[str]:
    return REVENUE_FAMILIES.get((revenue_code or "")[:3])


def patient_status(code: str) -> Optional[str]:
    return PATIENT_STATUS.get((code or "").strip())


def needs_a_code(revenue_code: str) -> bool:
    return (revenue_code or "").strip()[:3] in CODED_FAMILIES


@dataclass(frozen=True)
class BillType:
    code: str
    facility: str
    care: str
    frequency: str

    @property
    def label(self) -> str:
        return f"{self.facility}, {self.care.lower()}, {self.frequency.lower()}"


def parse_bill_type(raw: str) -> Tuple[Optional[BillType], List[str]]:
    """Validate a bill type and describe it, or say what is wrong with it."""
    code = (raw or "").strip()
    problems: List[str] = []
    if not code:
        return None, ["bill type is missing"]
    if not code.isdigit():
        problems.append(f"bill type {code!r} is not numeric")
    if len(code) not in (3, 4):
        problems.append(f"bill type has {len(code)} digits, needs 3 or 4")
    if problems:
        return None, problems
    facility = facility_type(code)
    care = care_type(code)
    freq = frequency(code)
    if facility is None:
        problems.append(f"facility type {code[0]} is not a known facility digit")
    if care is None:
        problems.append(f"care type {code[1]} is not a known care digit")
    if freq is None:
        problems.append(f"frequency {code[2]} is not a known frequency code")
    if problems:
        return None, problems
    return BillType(code=code, facility=facility, care=care, frequency=freq), []


def parse_revenue(raw: str) -> Tuple[Optional[str], List[str]]:
    """Revenue codes are four digits. Three digits are left-padded, so 450 reads as 0450."""
    code = (raw or "").strip()
    if not code:
        return None, ["revenue code is missing"]
    if not code.isdigit():
        return None, [f"revenue code {code!r} is not numeric"]
    if len(code) == 3:
        code = code.zfill(4)
    elif len(code) != 4:
        return None, [f"revenue code {code} has {len(code)} digits, needs 4"]
    if revenue_family(code) is None:
        return None, [f"revenue code {code} is not in a known family"]
    return code, []


def all_revenue_families() -> List[Tuple[str, str]]:
    return sorted(REVENUE_FAMILIES.items())
