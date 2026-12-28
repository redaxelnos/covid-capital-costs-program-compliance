"""Unit tests for eligibility_validator."""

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
    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == 8500.00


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
    assert any("FTE limit" in reason for reason in result["reasons"])
    assert result["calculated_eligible_expenses"] == 0.0


def test_denied_when_gross_receipts_exceed_limit():
    application = _base_application()
    application["gross_receipts"] = 2500000.01
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert any("gross receipts limit" in reason for reason in result["reasons"])
    assert result["calculated_eligible_expenses"] == 0.0


def test_denied_when_expenses_below_minimum():
    application = _base_application()
    application["expenses"] = [
        {"description": "Small Purchase", "amount": 1999.99, "date": "2021-06-01"}
    ]
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert any("below" in reason for reason in result["reasons"])
    assert result["calculated_eligible_expenses"] == 0.0


def test_manual_review_when_expense_date_outside_timeframe():
    application = _base_application()
    application["expenses"].append(
        {"description": "Late Expense", "amount": 2500.00, "date": "2023-01-01"}
    )
    result = validate_application(application)
    assert result["status"] == "Manual Review"
    assert any("Late Expense" in reason for reason in result["reasons"])
    assert result["calculated_eligible_expenses"] == 11000.00


def test_denied_when_not_nys_registered():
    application = _base_application()
    application["nys_registered_business"] = False
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert any("New York State" in reason for reason in result["reasons"])
    assert result["calculated_eligible_expenses"] == 0.0
