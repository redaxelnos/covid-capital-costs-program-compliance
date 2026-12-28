from eligibility_validator import validate_application


def _make_application(**overrides):
    application = {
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
    application.update(overrides)
    return application


def test_approved_application():
    result = validate_application(_make_application())

    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == 8500.00


def test_boundary_values_are_approved():
    application = _make_application(
        fte_count=100,
        gross_receipts=2500000.00,
        expenses=[
            {
                "description": "Program Start Expense",
                "amount": 1000.00,
                "date": "2021-01-01",
            },
            {
                "description": "Program End Expense",
                "amount": 1000.00,
                "date": "2022-12-31",
            },
        ],
    )

    result = validate_application(application)

    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == 2000.00


def test_fte_limit_denied():
    result = validate_application(_make_application(fte_count=101))

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == ["Exceeds maximum FTE limit of 100."]


def test_gross_receipts_limit_denied():
    result = validate_application(_make_application(gross_receipts=2500000.01))

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == ["Exceeds gross receipts limit of $2,500,000.00."]


def test_minimum_expense_denied():
    application = _make_application(
        expenses=[
            {
                "description": "Plexiglass Barriers",
                "amount": 1999.99,
                "date": "2021-06-01",
            }
        ]
    )

    result = validate_application(application)

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == [
        "Total qualifying expenses ($1,999.99) are below the $2,000.00 minimum."
    ]


def test_empty_expenses_denied():
    result = validate_application(_make_application(expenses=[]))

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == [
        "Total qualifying expenses ($0.00) are below the $2,000.00 minimum."
    ]


def test_expense_before_program_start_triggers_manual_review():
    application = _make_application(
        expenses=[
            {
                "description": "Early PPE Purchase",
                "amount": 2500.00,
                "date": "2020-12-31",
            }
        ]
    )

    result = validate_application(application)

    assert result["status"] == "Manual Review"
    assert result["calculated_eligible_expenses"] == 2500.00
    assert result["reasons"] == [
        "Expense 'Early PPE Purchase' dated 2020-12-31 is outside the statutory timeframe."
    ]


def test_expense_after_program_end_triggers_manual_review():
    application = _make_application(
        expenses=[
            {
                "description": "Late Ventilation Upgrade",
                "amount": 2500.00,
                "date": "2023-01-01",
            }
        ]
    )

    result = validate_application(application)

    assert result["status"] == "Manual Review"
    assert result["calculated_eligible_expenses"] == 2500.00
    assert result["reasons"] == [
        "Expense 'Late Ventilation Upgrade' dated 2023-01-01 is outside the statutory timeframe."
    ]


def test_unregistered_business_denied():
    result = validate_application(_make_application(nys_registered_business=False))

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == [
        "Applicant must be a registered business operating in New York State."
    ]


def test_missing_nys_registration_flag_denied():
    application = _make_application()
    del application["nys_registered_business"]

    result = validate_application(application)

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == [
        "Applicant must be a registered business operating in New York State."
    ]


def test_multiple_denial_reasons_collected():
    application = _make_application(
        nys_registered_business=False,
        fte_count=150,
        gross_receipts=3000000.00,
        expenses=[
            {
                "description": "Small Sanitizer Order",
                "amount": 500.00,
                "date": "2021-05-01",
            }
        ],
    )

    result = validate_application(application)

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert result["reasons"] == [
        "Exceeds maximum FTE limit of 100.",
        "Exceeds gross receipts limit of $2,500,000.00.",
        "Total qualifying expenses ($500.00) are below the $2,000.00 minimum.",
        "Applicant must be a registered business operating in New York State.",
    ]
