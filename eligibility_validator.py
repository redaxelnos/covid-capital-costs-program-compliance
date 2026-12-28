"""
COVID-19 Capital Costs Tax Credit - Eligibility Validation Engine (Simulated)
Author: Alexander Morrison

Description:
This script simulates the compliance logic used on the SaaS backend to screen
initial applications based on statutory requirements (e.g., NY ESD guidelines).
It validates business size, revenue caps, and qualifying expense dates.
"""

import argparse
import datetime
import json
import math
import sys

# --- Program Statutory Parameters (Configurable based on legislative changes) ---
PROGRAM_START_DATE = datetime.date(2021, 1, 1)
PROGRAM_END_DATE = datetime.date(2022, 12, 31)
MAX_FULL_TIME_EMPLOYEES = 100
MAX_GROSS_RECEIPTS = 2500000.00  # $2.5 Million
MIN_QUALIFYING_EXPENSE = 2000.00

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


def validate_application(applicant_data):
    """
    Evaluates applicant data against program compliance rules.

    Args:
        applicant_data (dict): JSON payload from the SaaS application intake form.

    Returns:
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
            f"Total qualifying expenses (${total_expenses:,.2f}) are below "
            f"the ${MIN_QUALIFYING_EXPENSE:,.2f} minimum."
        )

    # 4. Check Expense Date Range Compliance
    for expense in applicant_data.get("expenses", []):
        exp_date = datetime.datetime.strptime(expense["date"], "%Y-%m-%d").date()
        if not (PROGRAM_START_DATE <= exp_date <= PROGRAM_END_DATE):
            status = "Manual Review"
            reasons.append(
                f"Expense '{expense['description']}' dated {exp_date} is outside the statutory timeframe."
            )

    # 5. Require NYS Business Registration (State Compliance)
    if not applicant_data.get("nys_registered_business", False):
        status = "Denied"
        reasons.append("Applicant must be a registered business operating in New York State.")

    return {
        "status": status,
        "reasons": reasons,
        "calculated_eligible_expenses": float(eligible_expenses) if status != "Denied" else 0.0,
    }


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


# --- Example Usage for Testing ---
if __name__ == "__main__":
    # Simulated application payload from the frontend dashboard
    sample_application = {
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

    result = validate_application(sample_application)

    print(f"Analyzing Application for: {sample_application['business_name']}")
    print(f"Compliance Status: {result['status']}")
    if result["reasons"]:
        print("Notices:")
        for reason in result["reasons"]:
            print(f" - {reason}")
    print(f"Total Eligible Capital Costs: ${result['calculated_eligible_expenses']:,.2f}")
