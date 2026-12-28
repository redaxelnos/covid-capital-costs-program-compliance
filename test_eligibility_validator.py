"""Unit tests for eligibility_validator."""

import pytest

from eligibility_validator import validate_application


def _base_application(**overrides):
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


def test_zero_fte_and_gross_receipts_approved():
    payload = _base_application(fte_count=0, gross_receipts=0.0)
    res = validate_application(payload)
    assert res["status"] == "Approved"
    assert res["calculated_eligible_expenses"] == 8500.0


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
    assert result["calculated_eligible_expenses"] == 8500.00


def test_denied_when_not_nys_registered():
    application = _base_application()
    application["nys_registered_business"] = False
    result = validate_application(application)
    assert result["status"] == "Denied"
    assert any("New York State" in reason for reason in result["reasons"])
    assert result["calculated_eligible_expenses"] == 0.0


def test_disqualified_applicant_with_out_of_window_expense_remains_denied():
    disqualified_payload = {
        "business_name": "Ineligible Corp",
        "nys_registered_business": True,
        "fte_count": 500,
        "gross_receipts": 10000000.0,
        "expenses": [
            {"description": "Out-of-window expense", "amount": 50000.0, "date": "2020-01-01"}
        ],
    }
    res = validate_application(disqualified_payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0
    assert any("FTE" in r for r in res["reasons"])
    assert any("gross receipts" in r for r in res["reasons"])


def test_disqualified_with_sufficient_in_window_and_out_of_window_expenses_remains_denied():
    payload = _base_application(
        fte_count=150,
        expenses=[
            {"description": "Valid expense", "amount": 5000.0, "date": "2021-06-01"},
            {"description": "Out-of-window expense", "amount": 3000.0, "date": "2023-02-01"},
        ],
    )
    res = validate_application(payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0


def test_unregistered_nys_business_with_out_of_window_expense_remains_denied():
    payload = _base_application(
        nys_registered_business=False,
        expenses=[
            {"description": "Valid expense", "amount": 5000.0, "date": "2021-06-01"},
            {"description": "Out-of-window expense", "amount": 1000.0, "date": "2020-12-31"},
        ],
    )
    res = validate_application(payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0


def test_out_of_window_only_expenses_denied_for_insufficient_qualifying_total():
    payload = _base_application(
        expenses=[{"description": "Too early", "amount": 5000.0, "date": "2020-06-01"}],
    )
    res = validate_application(payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0
    assert any("below" in r for r in res["reasons"])


def test_mixed_in_window_and_out_of_window_triggers_manual_review_with_in_window_total_only():
    payload = _base_application(
        expenses=[
            {"description": "In-window filter", "amount": 3500.0, "date": "2021-06-01"},
            {"description": "Out-of-window filter", "amount": 4000.0, "date": "2020-06-01"},
        ],
    )
    res = validate_application(payload)
    assert res["status"] == "Manual Review"
    assert res["calculated_eligible_expenses"] == 3500.0
    assert any("outside the statutory timeframe" in r for r in res["reasons"])


def test_omitted_caps_denied():
    omitted_payload = {
        "business_name": "Missing Caps LLC",
        "nys_registered_business": True,
        "expenses": [{"description": "Air filter", "amount": 5000.0, "date": "2021-06-01"}],
    }
    res = validate_application(omitted_payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0
    assert any("fte_count" in r for r in res["reasons"])
    assert any("gross_receipts" in r for r in res["reasons"])


@pytest.mark.parametrize(
    "missing_field", ["fte_count", "gross_receipts", "nys_registered_business", "expenses"]
)
def test_each_required_field_missing_denied(missing_field):
    payload = _base_application()
    del payload[missing_field]
    res = validate_application(payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0
    assert any(missing_field in r for r in res["reasons"])


@pytest.mark.parametrize(
    "bad_value",
    [float("nan"), float("inf"), float("-inf"), -1, -0.01, True, False, None, "10", []],
)
def test_invalid_fte_and_gross_receipts_denied(bad_value):
    res_fte = validate_application(_base_application(fte_count=bad_value))
    assert res_fte["status"] == "Denied"
    assert res_fte["calculated_eligible_expenses"] == 0.0

    res_gr = validate_application(_base_application(gross_receipts=bad_value))
    assert res_gr["status"] == "Denied"
    assert res_gr["calculated_eligible_expenses"] == 0.0


def test_nan_caps_payload_denied():
    nan_payload = {
        "business_name": "NaN Caps LLC",
        "nys_registered_business": True,
        "fte_count": float("nan"),
        "gross_receipts": float("nan"),
        "expenses": [{"description": "Air filter", "amount": 5000.0, "date": "2021-06-01"}],
    }
    res = validate_application(nan_payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0


@pytest.mark.parametrize("bad_reg", [None, 1, "true", "yes", []])
def test_non_boolean_nys_registration_denied(bad_reg):
    res = validate_application(_base_application(nys_registered_business=bad_reg))
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0


@pytest.mark.parametrize(
    "bad_amount",
    [0, 0.0, -500.0, float("nan"), float("inf"), float("-inf"), True, False, None, "5000"],
)
def test_invalid_expense_amount_denied(bad_amount):
    payload = _base_application(
        expenses=[
            {"description": "Valid item", "amount": 3000.0, "date": "2021-06-01"},
            {"description": "Bad amount item", "amount": bad_amount, "date": "2021-06-01"},
        ]
    )
    res = validate_application(payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0


@pytest.mark.parametrize("bad_date", ["not-a-date", "2021/06/01", "2021-02-30", "", None, 20210601])
def test_invalid_expense_date_denied(bad_date):
    payload = _base_application(
        expenses=[
            {"description": "Valid item", "amount": 3000.0, "date": "2021-06-01"},
            {"description": "Bad date item", "amount": 1000.0, "date": bad_date},
        ]
    )
    res = validate_application(payload)
    assert res["status"] == "Denied"
    assert res["calculated_eligible_expenses"] == 0.0


def test_malformed_expense_structures_denied_without_crashing():
    for bad_expenses in [None, "not-a-list", {}, [None], ["bad-entry"], [{}]]:
        res = validate_application(_base_application(expenses=bad_expenses))
        assert res["status"] == "Denied"
        assert res["calculated_eligible_expenses"] == 0.0


def test_non_dict_applicant_data_denied():
    for bad_input in [None, [], "invalid", 123]:
        res = validate_application(bad_input)
        assert res["status"] == "Denied"
        assert res["calculated_eligible_expenses"] == 0.0
