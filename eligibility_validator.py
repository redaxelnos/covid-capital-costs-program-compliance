"""
COVID-19 Capital Costs Tax Credit - Eligibility Validation Engine (Simulated)
Author: Alexander Morrison

Description:
This script simulates the compliance logic used on the SaaS backend to screen
initial applications based on statutory requirements (e.g., NY ESD guidelines).
It validates business size, revenue caps, and qualifying expense dates.
"""

import datetime
import math

# --- Program Statutory Parameters (Configurable based on legislative changes) ---
PROGRAM_START_DATE = datetime.date(2021, 1, 1)
PROGRAM_END_DATE = datetime.date(2022, 12, 31)
MAX_FULL_TIME_EMPLOYEES = 100
MAX_GROSS_RECEIPTS = 2500000.00  # $2.5 Million
MIN_QUALIFYING_EXPENSE = 2000.00


def _is_valid_number(value, allow_zero=True):
    """Return True if value is a finite real number (excluding bool) within sign bounds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if not math.isfinite(value):
        return False
    return value >= 0 if allow_zero else value > 0


def _validate_numeric_cap(applicant_data, field, max_value, exceed_message, reasons):
    """Validate a required non-negative numeric field against an upper cap."""
    if field not in applicant_data:
        reasons.append(f"Missing required field: '{field}'.")
        return True

    value = applicant_data[field]
    if not _is_valid_number(value, allow_zero=True):
        reasons.append(f"Invalid '{field}': must be a finite non-negative number.")
        return True

    if value > max_value:
        reasons.append(exceed_message)
        return True

    return False


def _validate_nys_registration(applicant_data, reasons):
    """Validate that the applicant is explicitly registered in New York State."""
    if "nys_registered_business" not in applicant_data:
        reasons.append("Missing required field: 'nys_registered_business'.")
        return True

    registered = applicant_data["nys_registered_business"]
    if not isinstance(registered, bool):
        reasons.append("Invalid 'nys_registered_business': must be a boolean.")
        return True

    if not registered:
        reasons.append("Applicant must be a registered business operating in New York State.")
        return True

    return False


def _validate_expense_item(expense, index, reasons):
    """Validate a single expense entry and return (denied, manual_review, qualifying_amount)."""
    if not isinstance(expense, dict):
        reasons.append(f"Expense at index {index} must be a dictionary.")
        return True, False, 0.0

    raw_desc = expense.get("description")
    description = (
        raw_desc if isinstance(raw_desc, str) and raw_desc.strip() else f"item #{index + 1}"
    )

    item_denied = False
    amount = expense.get("amount")
    if "amount" not in expense or not _is_valid_number(amount, allow_zero=False):
        reasons.append(
            f"Expense '{description}' has an invalid amount; must be a finite number greater than 0."
        )
        item_denied = True

    exp_date = None
    raw_date = expense.get("date")
    if "date" not in expense or not isinstance(raw_date, str):
        reasons.append(f"Expense '{description}' has an invalid date; expected YYYY-MM-DD.")
        item_denied = True
    else:
        try:
            exp_date = datetime.datetime.strptime(raw_date, "%Y-%m-%d").date()
        except ValueError:
            reasons.append(f"Expense '{description}' has an invalid date; expected YYYY-MM-DD.")
            item_denied = True

    if item_denied:
        return True, False, 0.0

    if not (PROGRAM_START_DATE <= exp_date <= PROGRAM_END_DATE):
        reasons.append(
            f"Expense '{description}' dated {exp_date} is outside the statutory timeframe."
        )
        return False, True, 0.0

    return False, False, float(amount)


def _validate_expenses(applicant_data, reasons):
    """Validate the expenses list and return (denied, manual_review, qualifying_expenses)."""
    if "expenses" not in applicant_data:
        reasons.append("Missing required field: 'expenses'.")
        return True, False, 0.0

    expenses = applicant_data["expenses"]
    if not isinstance(expenses, list):
        reasons.append("Invalid 'expenses': must be a list.")
        return True, False, 0.0

    denied = False
    needs_manual_review = False
    qualifying_expenses = 0.0

    for index, expense in enumerate(expenses):
        item_denied, item_manual_review, item_qualifying = _validate_expense_item(
            expense, index, reasons
        )
        denied = denied or item_denied
        needs_manual_review = needs_manual_review or item_manual_review
        qualifying_expenses += item_qualifying

    if qualifying_expenses < MIN_QUALIFYING_EXPENSE:
        denied = True
        reasons.append(
            f"Total qualifying expenses (${qualifying_expenses:,.2f}) "
            f"are below the ${MIN_QUALIFYING_EXPENSE:,.2f} minimum."
        )

    return denied, needs_manual_review, qualifying_expenses


def validate_application(applicant_data):
    """
    Evaluates applicant data against program compliance rules.

    Args:
        applicant_data (dict): JSON payload from the SaaS application intake form.

    Returns:
        dict: Status ('Approved', 'Denied', 'Manual Review') and reason codes.
    """
    reasons = []
    if not isinstance(applicant_data, dict):
        return {
            "status": "Denied",
            "reasons": ["Invalid applicant data: expected a dictionary."],
            "calculated_eligible_expenses": 0.0,
        }

    denied = False

    # 1. Check Business Size (Employee Count)
    if _validate_numeric_cap(
        applicant_data,
        "fte_count",
        MAX_FULL_TIME_EMPLOYEES,
        f"Exceeds maximum FTE limit of {MAX_FULL_TIME_EMPLOYEES}.",
        reasons,
    ):
        denied = True

    # 2. Check Gross Receipts Limit
    if _validate_numeric_cap(
        applicant_data,
        "gross_receipts",
        MAX_GROSS_RECEIPTS,
        f"Exceeds gross receipts limit of ${MAX_GROSS_RECEIPTS:,.2f}.",
        reasons,
    ):
        denied = True

    # 3 & 4. Check Qualifying Expenses and Expense Date Range Compliance
    expenses_denied, needs_manual_review, qualifying_expenses = _validate_expenses(
        applicant_data, reasons
    )
    if expenses_denied:
        denied = True

    # 5. Require NYS Business Registration (State Compliance)
    if _validate_nys_registration(applicant_data, reasons):
        denied = True

    if denied:
        status = "Denied"
    elif needs_manual_review:
        status = "Manual Review"
    else:
        status = "Approved"

    return {
        "status": status,
        "reasons": reasons,
        "calculated_eligible_expenses": qualifying_expenses if status != "Denied" else 0.0,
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
