"""Unit tests for the COVID-19 Capital Costs Tax Credit eligibility validator."""
"""Unit tests for eligibility_validator.validate_application."""

from eligibility_validator import validate_application


def _base_application():
    return {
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


def test_approved_application():
    result = validate_application(_base_application())
    assert result == {
        "status": "Approved",
        "reasons": [],
        "calculated_eligible_expenses": 8500.00,
    }


def test_boundary_values_approved():
    application = {
        "business_name": "Boundary Co",
        "nys_registered_business": True,
        "fte_count": 100,
        "gross_receipts": 2500000.00,
        "expenses": [
            {"description": "Start Date Expense", "amount": 1000.00, "date": "2021-01-01"},
            {"description": "End Date Expense", "amount": 1000.00, "date": "2022-12-31"},
        ],
    }
    result = validate_application(application)
    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == 2000.00


def test_denied_when_fte_exceeds_limit():
    application = _base_application()
    application["fte_count"] = 101
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert "Exceeds maximum FTE limit of 100." in result["reasons"]
    assert result["calculated_eligible_expenses"] == 0.0


def test_denied_when_gross_receipts_exceed_limit():
    application = _base_application()
    application["gross_receipts"] = 2500000.01
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert "Exceeds gross receipts limit of $2,500,000.00." in result["reasons"]
    assert result["calculated_eligible_expenses"] == 0.0


def test_denied_exceeds_fte_and_receipts():
    application = {
        "business_name": "Large Corp Inc",
        "nys_registered_business": True,
        "fte_count": 150,
        "gross_receipts": 3000000.00,
        "expenses": [
            {"description": "Air Filtration", "amount": 5000.00, "date": "2021-06-01"},
        ],
    }
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert len(result["reasons"]) == 2


def test_denied_when_expenses_below_minimum():
    application = _base_application()
    application["expenses"] = [
        {"description": "Signage", "amount": 500.00, "date": "2021-06-01"},
    ]
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert result["reasons"] == [
        "Total qualifying expenses ($500.00) are below the $2,000.00 minimum."
    ]
    assert result["calculated_eligible_expenses"] == 0.0


def test_empty_expenses_denied():
    application = _base_application()
    application["expenses"] = []
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == [
        "Total qualifying expenses ($0.00) are below the $2,000.00 minimum."
    ]


def test_expense_before_program_start_triggers_manual_review():
    application = _base_application()
    application["expenses"] = [
        {"description": "Early PPE Purchase", "amount": 2500.00, "date": "2020-12-31"}
    ]
    result = validate_application(application)
    assert result["status"] == "Manual Review"
    assert result["calculated_eligible_expenses"] == 2500.00
    assert result["reasons"] == [
        "Expense 'Early PPE Purchase' dated 2020-12-31 is outside the statutory timeframe."
    ]
def test_manual_review_when_expense_before_timeframe():
    application = _base_application()
    application["expenses"].append(
        {"description": "Early Purchase", "amount": 1000.00, "date": "2020-12-31"}
    )
    result = validate_application(application)
    assert result["status"] == "Manual Review"
    assert (
        "Expense 'Early Purchase' dated 2020-12-31 is outside the statutory timeframe."
        in result["reasons"]
    )
    assert result["calculated_eligible_expenses"] == 9500.00


def test_manual_review_when_expense_date_outside_timeframe():
    application = _base_application()
    application["expenses"].append(
        {"description": "Late Expense", "amount": 2500.00, "date": "2023-01-01"}
    )
    result = validate_application(application)
    assert result["status"] == "Manual Review"
    assert (
        "Expense 'Late Expense' dated 2023-01-01 is outside the statutory timeframe."
        in result["reasons"]
    )
    assert result["calculated_eligible_expenses"] == 11000.00


def test_manual_review_outside_statutory_dates():
    application = {
        "business_name": "Early Adopter Bakery",
        "nys_registered_business": True,
        "fte_count": 10,
        "gross_receipts": 400000.00,
        "expenses": [
            {"description": "Plexiglass Barriers", "amount": 3000.00, "date": "2020-11-15"},
        ],
    }
    result = validate_application(application)
    assert result["status"] == "Manual Review"
    assert len(result["reasons"]) == 1
    assert result["calculated_eligible_expenses"] == 3000.00


def test_denied_when_not_nys_registered():
    application = _base_application()
    application["nys_registered_business"] = False
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert (
        "Applicant must be a registered business operating in New York State." in result["reasons"]
    )
    assert result["calculated_eligible_expenses"] == 0.0


def test_missing_nys_registration_flag_denied():
    application = _base_application()
    del application["nys_registered_business"]
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == [
        "Applicant must be a registered business operating in New York State."
    ]


def test_multiple_denial_reasons_collected():
    application = _base_application()
    application["nys_registered_business"] = False
    application["fte_count"] = 150
    application["gross_receipts"] = 3000000.00
    application["expenses"] = [
        {"description": "Small Sanitizer Order", "amount": 500.00, "date": "2021-05-01"}
    ]
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0


def test_denied_unregistered_and_below_minimum_expense():
    application = {
        "business_name": "Out of State Shop",
        "nys_registered_business": False,
        "fte_count": 5,
        "gross_receipts": 100000.00,
        "expenses": [
            {"description": "Sanitizer Stations", "amount": 500.00, "date": "2021-05-01"},
        ],
    }
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert len(result["reasons"]) == 2
    assert result["reasons"] == [
        "Exceeds maximum FTE limit of 100.",
        "Exceeds gross receipts limit of $2,500,000.00.",
        "Total qualifying expenses ($500.00) are below the $2,000.00 minimum.",
        "Applicant must be a registered business operating in New York State.",
    ]
