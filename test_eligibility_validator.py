"""Unit tests for eligibility_validator.validate_application."""

from eligibility_validator import validate_application


def _base_application():
    return {
        "business_name": "Main Street Cafe LLC",
        "nys_registered_business": True,
        "fte_count": 12,
        "gross_receipts": 850000.00,
        "expenses": [
            {"description": "HVAC Air Purifier Installation", "amount": 3500.00, "date": "2021-08-15"},
            {"description": "Outdoor Dining Structural Setup", "amount": 5000.00, "date": "2021-04-10"},
        ],
    }


def test_approved_application():
    result = validate_application(_base_application())
    assert result == {
        "status": "Approved",
        "reasons": [],
        "calculated_eligible_expenses": 8500.00,
    }


def test_denied_when_fte_exceeds_limit():
    app = _base_application()
    app["fte_count"] = 101
    result = validate_application(app)
    assert result["status"] == "Denied"
    assert "Exceeds maximum FTE limit of 100." in result["reasons"]
    assert result["calculated_eligible_expenses"] == 0.0


def test_denied_when_gross_receipts_exceed_limit():
    app = _base_application()
    app["gross_receipts"] = 2500000.01
    result = validate_application(app)
    assert result["status"] == "Denied"
    assert "Exceeds gross receipts limit of $2,500,000.00." in result["reasons"]
    assert result["calculated_eligible_expenses"] == 0.0


def test_denied_when_expenses_below_minimum():
    app = _base_application()
    app["expenses"] = [
        {"description": "Signage", "amount": 500.00, "date": "2021-06-01"},
    ]
    result = validate_application(app)
    assert result["status"] == "Denied"
    assert result["reasons"] == [
        "Total qualifying expenses ($500.00) are below the $2,000.00 minimum."
    ]
    assert result["calculated_eligible_expenses"] == 0.0


def test_manual_review_when_expense_outside_date_range():
    app = _base_application()
    app["expenses"].append(
        {"description": "Early Purchase", "amount": 1000.00, "date": "2020-12-31"}
    )
    result = validate_application(app)
    assert result["status"] == "Manual Review"
    assert (
        "Expense 'Early Purchase' dated 2020-12-31 is outside the statutory timeframe."
        in result["reasons"]
    )
    assert result["calculated_eligible_expenses"] == 9500.00


def test_denied_when_not_nys_registered():
    app = _base_application()
    app["nys_registered_business"] = False
    result = validate_application(app)
    assert result["status"] == "Denied"
    assert (
        "Applicant must be a registered business operating in New York State."
        in result["reasons"]
    )
    assert result["calculated_eligible_expenses"] == 0.0
