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
import csv
import datetime
import functools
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


def _is_valid_number(value: Any, allow_zero: bool = True) -> bool:
    """Return True if value is a finite real number (excluding bool) within sign bounds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if not math.isfinite(value):
        return False
    return value >= 0 if allow_zero else value > 0


OUTCOME_PASS = "pass"
OUTCOME_FAIL = "fail"
OUTCOME_MANUAL_REVIEW = "manual_review"

CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula prefixes in string CSV cells (CWE-1236)."""
    if not isinstance(value, str) or not value:
        return value
    if (
        value.startswith(CSV_FORMULA_PREFIXES)
        or value.lstrip(" ").startswith(CSV_FORMULA_PREFIXES)
        or value.lstrip().startswith(CSV_FORMULA_PREFIXES)
    ):
        return f"'{value}"
    return value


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
    if (
        len(cleaned) != 10
        or cleaned[4] != "-"
        or cleaned[7] != "-"
        or not cleaned.isascii()
        or not (cleaned[:4].isdigit() and cleaned[5:7].isdigit() and cleaned[8:10].isdigit())
    ):
        return None
    try:
        return datetime.date.fromisoformat(cleaned)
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


def _parse_rule_date_window(raw_rules: Dict[str, Any]) -> Tuple[datetime.date, datetime.date]:
    """Validate and return (program_start_date, program_end_date) from raw rule config."""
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
    return start_date, end_date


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

    start_date, end_date = _parse_rule_date_window(raw_rules)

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


@functools.lru_cache(maxsize=32)
def _load_rules_cached(resolved_path_str: str, mtime_ns: int, size: int) -> RuleConfig:
    """Read, parse, and validate a statutory rule file keyed by path, mtime_ns, and size."""
    path = Path(resolved_path_str)
    try:
        raw_text = path.read_text(encoding="utf-8")
        raw_data = json.loads(raw_text)
    except OSError as exc:
        raise RuleConfigError(f"Unable to read rule configuration file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise RuleConfigError(f"Invalid JSON in rule configuration file '{path}': {exc}") from exc
    return parse_rules_dict(raw_data)


def load_rules(rules_path: Optional[Union[str, Path]] = None) -> RuleConfig:
    """Load and validate a statutory rule configuration JSON file."""
    path = Path(rules_path) if rules_path is not None else DEFAULT_RULES_PATH
    if not path.is_file():
        raise RuleConfigError(f"Rule configuration file not found: {path}")
    try:
        resolved = path.resolve()
        stat_result = resolved.stat()
    except OSError as exc:
        raise RuleConfigError(f"Unable to read rule configuration file '{path}': {exc}") from exc
    return _load_rules_cached(str(resolved), stat_result.st_mtime_ns, stat_result.st_size)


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
    """Evaluate Rule 1: Full-time employee count threshold (fail-closed)."""
    if "fte_count" not in applicant_data:
        reasons.append("Missing required field: 'fte_count'.")
        return OUTCOME_FAIL
    fte_count = applicant_data["fte_count"]
    if not _is_valid_number(fte_count, allow_zero=True):
        reasons.append(
            f"Invalid 'fte_count' value ({fte_count!r}): expected a finite non-negative number."
        )
        return OUTCOME_FAIL
    if fte_count > rules.max_full_time_employees:
        reasons.append(f"Exceeds maximum FTE limit of {rules.max_full_time_employees}.")
        return OUTCOME_FAIL
    return OUTCOME_PASS


def _evaluate_gross_receipts(
    applicant_data: Dict[str, Any], rules: RuleConfig, reasons: List[str]
) -> str:
    """Evaluate Rule 2: Gross receipts cap (fail-closed)."""
    if "gross_receipts" not in applicant_data:
        reasons.append("Missing required field: 'gross_receipts'.")
        return OUTCOME_FAIL
    receipts = applicant_data["gross_receipts"]
    if not _is_valid_number(receipts, allow_zero=True):
        reasons.append(
            f"Invalid 'gross_receipts' value ({receipts!r}): expected a finite non-negative number."
        )
        return OUTCOME_FAIL
    if receipts > rules.max_gross_receipts:
        reasons.append(f"Exceeds gross receipts limit of ${rules.max_gross_receipts:,.2f}.")
        return OUTCOME_FAIL
    return OUTCOME_PASS


def _evaluate_nys_registration(applicant_data: Dict[str, Any], reasons: List[str]) -> str:
    """Evaluate Rule 5: NYS business registration requirement (fail-closed)."""
    if "nys_registered_business" not in applicant_data:
        reasons.append("Missing required field: 'nys_registered_business'.")
        return OUTCOME_FAIL
    registered = applicant_data["nys_registered_business"]
    if not isinstance(registered, bool):
        reasons.append(
            f"Invalid 'nys_registered_business' value ({registered!r}): expected a boolean."
        )
        return OUTCOME_FAIL
    if not registered:
        reasons.append("Applicant must be a registered business operating in New York State.")
        return OUTCOME_FAIL
    return OUTCOME_PASS


def _validate_expense_description(
    expense: Dict[str, Any], index: int, reasons: List[str]
) -> Tuple[str, bool]:
    """Validate an expense item's description and return (display_label, is_valid)."""
    fallback = f"Expense #{index + 1}"
    if "description" not in expense:
        reasons.append(f"Expense at index {index} is missing required field: 'description'.")
        return fallback, False
    raw_desc = expense["description"]
    if not isinstance(raw_desc, str) or not raw_desc.strip():
        reasons.append(f"Expense at index {index} field 'description' must be a non-empty string.")
        return fallback, False
    return raw_desc.strip(), True


def _validate_expense_date(
    expense: Dict[str, Any],
    index: int,
    label: str,
    rules: RuleConfig,
    reasons: List[str],
) -> str:
    """Validate an expense item's date and return OUTCOME_PASS, OUTCOME_MANUAL_REVIEW, or OUTCOME_FAIL."""
    if "date" not in expense:
        reasons.append(f"Expense '{label}' (index {index}) is missing required field: 'date'.")
        return OUTCOME_FAIL
    raw_date = expense["date"]
    exp_date = _parse_iso_date(raw_date)
    if exp_date is None:
        reasons.append(
            f"Expense '{label}' (index {index}) has invalid date "
            f"({raw_date!r}); expected YYYY-MM-DD."
        )
        return OUTCOME_FAIL
    if not (rules.program_start_date <= exp_date <= rules.program_end_date):
        reasons.append(
            f"Expense '{label}' dated {exp_date} is outside the statutory timeframe "
            f"({rules.program_start_date} to {rules.program_end_date})."
        )
        return OUTCOME_MANUAL_REVIEW
    return OUTCOME_PASS


def _validate_single_expense(
    expense: Any,
    index: int,
    rules: RuleConfig,
    reasons: List[str],
) -> Tuple[float, bool, str]:
    """Validate one expense item; return (qualifying_amount, has_item_fail, date_outcome)."""
    if not isinstance(expense, dict):
        reasons.append(f"Expense at index {index} must be an object with 'amount' and 'date'.")
        return 0.0, True, OUTCOME_FAIL

    desc, desc_valid = _validate_expense_description(expense, index, reasons)
    has_item_fail = not desc_valid

    raw_amount = expense.get("amount")
    if "amount" not in expense:
        reasons.append(f"Expense '{desc}' (index {index}) is missing required field: 'amount'.")
        has_item_fail = True
        valid_amount: Optional[float] = None
    elif not _is_valid_number(raw_amount, allow_zero=False):
        reasons.append(
            f"Expense '{desc}' (index {index}) field 'amount' ({raw_amount!r}) "
            "must be a finite number greater than 0."
        )
        has_item_fail = True
        valid_amount = None
    else:
        valid_amount = float(raw_amount)

    date_outcome = _validate_expense_date(expense, index, desc, rules, reasons)

    if not has_item_fail and valid_amount is not None and date_outcome == OUTCOME_PASS:
        return valid_amount, False, date_outcome
    return 0.0, has_item_fail, date_outcome


def _evaluate_expenses(
    applicant_data: Dict[str, Any], rules: RuleConfig, reasons: List[str]
) -> Tuple[float, str, str]:
    """Evaluate Rules 3 & 4: Minimum qualifying expenses and expense date compliance."""
    if "expenses" not in applicant_data or not isinstance(applicant_data["expenses"], list):
        reasons.append("Missing or invalid required field 'expenses' (expected a list).")
        return 0.0, OUTCOME_FAIL, OUTCOME_FAIL

    qualifying_expenses = 0.0
    has_item_fail = False
    has_date_fail = False
    has_date_review = False

    for idx, expense in enumerate(applicant_data["expenses"]):
        item_amount, item_fail, item_date_outcome = _validate_single_expense(
            expense, idx, rules, reasons
        )
        qualifying_expenses += item_amount
        if item_fail:
            has_item_fail = True
        if item_date_outcome == OUTCOME_FAIL:
            has_date_fail = True
        elif item_date_outcome == OUTCOME_MANUAL_REVIEW:
            has_date_review = True

    qualifying_expenses = round(qualifying_expenses, 2)
    if has_date_fail:
        date_outcome = OUTCOME_FAIL
    elif has_date_review:
        date_outcome = OUTCOME_MANUAL_REVIEW
    else:
        date_outcome = OUTCOME_PASS

    if qualifying_expenses < rules.min_qualifying_expense:
        reasons.append(
            f"Total qualifying expenses (${qualifying_expenses:,.2f}) are below the "
            f"${rules.min_qualifying_expense:,.2f} minimum."
        )
        min_outcome = OUTCOME_FAIL
    elif has_item_fail:
        min_outcome = OUTCOME_FAIL
    else:
        min_outcome = OUTCOME_PASS

    return qualifying_expenses, min_outcome, date_outcome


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

    if not isinstance(applicant_data, dict):
        return {
            "applicant_id": "UNASSIGNED",
            "business_name": "Unknown Business",
            "status": STATUS_DENIED,
            "calculated_eligible_expenses": 0.0,
            "rule_results": {
                "fte_limit": OUTCOME_FAIL,
                "gross_receipts_limit": OUTCOME_FAIL,
                "min_qualifying_expense": OUTCOME_FAIL,
                "expense_date_range": OUTCOME_FAIL,
                "nys_registration": OUTCOME_FAIL,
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


def evaluate_batch(
    applications,
    rules: Optional[Union[RuleConfig, Dict[str, Any]]] = None,
):
    """Evaluate a sequence of applicant payloads and aggregate summary metrics."""
    active_rules = _coerce_rules(rules)
    status_counts = dict.fromkeys(STATUS_ORDER, 0)
    results = []
    total_eligible_expenses = 0.0

    for index, applicant in enumerate(applications, start=1):
        evaluation = validate_application(applicant, rules=active_rules)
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
    )
    return parser


def format_text_report(result, business_name="Unknown Business"):
    """Format a validation result dictionary as human-readable text."""
    lines = [
        f"Analyzing Application for: {business_name}",
        f"Compliance Status: {result['status']}",
    ]
    if result["reasons"]:
        lines.append("Notices:")
        lines.extend(f" - {reason}" for reason in result["reasons"])
    lines.append(f"Total Eligible Capital Costs: ${result['calculated_eligible_expenses']:,.2f}")
    return "\n".join(lines)


def load_application(file_path):
    """Load an applicant JSON payload from disk."""
    with open(file_path, encoding="utf-8") as handle:
        return json.load(handle)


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
    raw_amount = (row.get("expense_amount") or "").strip()
    date_val = (row.get("expense_date") or "").strip()
    if not (desc or raw_amount or date_val):
        return None
    parsed_amount = _parse_non_negative_float(raw_amount)
    amount: Any = parsed_amount if parsed_amount is not None else raw_amount
    return {
        "description": desc,
        "amount": amount,
        "date": date_val,
    }


def _parse_csv_expenses_column(raw_value: str) -> Any:
    """Parse an inline JSON 'expenses' column in CSV, preserving invalid strings for validation."""
    cleaned = raw_value.strip()
    if not cleaned:
        return []
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return cleaned


def _coerce_csv_field(key: str, raw_value: str) -> Any:
    """Convert known typed CSV columns to native Python types when valid, else keep raw string."""
    if key == "nys_registered_business":
        parsed_bool = _parse_bool(raw_value)
        return parsed_bool if parsed_bool is not None else raw_value
    if key == "fte_count":
        parsed_int = _parse_non_negative_int(raw_value)
        return parsed_int if parsed_int is not None else raw_value
    if key == "gross_receipts":
        parsed_float = _parse_non_negative_float(raw_value)
        return parsed_float if parsed_float is not None else raw_value
    return raw_value


def _build_csv_record(row: Dict[str, Any], applicant_id: str) -> Dict[str, Any]:
    """Create a base application dictionary from a CSV row, excluding sensitive PII fields."""
    record: Dict[str, Any] = {"applicant_id": applicant_id}
    for key in ("business_name", "nys_registered_business", "fte_count", "gross_receipts"):
        if key in row and row[key] is not None and str(row[key]).strip() != "":
            record[key] = _coerce_csv_field(key, str(row[key]).strip())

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
    row = {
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
    return {key: sanitize_csv_cell(value) for key, value in row.items()}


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
