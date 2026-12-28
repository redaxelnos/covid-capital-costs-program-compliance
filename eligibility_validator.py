"""
COVID-19 Capital Costs Tax Credit - Eligibility Validation Engine & Batch CLI
Author: Alexander Morrison

Description:
This module provides a reusable compliance validation engine and batch CLI runner
for screening COVID-19 Capital Costs Tax Credit applications against externalized
statutory rule configurations (defaulting to NY ESD guidelines) and exporting
structured CSV and JSON audit records.
"""

import argparse
import datetime
import json
from pathlib import Path
import csv
import datetime
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

# --- Default Statutory Parameters (Backwards-compatible module constants) ---
DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "config" / "ny_esd_rules.json"
DEFAULT_RULE_VERSION = "ny-esd-1.0.0"
PROGRAM_START_DATE = datetime.date(2021, 1, 1)
PROGRAM_END_DATE = datetime.date(2022, 12, 31)
MAX_FULL_TIME_EMPLOYEES = 100
MAX_GROSS_RECEIPTS = 2500000.00  # $2.5 Million
MIN_QUALIFYING_EXPENSE = 2000.00

DEFAULT_SAMPLE_INPUT = Path(__file__).resolve().parent / "data" / "sample_applications.json"
STATUS_ORDER = ("Approved", "Manual Review", "Denied")

STATUS_APPROVED = "Approved"
STATUS_DENIED = "Denied"
STATUS_MANUAL_REVIEW = "Manual Review"
_STATUS_PRIORITY = {
    "Approved": 0,
    "Manual Review": 1,
    "Denied": 2,
}

SAMPLE_APPLICATION = {
    "business_name": "Main Street Cafe LLC",
    "nys_registered_business": True,
    "fte_count": 12,
    "gross_receipts": 850000.00,
    "expenses": [
        {
            "description": "HVAC Air Purifier Installation",
            "amount": 3500.00,
            "date": "2021-08-15",
        },
        {
            "description": "Outdoor Dining Structural Setup",
            "amount": 5000.00,
            "date": "2021-04-10",
        },
    ],
}


def _escalate_status(current, candidate):
    """Enforce strict decision precedence: Denied > Manual Review > Approved."""
    if _STATUS_PRIORITY[candidate] > _STATUS_PRIORITY[current]:
        return candidate
    return current


def _is_valid_non_negative_number(value):
    """Return True if value is a finite, non-negative int or float (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return not (math.isnan(value) or math.isinf(value) or value < 0)


def _parse_iso_date(value):
    """Parse a strict YYYY-MM-DD date string, returning None if malformed."""
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        parsed = datetime.datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
    if parsed.strftime("%Y-%m-%d") != value:
        return None
    return parsed


def _validate_numeric_limit(applicant_data, field, max_value, limit_message, reasons):
    """Validate presence, type, non-negativity, and upper statutory bound."""
    if field not in applicant_data:
        reasons.append(f"Missing required field: '{field}'.")
        return "Denied"
    value = applicant_data[field]
    if not _is_valid_non_negative_number(value):
        reasons.append(f"Field '{field}' must be a non-negative number.")
        return "Denied"
    if value > max_value:
        reasons.append(limit_message)
        return "Denied"
    return "Approved"


def _validate_nys_registration(applicant_data, reasons):
    """Validate that nys_registered_business is present, boolean, and True."""
    if "nys_registered_business" not in applicant_data:
        reasons.append("Missing required field: 'nys_registered_business'.")
        return "Denied"
    registered = applicant_data["nys_registered_business"]
    if not isinstance(registered, bool):
        reasons.append("Field 'nys_registered_business' must be a boolean.")
        return "Denied"
    if not registered:
        reasons.append("Applicant must be a registered business operating in New York State.")
        return "Denied"
    return "Approved"


def _validate_expense_description(expense, index, reasons):
    """Validate an expense item's description and return (status, label)."""
    fallback = f"item #{index + 1}"
    if "description" not in expense:
        reasons.append(f"Expense at index {index} is missing required field: 'description'.")
        return "Denied", fallback
    description = expense["description"]
    if not isinstance(description, str) or not description.strip():
        reasons.append(f"Expense at index {index} field 'description' must be a non-empty string.")
        return "Denied", fallback
    return "Approved", description.strip()


def _validate_expense_amount(expense, index, label, reasons):
    """Validate an expense item's amount and return (status, valid_amount_or_none)."""
    if "amount" not in expense:
        reasons.append(f"Expense '{label}' (index {index}) is missing required field: 'amount'.")
        return "Denied", None
    amount = expense["amount"]
    if not _is_valid_non_negative_number(amount):
        reasons.append(f"Expense '{label}' (index {index}) field 'amount' must be a non-negative number.")
        return "Denied", None
    return "Approved", float(amount)


def _validate_expense_date(expense, index, label, reasons):
    """Validate an expense item's date and return (status, is_in_window)."""
    if "date" not in expense:
        reasons.append(f"Expense '{label}' (index {index}) is missing required field: 'date'.")
        return "Denied", False
    exp_date = _parse_iso_date(expense["date"])
    if exp_date is None:
        reasons.append(
            f"Expense '{label}' (index {index}) has invalid date "
            f"'{expense['date']}'; expected YYYY-MM-DD."
        )
        return "Denied", False
    if not (PROGRAM_START_DATE <= exp_date <= PROGRAM_END_DATE):
        reasons.append(f"Expense '{label}' dated {exp_date} is outside the statutory timeframe.")
        return "Manual Review", False
    return "Approved", True


def _validate_expense_item(expense, index, reasons):
    """Validate a single expense entry and return (status, eligible_amount)."""
    if not isinstance(expense, dict):
        reasons.append(f"Expense at index {index} must be a JSON object.")
        return "Denied", 0.0

    desc_status, label = _validate_expense_description(expense, index, reasons)
    amt_status, amount = _validate_expense_amount(expense, index, label, reasons)
    date_status, in_window = _validate_expense_date(expense, index, label, reasons)

    item_status = _escalate_status(desc_status, amt_status)
    item_status = _escalate_status(item_status, date_status)

    if item_status == "Approved" and amount is not None and in_window:
        return item_status, amount
    return item_status, 0.0


def _validate_expenses(applicant_data, reasons):
    """Validate the expenses list, returning (status, eligible_total)."""
    if "expenses" not in applicant_data:
        reasons.append("Missing required field: 'expenses'.")
        return "Denied", 0.0

    expenses = applicant_data["expenses"]
    if not isinstance(expenses, list):
        reasons.append("Field 'expenses' must be a list.")
        return "Denied", 0.0

    status = "Approved"
    eligible_expenses = 0.0
    for index, expense in enumerate(expenses):
        item_status, item_eligible = _validate_expense_item(expense, index, reasons)
        status = _escalate_status(status, item_status)
        eligible_expenses += item_eligible

    if eligible_expenses < MIN_QUALIFYING_EXPENSE:
        status = _escalate_status(status, "Denied")
        reasons.append(
            f"Total qualifying expenses (${eligible_expenses:,.2f}) are below the "
            f"${MIN_QUALIFYING_EXPENSE:,.2f} minimum."
        )

    return status, eligible_expenses


OUTCOME_PASS = "pass"
OUTCOME_FAIL = "fail"
OUTCOME_MANUAL_REVIEW = "manual_review"

AUDIT_CSV_COLUMNS = [
    "applicant_id",
    "business_name",
    "status",
    "calculated_eligible_expenses",
    "rule_fte_limit",
    "rule_gross_receipts_limit",
    "rule_min_qualifying_expense",
    "rule_expense_date_range",
    "rule_nys_registration",
    "reasons",
    "rule_version",
    "evaluated_at_utc",
]

REQUIRED_RULE_KEYS = (
    "rule_version",
    "program_start_date",
    "program_end_date",
    "max_full_time_employees",
    "max_gross_receipts",
    "min_qualifying_expense",
)


class RuleConfigError(ValueError):
    """Raised when a statutory rule configuration file is missing or invalid."""


class BatchInputError(ValueError):
    """Raised when a batch input file cannot be read or parsed."""


@dataclass(frozen=True)
class RuleConfig:
    """Validated statutory threshold configuration for a screening run."""

    rule_version: str
    program_start_date: datetime.date
    program_end_date: datetime.date
    max_full_time_employees: int
    max_gross_receipts: float
    min_qualifying_expense: float
    program_name: str = "NY ESD COVID-19 Capital Costs Tax Credit Program"


def _format_utc_timestamp(dt: Optional[datetime.datetime] = None) -> str:
    """Return an ISO-8601 UTC timestamp string (e.g., 2026-12-28T18:30:00Z)."""
    current = dt if dt is not None else datetime.datetime.now(datetime.timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=datetime.timezone.utc)
    else:
        current = current.astimezone(datetime.timezone.utc)
    return current.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso_date(value: Any) -> Optional[datetime.date]:
    """Parse a strict YYYY-MM-DD date string or date object; return None if invalid."""
    if isinstance(value, datetime.datetime):
        return None
    if isinstance(value, datetime.date):
        return value
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if len(cleaned) != 10:
        return None
    try:
        return datetime.datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_non_negative_int(value: Any) -> Optional[int]:
    """Parse a non-negative integer (rejecting booleans and fractional floats)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned or not cleaned.isdigit():
            return None
        return int(cleaned)
    return None


def _parse_non_negative_float(value: Any) -> Optional[float]:
    """Parse a finite non-negative float (rejecting booleans, NaN, and Inf)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
    elif isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        try:
            parsed = float(cleaned)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(parsed) or parsed < 0:
        return None
    return parsed


def _parse_bool(value: Any) -> Optional[bool]:
    """Parse a boolean or standard CSV boolean string."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("true", "yes", "1", "y"):
            return True
        if normalized in ("false", "no", "0", "n"):
            return False
    return None


def parse_rules_dict(raw_rules: Any) -> RuleConfig:
    """Validate a raw dictionary of statutory rules and return a RuleConfig."""
    if not isinstance(raw_rules, dict):
        raise RuleConfigError("Rule configuration must be a JSON object.")

    missing = [key for key in REQUIRED_RULE_KEYS if key not in raw_rules]
    if missing:
        raise RuleConfigError(
            f"Rule configuration is missing required key(s): {', '.join(missing)}."
        )

    rule_version = raw_rules["rule_version"]
    if not isinstance(rule_version, str) or not rule_version.strip():
        raise RuleConfigError("Rule 'rule_version' must be a non-empty string.")

    start_date = _parse_iso_date(raw_rules["program_start_date"])
    if start_date is None:
        raise RuleConfigError("Rule 'program_start_date' must be a valid YYYY-MM-DD date.")

    end_date = _parse_iso_date(raw_rules["program_end_date"])
    if end_date is None:
        raise RuleConfigError("Rule 'program_end_date' must be a valid YYYY-MM-DD date.")

    if start_date > end_date:
        raise RuleConfigError(
            f"Rule 'program_start_date' ({start_date}) cannot be after 'program_end_date' ({end_date})."
        )

    max_fte = _parse_non_negative_int(raw_rules["max_full_time_employees"])
    if max_fte is None or isinstance(raw_rules["max_full_time_employees"], str):
        raise RuleConfigError("Rule 'max_full_time_employees' must be a non-negative integer.")

    max_receipts = _parse_non_negative_float(raw_rules["max_gross_receipts"])
    if max_receipts is None or isinstance(raw_rules["max_gross_receipts"], str):
        raise RuleConfigError("Rule 'max_gross_receipts' must be a non-negative number.")

    min_expense = _parse_non_negative_float(raw_rules["min_qualifying_expense"])
    if min_expense is None or isinstance(raw_rules["min_qualifying_expense"], str):
        raise RuleConfigError("Rule 'min_qualifying_expense' must be a non-negative number.")

    program_name = raw_rules.get("program_name", "NY ESD COVID-19 Capital Costs Tax Credit Program")
    if not isinstance(program_name, str) or not program_name.strip():
        raise RuleConfigError("Rule 'program_name' must be a non-empty string if provided.")

    return RuleConfig(
        rule_version=rule_version.strip(),
        program_start_date=start_date,
        program_end_date=end_date,
        max_full_time_employees=max_fte,
        max_gross_receipts=max_receipts,
        min_qualifying_expense=min_expense,
        program_name=program_name.strip(),
    )


def load_rules(rules_path: Optional[Union[str, Path]] = None) -> RuleConfig:
    """Load and validate a statutory rule configuration JSON file."""
    path = Path(rules_path) if rules_path is not None else DEFAULT_RULES_PATH
    if not path.is_file():
        raise RuleConfigError(f"Rule configuration file not found: {path}")
    try:
        raw_text = path.read_text(encoding="utf-8")
        raw_data = json.loads(raw_text)
    except OSError as exc:
        raise RuleConfigError(f"Unable to read rule configuration file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise RuleConfigError(f"Invalid JSON in rule configuration file '{path}': {exc}") from exc
    return parse_rules_dict(raw_data)


def get_default_rules() -> RuleConfig:
    """Return the default NY ESD rule configuration from disk or built-in constants."""
    if DEFAULT_RULES_PATH.is_file():
        return load_rules(DEFAULT_RULES_PATH)
    return RuleConfig(
        rule_version=DEFAULT_RULE_VERSION,
        program_start_date=PROGRAM_START_DATE,
        program_end_date=PROGRAM_END_DATE,
        max_full_time_employees=MAX_FULL_TIME_EMPLOYEES,
        max_gross_receipts=MAX_GROSS_RECEIPTS,
        min_qualifying_expense=MIN_QUALIFYING_EXPENSE,
    )


def _coerce_rules(rules: Optional[Union[RuleConfig, Dict[str, Any]]]) -> RuleConfig:
    """Coerce None, dict, or RuleConfig into a validated RuleConfig."""
    if rules is None:
        return get_default_rules()
    if isinstance(rules, RuleConfig):
        return rules
    if isinstance(rules, dict):
        return parse_rules_dict(rules)
    raise RuleConfigError("Parameter 'rules' must be a RuleConfig, dict, or None.")


def _extract_applicant_id(applicant_data: Dict[str, Any]) -> str:
    """Extract a clean applicant identifier string without exposing PII."""
    raw_id = applicant_data.get("applicant_id")
    if raw_id is None or str(raw_id).strip() == "":
        raw_id = applicant_data.get("id")
    if raw_id is None or str(raw_id).strip() == "":
        return "UNASSIGNED"
    return str(raw_id).strip()


def _extract_business_name(applicant_data: Dict[str, Any], reasons: List[str]) -> Tuple[str, bool]:
    """Validate required business_name; return (display_name, needs_manual_review)."""
    raw_name = applicant_data.get("business_name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        reasons.append("Missing or invalid required field 'business_name'.")
        return "Unknown Business", True
    return raw_name.strip(), False


def _evaluate_fte(applicant_data: Dict[str, Any], rules: RuleConfig, reasons: List[str]) -> str:
    """Evaluate Rule 1: Full-time employee count threshold."""
    if "fte_count" not in applicant_data:
        reasons.append("Missing required field 'fte_count'.")
        return OUTCOME_MANUAL_REVIEW
    fte_count = _parse_non_negative_int(applicant_data["fte_count"])
    if fte_count is None:
        reasons.append(
            f"Invalid 'fte_count' value ({applicant_data['fte_count']!r}): "
            "expected a non-negative integer."
        )
        return OUTCOME_MANUAL_REVIEW
    if fte_count > rules.max_full_time_employees:
        reasons.append(f"Exceeds maximum FTE limit of {rules.max_full_time_employees}.")
        return OUTCOME_FAIL
    return OUTCOME_PASS


def _evaluate_gross_receipts(
    applicant_data: Dict[str, Any], rules: RuleConfig, reasons: List[str]
) -> str:
    """Evaluate Rule 2: Gross receipts cap."""
    if "gross_receipts" not in applicant_data:
        reasons.append("Missing required field 'gross_receipts'.")
        return OUTCOME_MANUAL_REVIEW
    receipts = _parse_non_negative_float(applicant_data["gross_receipts"])
    if receipts is None:
        reasons.append(
            f"Invalid 'gross_receipts' value ({applicant_data['gross_receipts']!r}): "
            "expected a non-negative number."
        )
        return OUTCOME_MANUAL_REVIEW
    if receipts > rules.max_gross_receipts:
        reasons.append(f"Exceeds gross receipts limit of ${rules.max_gross_receipts:,.2f}.")
        return OUTCOME_FAIL
    return OUTCOME_PASS


def _evaluate_nys_registration(applicant_data: Dict[str, Any], reasons: List[str]) -> str:
    """Evaluate Rule 5: NYS business registration requirement."""
    if "nys_registered_business" not in applicant_data:
        reasons.append("Missing required field 'nys_registered_business'.")
        return OUTCOME_MANUAL_REVIEW
    registered = _parse_bool(applicant_data["nys_registered_business"])
    if registered is None:
        reasons.append(
            f"Invalid 'nys_registered_business' value "
            f"({applicant_data['nys_registered_business']!r}): expected a boolean."
        )
        return OUTCOME_MANUAL_REVIEW
    if not registered:
        reasons.append("Applicant must be a registered business operating in New York State.")
        return OUTCOME_FAIL
    return OUTCOME_PASS


def _validate_single_expense(
    expense: Any,
    index: int,
    rules: RuleConfig,
    reasons: List[str],
) -> Tuple[Optional[float], bool]:
    """Validate one expense item; return (valid_amount_or_None, date_needs_review)."""
    label = f"Expense #{index + 1}"
    if not isinstance(expense, dict):
        reasons.append(f"{label} must be an object with 'amount' and 'date'.")
        return None, True

    raw_desc = expense.get("description")
    desc = raw_desc.strip() if isinstance(raw_desc, str) and raw_desc.strip() else label

    amount = _parse_non_negative_float(expense.get("amount"))
    if amount is None:
        reasons.append(
            f"Expense '{desc}' has invalid or missing amount ({expense.get('amount')!r})."
        )

    raw_date = expense.get("date")
    exp_date = _parse_iso_date(raw_date)
    date_review = False
    if exp_date is None:
        date_review = True
        reasons.append(
            f"Expense '{desc}' has invalid or missing date ({raw_date!r}); expected YYYY-MM-DD."
        )
    elif not (rules.program_start_date <= exp_date <= rules.program_end_date):
        date_review = True
        reasons.append(
            f"Expense '{desc}' dated {exp_date} is outside the statutory timeframe "
            f"({rules.program_start_date} to {rules.program_end_date})."
        )

    return amount, date_review


def _evaluate_expenses(
    applicant_data: Dict[str, Any], rules: RuleConfig, reasons: List[str]
) -> Tuple[float, str, str]:
    """Evaluate Rules 3 & 4: Minimum qualifying expenses and expense date compliance."""
    if "expenses" not in applicant_data or not isinstance(applicant_data["expenses"], list):
        reasons.append("Missing or invalid required field 'expenses' (expected a list).")
        return 0.0, OUTCOME_MANUAL_REVIEW, OUTCOME_MANUAL_REVIEW

    total_expenses = 0.0
    has_invalid_amount = False
    has_date_review = False

    for idx, expense in enumerate(applicant_data["expenses"]):
        amount, date_review = _validate_single_expense(expense, idx, rules, reasons)
        if amount is None:
            has_invalid_amount = True
        else:
            total_expenses += amount
        if date_review:
            has_date_review = True

    total_expenses = round(total_expenses, 2)
    date_outcome = OUTCOME_MANUAL_REVIEW if has_date_review else OUTCOME_PASS

    if has_invalid_amount:
        min_outcome = OUTCOME_MANUAL_REVIEW
    elif total_expenses < rules.min_qualifying_expense:
        reasons.append(
            f"Total qualifying expenses (${total_expenses:,.2f}) are below the "
            f"${rules.min_qualifying_expense:,.2f} minimum."
        )
        min_outcome = OUTCOME_FAIL
    else:
        min_outcome = OUTCOME_PASS

    return total_expenses, min_outcome, date_outcome


def _resolve_status(rule_results: Dict[str, str], has_field_review_flag: bool) -> str:
    """Resolve final status with deterministic precedence: Denied > Manual Review > Approved."""
    outcomes = set(rule_results.values())
    if OUTCOME_FAIL in outcomes:
        return STATUS_DENIED
    if has_field_review_flag or OUTCOME_MANUAL_REVIEW in outcomes:
        return STATUS_MANUAL_REVIEW
    return STATUS_APPROVED


def validate_application(
    applicant_data: Any,
    rules: Optional[Union[RuleConfig, Dict[str, Any]]] = None,
    evaluated_at: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """
    Evaluate an applicant record against statutory program compliance rules.

    Args:
        applicant_data: Application payload dictionary.
        rules: Optional RuleConfig or dict overriding default NY ESD thresholds.
        evaluated_at: Optional UTC datetime override for deterministic testing.

    Returns:
        Structured decision record containing applicant_id, business_name, status,
        calculated_eligible_expenses, per-rule outcomes, reasons, rule_version,
        and evaluated_at_utc.
    """
    active_rules = _coerce_rules(rules)
    timestamp_utc = _format_utc_timestamp(evaluated_at)
        dict: Status ('Approved', 'Denied', 'Manual Review'), reasons, and
            calculated_eligible_expenses.
    """
    if not isinstance(applicant_data, dict):
        return {
            "status": "Denied",
            "reasons": ["Application payload must be a JSON object."],
            "calculated_eligible_expenses": 0.0,
        }

    reasons = []
    status = "Approved"

    # 1. Check Business Size (Employee Count)
    fte_status = _validate_numeric_limit(
        applicant_data,
        "fte_count",
        MAX_FULL_TIME_EMPLOYEES,
        f"Exceeds maximum FTE limit of {MAX_FULL_TIME_EMPLOYEES}.",
        reasons,
    )
    status = _escalate_status(status, fte_status)

    # 2. Check Gross Receipts Limit
    receipts_status = _validate_numeric_limit(
        applicant_data,
        "gross_receipts",
        MAX_GROSS_RECEIPTS,
        f"Exceeds gross receipts limit of ${MAX_GROSS_RECEIPTS:,.2f}.",
        reasons,
    )
    status = _escalate_status(status, receipts_status)

    # 3 & 4. Check Qualifying Expenses & Expense Date Range Compliance
    expenses_status, eligible_expenses = _validate_expenses(applicant_data, reasons)
    status = _escalate_status(status, expenses_status)

    # 5. Require NYS Business Registration (State Compliance)
    nys_status = _validate_nys_registration(applicant_data, reasons)
    status = _escalate_status(status, nys_status)
    if applicant_data.get("fte_count", 0) > MAX_FULL_TIME_EMPLOYEES:
        status = "Denied"
        reasons.append(f"Exceeds maximum FTE limit of {MAX_FULL_TIME_EMPLOYEES}.")

    # 2. Check Gross Receipts Limit
    if applicant_data.get("gross_receipts", 0.0) > MAX_GROSS_RECEIPTS:
        status = "Denied"
        reasons.append(f"Exceeds gross receipts limit of ${MAX_GROSS_RECEIPTS:,.2f}.")

    # 3. Check Qualifying Expenses
    total_expenses = sum(item["amount"] for item in applicant_data.get("expenses", []))
    if total_expenses < MIN_QUALIFYING_EXPENSE:
        status = "Denied"
        reasons.append(
            f"Total qualifying expenses (${total_expenses:,.2f}) are below the "
            f"${MIN_QUALIFYING_EXPENSE:,.2f} minimum."
            f"Total qualifying expenses (${total_expenses:,.2f}) are below "
            f"the ${MIN_QUALIFYING_EXPENSE:,.2f} minimum."
        )

    if not isinstance(applicant_data, dict):
        return {
            "applicant_id": "UNASSIGNED",
            "business_name": "Unknown Business",
            "status": STATUS_MANUAL_REVIEW,
            "calculated_eligible_expenses": 0.0,
            "rule_results": {
                "fte_limit": OUTCOME_MANUAL_REVIEW,
                "gross_receipts_limit": OUTCOME_MANUAL_REVIEW,
                "min_qualifying_expense": OUTCOME_MANUAL_REVIEW,
                "expense_date_range": OUTCOME_MANUAL_REVIEW,
                "nys_registration": OUTCOME_MANUAL_REVIEW,
            },
            "reasons": ["Application record must be a valid object/dictionary."],
            "rule_version": active_rules.rule_version,
            "evaluated_at_utc": timestamp_utc,
        }

    reasons: List[str] = []
    applicant_id = _extract_applicant_id(applicant_data)
    business_name, name_needs_review = _extract_business_name(applicant_data, reasons)

    fte_outcome = _evaluate_fte(applicant_data, active_rules, reasons)
    receipts_outcome = _evaluate_gross_receipts(applicant_data, active_rules, reasons)
    total_expenses, min_expense_outcome, date_outcome = _evaluate_expenses(
        applicant_data, active_rules, reasons
    )
    nys_outcome = _evaluate_nys_registration(applicant_data, reasons)

    rule_results = {
        "fte_limit": fte_outcome,
        "gross_receipts_limit": receipts_outcome,
        "min_qualifying_expense": min_expense_outcome,
        "expense_date_range": date_outcome,
        "nys_registration": nys_outcome,
    }
    status = _resolve_status(rule_results, name_needs_review)

    return {
        "applicant_id": applicant_id,
        "business_name": business_name,
        "status": status,
        "calculated_eligible_expenses": total_expenses if status != STATUS_DENIED else 0.0,
        "rule_results": rule_results,
        "reasons": reasons,
        "rule_version": active_rules.rule_version,
        "evaluated_at_utc": timestamp_utc,
        "calculated_eligible_expenses": float(eligible_expenses) if status != "Denied" else 0.0,
    }


def load_applications(input_path):
    """Load one or more applicant records from a JSON file."""
    path = Path(input_path)
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return payload
    raise ValueError("Input JSON must be an applicant object or a list of applicant objects.")


def evaluate_batch(applications):
    """Evaluate a sequence of applicant payloads and aggregate summary metrics."""
    status_counts = dict.fromkeys(STATUS_ORDER, 0)
    results = []
    total_eligible_expenses = 0.0

    for index, applicant in enumerate(applications, start=1):
        evaluation = validate_application(applicant)
        status = evaluation["status"]
        status_counts[status] = status_counts.get(status, 0) + 1
        total_eligible_expenses += evaluation["calculated_eligible_expenses"]

        results.append(
            {
                "application_id": applicant.get("application_id", f"APP-{index:03d}"),
                "business_name": applicant.get("business_name", "Unnamed Applicant"),
                "status": status,
                "calculated_eligible_expenses": evaluation["calculated_eligible_expenses"],
                "reasons": evaluation["reasons"],
            }
        )

    return {
        "total_applications": len(results),
        "status_counts": status_counts,
        "total_eligible_expenses": total_eligible_expenses,
        "results": results,
    }


def _format_reasons(reasons):
    """Format a list of reason strings for single-line table or text display."""
    if not reasons:
        return "None"
    return "; ".join(reason.replace("|", "\\|") for reason in reasons)


def format_report_text(batch_summary):
    """Format a batch compliance summary as readable plain text."""
    lines = [
        "COVID-19 Capital Costs Tax Credit - Batch Compliance Summary",
        "=" * 60,
        f"Total Applications Evaluated: {batch_summary['total_applications']}",
    ]
    lines.extend(
        f"  {status}: {batch_summary['status_counts'].get(status, 0)}" for status in STATUS_ORDER
    )
    lines.append(f"Total Eligible Capital Costs: ${batch_summary['total_eligible_expenses']:,.2f}")
    lines.append("")
    lines.append("Application Results:")
    lines.append("-" * 60)

    for item in batch_summary["results"]:
        lines.append(f"[{item['application_id']}] {item['business_name']}")
        lines.append(f"  Compliance Status: {item['status']}")
        lines.append(f"  Eligible Capital Costs: ${item['calculated_eligible_expenses']:,.2f}")
        if item["reasons"]:
            lines.append("  Notices:")
            lines.extend(f"   - {reason}" for reason in item["reasons"])
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def format_report_markdown(batch_summary):
    """Format a batch compliance summary as deterministic Markdown."""
    counts = batch_summary["status_counts"]
    lines = [
        "# COVID-19 Capital Costs Tax Credit - Batch Compliance Summary",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total Applications Evaluated | {batch_summary['total_applications']} |",
        f"| Approved | {counts.get('Approved', 0)} |",
        f"| Manual Review | {counts.get('Manual Review', 0)} |",
        f"| Denied | {counts.get('Denied', 0)} |",
        f"| Total Eligible Capital Costs | ${batch_summary['total_eligible_expenses']:,.2f} |",
        "",
        "## Application Results",
        "",
        "| Application ID | Business Name | Status | Eligible Capital Costs | Notices |",
        "| --- | --- | --- | ---: | --- |",
    ]

    for item in batch_summary["results"]:
        business_name = item["business_name"].replace("|", "\\|")
        eligible_str = f"${item['calculated_eligible_expenses']:,.2f}"
        reasons_str = _format_reasons(item["reasons"])
        lines.append(
            f"| {item['application_id']} | {business_name} | {item['status']} | "
            f"{eligible_str} | {reasons_str} |"
        )

    return "\n".join(lines) + "\n"


def format_report(batch_summary, output_format="text"):
    """Format a batch compliance summary in the requested output format."""
    if output_format == "text":
        return format_report_text(batch_summary)
    if output_format == "markdown":
        return format_report_markdown(batch_summary)
    if output_format == "json":
        return json.dumps(batch_summary, indent=2) + "\n"
    raise ValueError(f"Unsupported output format: {output_format}")


def build_parser():
    """Construct the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate synthetic COVID-19 Capital Costs Tax Credit applications "
            "against NY ESD statutory eligibility rules."
        )
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_SAMPLE_INPUT),
        help="Path to JSON file containing applicant records (default: data/sample_applications.json).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="Output report format (default: text).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional file path to write the generated compliance report.",
def _extract_business_name(applicant_data):
    """Safely extract a display business name from an applicant payload."""
    if isinstance(applicant_data, dict):
        name = applicant_data.get("business_name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return "Unknown Business"


def format_text_report(result, business_name="Unknown Business"):
    """Format a validation result dictionary as human-readable text."""
    lines = [
        f"Analyzing Application for: {business_name}",
        f"Compliance Status: {result['status']}",
    ]
    if result["reasons"]:
        lines.append("Notices:")
        for reason in result["reasons"]:
            lines.append(f" - {reason}")
    lines.append(f"Total Eligible Capital Costs: ${result['calculated_eligible_expenses']:,.2f}")
    return "\n".join(lines)


def build_parser():
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Validate COVID-19 Capital Costs Tax Credit applications."
    )
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--input",
        metavar="FILE",
        help="Path to a JSON file containing an applicant payload.",
    )
    source_group.add_argument(
        "--demo",
        action="store_true",
        help="Run the validator on the built-in sample application.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    return parser


def load_application(file_path):
    """Load an applicant JSON payload from disk."""
    with open(file_path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main(argv=None):
    """CLI entrypoint for evaluating applicant payloads."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.demo:
        applicant_data = SAMPLE_APPLICATION
    else:
        try:
            applicant_data = load_application(args.input)
        except OSError as exc:
            print(f"Error reading input file '{args.input}': {exc}", file=sys.stderr)
            return 1
        except json.JSONDecodeError as exc:
            print(f"Error parsing JSON in '{args.input}': {exc}", file=sys.stderr)
            return 1

    result = validate_application(applicant_data)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(format_text_report(result, _extract_business_name(applicant_data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
        "calculated_eligible_expenses": total_expenses if status != "Denied" else 0.0,
    }


def load_json_batch(file_path: Union[str, Path]) -> List[Any]:
    """Load a batch of applications from a JSON array file."""
    path = Path(file_path)
    if not path.is_file():
        raise BatchInputError(f"Batch input file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise BatchInputError(f"Unable to read JSON batch file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise BatchInputError(f"Invalid JSON in batch file '{path}': {exc}") from exc

    if not isinstance(data, list):
        raise BatchInputError("JSON batch file must contain a top-level JSON array.")

    normalized: List[Any] = []
    for idx, record in enumerate(data, start=1):
        if isinstance(record, dict):
            item = dict(record)
            if not item.get("applicant_id") and not item.get("id"):
                item["applicant_id"] = f"ROW-{idx:04d}"
            normalized.append(item)
        else:
            normalized.append(record)
    return normalized


def _parse_csv_row_expense(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract a single flat expense entry from a CSV row if any expense field is populated."""
    desc = (row.get("expense_description") or "").strip()
    amount = (row.get("expense_amount") or "").strip()
    date_val = (row.get("expense_date") or "").strip()
    if not (desc or amount or date_val):
        return None
    return {
        "description": desc,
        "amount": amount,
        "date": date_val,
    }


def _parse_csv_expenses_column(raw_value: str) -> Any:
    """Parse an inline JSON 'expenses' column in CSV, preserving invalid strings for review."""
    cleaned = raw_value.strip()
    if not cleaned:
        return []
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return cleaned


def _build_csv_record(row: Dict[str, Any], applicant_id: str) -> Dict[str, Any]:
    """Create a base application dictionary from a CSV row, excluding sensitive PII fields."""
    record: Dict[str, Any] = {"applicant_id": applicant_id}
    for key in ("business_name", "nys_registered_business", "fte_count", "gross_receipts"):
        if key in row and row[key] is not None and str(row[key]).strip() != "":
            record[key] = str(row[key]).strip()

    if "expenses" in row and row["expenses"] is not None:
        record["expenses"] = _parse_csv_expenses_column(str(row["expenses"]))
    else:
        record["expenses"] = []
    return record


def load_csv_batch(file_path: Union[str, Path]) -> List[Dict[str, Any]]:
    """
    Load a batch of applications from a flat CSV file.

    Rows sharing the same non-empty applicant_id are grouped so multi-expense
    applications can be represented as one row per expense.
    """
    path = Path(file_path)
    if not path.is_file():
        raise BatchInputError(f"Batch input file not found: {path}")
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise BatchInputError(f"CSV batch file '{path}' is empty or missing a header row.")

            grouped: Dict[str, Dict[str, Any]] = {}
            ordered_ids: List[str] = []

            for idx, row in enumerate(reader, start=1):
                raw_id = (row.get("applicant_id") or row.get("id") or "").strip()
                applicant_id = raw_id if raw_id else f"ROW-{idx:04d}"

                if applicant_id not in grouped:
                    grouped[applicant_id] = _build_csv_record(row, applicant_id)
                    ordered_ids.append(applicant_id)

                expense_item = _parse_csv_row_expense(row)
                if expense_item is not None and isinstance(grouped[applicant_id]["expenses"], list):
                    grouped[applicant_id]["expenses"].append(expense_item)
    except OSError as exc:
        raise BatchInputError(f"Unable to read CSV batch file '{path}': {exc}") from exc

    return [grouped[app_id] for app_id in ordered_ids]


def load_batch(file_path: Union[str, Path], file_format: str = "auto") -> List[Any]:
    """Load a batch of applications from JSON or CSV."""
    path = Path(file_path)
    fmt = file_format.lower()
    if fmt == "auto":
        suffix = path.suffix.lower()
        if suffix == ".json":
            fmt = "json"
        elif suffix == ".csv":
            fmt = "csv"
        else:
            raise BatchInputError(
                f"Cannot infer batch format from extension '{path.suffix}'. "
                "Specify --format json or --format csv."
            )

    if fmt == "json":
        return load_json_batch(path)
    if fmt == "csv":
        return load_csv_batch(path)
    raise BatchInputError(f"Unsupported batch format '{file_format}'. Expected 'json' or 'csv'.")


def screen_batch(
    applications: Sequence[Any],
    rules: Optional[Union[RuleConfig, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Validate every application in a batch without letting a single record crash the run."""
    active_rules = _coerce_rules(rules)
    return [validate_application(app, rules=active_rules) for app in applications]


def summarize_decisions(decisions: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    """Count Approved, Denied, and Manual Review outcomes across a cohort."""
    counts = {
        STATUS_APPROVED: 0,
        STATUS_DENIED: 0,
        STATUS_MANUAL_REVIEW: 0,
    }
    for decision in decisions:
        status = decision.get("status")
        if status in counts:
            counts[status] += 1
    return counts


def _decision_to_csv_row(decision: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten a decision dictionary into a structured audit CSV row."""
    rule_results = decision.get("rule_results", {})
    return {
        "applicant_id": decision["applicant_id"],
        "business_name": decision["business_name"],
        "status": decision["status"],
        "calculated_eligible_expenses": f"{decision['calculated_eligible_expenses']:.2f}",
        "rule_fte_limit": rule_results.get("fte_limit", ""),
        "rule_gross_receipts_limit": rule_results.get("gross_receipts_limit", ""),
        "rule_min_qualifying_expense": rule_results.get("min_qualifying_expense", ""),
        "rule_expense_date_range": rule_results.get("expense_date_range", ""),
        "rule_nys_registration": rule_results.get("nys_registration", ""),
        "reasons": "; ".join(decision.get("reasons", [])),
        "rule_version": decision["rule_version"],
        "evaluated_at_utc": decision["evaluated_at_utc"],
    }


def export_audit_results(
    decisions: Sequence[Dict[str, Any]],
    output_dir: Union[str, Path],
    rules: RuleConfig,
    input_file: Optional[Union[str, Path]] = None,
    run_timestamp: Optional[datetime.datetime] = None,
) -> Tuple[Path, Path]:
    """Write timestamped CSV and JSON audit exports and return (csv_path, json_path)."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    run_dt = (
        run_timestamp if run_timestamp is not None else datetime.datetime.now(datetime.timezone.utc)
    )
    if run_dt.tzinfo is None:
        run_dt = run_dt.replace(tzinfo=datetime.timezone.utc)
    else:
        run_dt = run_dt.astimezone(datetime.timezone.utc)

    slug = run_dt.strftime("%Y%m%dT%H%M%SZ")
    csv_path = out_dir / f"screening_audit_{slug}.csv"
    json_path = out_dir / f"screening_audit_{slug}.json"

    summary = summarize_decisions(decisions)
    json_payload = {
        "metadata": {
            "run_timestamp_utc": _format_utc_timestamp(run_dt),
            "rule_version": rules.rule_version,
            "program_name": rules.program_name,
            "input_file": Path(input_file).name if input_file else None,
            "total_records": len(decisions),
            "summary": summary,
        },
        "decisions": list(decisions),
    }
    json_path.write_text(json.dumps(json_payload, indent=2) + "\n", encoding="utf-8")

    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=AUDIT_CSV_COLUMNS)
        writer.writeheader()
        for decision in decisions:
            writer.writerow(_decision_to_csv_row(decision))

    return csv_path, json_path


def format_stdout_summary(
    summary: Dict[str, int],
    total_records: int,
    rules: RuleConfig,
    csv_path: Path,
    json_path: Path,
) -> str:
    """Format a concise, PII-free cohort summary for stdout."""
    lines = [
        f"Batch Screening Complete ({rules.program_name})",
        f"Rule Version: {rules.rule_version}",
        f"Total Screened: {total_records}",
        f"  Approved:      {summary[STATUS_APPROVED]}",
        f"  Denied:        {summary[STATUS_DENIED]}",
        f"  Manual Review: {summary[STATUS_MANUAL_REVIEW]}",
        f"Audit CSV:  {csv_path}",
        f"Audit JSON: {json_path}",
    ]
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for the batch screening runner."""
    parser = argparse.ArgumentParser(
        description=(
            "Screen a batch of COVID-19 Capital Costs Tax Credit applications "
            "against statutory rules and export CSV/JSON audit records."
        )
    )
    parser.add_argument(
        "-i",
        "--input",
        required=True,
        help="Path to the input batch file (.json array or flat .csv).",
    )
    parser.add_argument(
        "-r",
        "--rules",
        default=None,
        help=(f"Path to a JSON rule configuration file. Defaults to {DEFAULT_RULES_PATH.name}."),
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default="audit_exports",
        help="Directory where timestamped CSV and JSON audit files will be written.",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("auto", "json", "csv"),
        default="auto",
        help="Input file format (default: auto-detect from file extension).",
    )
    return parser


def main(argv=None):
    """CLI entry point for batch compliance evaluation."""
    parser = build_parser()
    args = parser.parse_args(argv)

    applications = load_applications(args.input)
    batch_summary = evaluate_batch(applications)
    report = format_report(batch_summary, output_format=args.format)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report, encoding="utf-8")
    else:
        print(report, end="")

def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint for batch application screening and audit export."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        rules = load_rules(args.rules) if args.rules else get_default_rules()
        applications = load_batch(args.input, file_format=args.format)
        decisions = screen_batch(applications, rules=rules)
        csv_path, json_path = export_audit_results(
            decisions=decisions,
            output_dir=args.output_dir,
            rules=rules,
            input_file=args.input,
        )
    except (RuleConfigError, BatchInputError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    summary = summarize_decisions(decisions)
    print(
        format_stdout_summary(
            summary=summary,
            total_records=len(decisions),
            rules=rules,
            csv_path=csv_path,
            json_path=json_path,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
    sys.exit(main())
