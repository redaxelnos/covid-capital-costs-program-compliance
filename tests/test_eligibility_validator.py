"""Unit tests for the COVID-19 Capital Costs Tax Credit eligibility validator."""

import copy
import datetime
import json
import math
from pathlib import Path

import pytest

import eligibility_validator as ev

REPO_ROOT = Path(__file__).resolve().parent.parent


def make_valid_application(**overrides):
    """Return a deep copy of a valid baseline application with optional overrides."""
    payload = copy.deepcopy(ev.SAMPLE_APPLICATION)
    payload.update(overrides)
    return payload


def test_statutory_constants():
    assert ev.PROGRAM_START_DATE == datetime.date(2021, 1, 1)
    assert ev.PROGRAM_END_DATE == datetime.date(2022, 12, 31)
    assert ev.MAX_FULL_TIME_EMPLOYEES == 100
    assert ev.MAX_GROSS_RECEIPTS == 2500000.00
    assert ev.MIN_QUALIFYING_EXPENSE == 2000.00


class TestApprovedAndBoundaries:
    def test_sample_application_approved(self):
        result = ev.validate_application(make_valid_application())
        assert result["status"] == "Approved"
        assert result["reasons"] == []
        assert result["calculated_eligible_expenses"] == 8500.0

    def test_exact_statutory_boundaries_approved(self):
        payload = make_valid_application(
            fte_count=ev.MAX_FULL_TIME_EMPLOYEES,
            gross_receipts=ev.MAX_GROSS_RECEIPTS,
            expenses=[
                {"description": "Start Date Expense", "amount": 1000.00, "date": "2021-01-01"},
                {"description": "End Date Expense", "amount": 1000.00, "date": "2022-12-31"},
            ],
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Approved"
        assert result["reasons"] == []
        assert result["calculated_eligible_expenses"] == 2000.0

    def test_zero_fte_and_zero_gross_receipts_allowed(self):
        payload = make_valid_application(fte_count=0, gross_receipts=0.0)
        result = ev.validate_application(payload)
        assert result["status"] == "Approved"
        assert result["calculated_eligible_expenses"] == 8500.0

    def test_exceeding_fte_boundary_denied(self):
        payload = make_valid_application(fte_count=ev.MAX_FULL_TIME_EMPLOYEES + 1)
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("FTE" in reason for reason in result["reasons"])

    def test_exceeding_gross_receipts_boundary_denied(self):
        payload = make_valid_application(gross_receipts=ev.MAX_GROSS_RECEIPTS + 0.01)
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("gross receipts" in reason.lower() for reason in result["reasons"])

    def test_below_minimum_qualifying_expense_denied(self):
        payload = make_valid_application(
            expenses=[
                {"description": "Small Purchase", "amount": 1999.99, "date": "2021-06-01"},
            ]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("minimum" in reason.lower() for reason in result["reasons"])

    def test_empty_expenses_denied(self):
        payload = make_valid_application(expenses=[])
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("minimum" in reason.lower() for reason in result["reasons"])

    def test_unregistered_nys_business_denied(self):
        payload = make_valid_application(nys_registered_business=False)
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("New York State" in reason for reason in result["reasons"])


class TestDecisionPrecedenceAndExpenses:
    def test_denied_fte_not_overwritten_by_out_of_window_expense(self):
        payload = make_valid_application(
            fte_count=150,
            expenses=[
                {"description": "In-Window Equipment", "amount": 3000.0, "date": "2021-06-15"},
                {"description": "Late Equipment", "amount": 2500.0, "date": "2023-02-01"},
            ],
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("FTE" in reason for reason in result["reasons"])
        assert any("outside the statutory timeframe" in reason for reason in result["reasons"])

    def test_denied_gross_receipts_not_overwritten_by_out_of_window_expense(self):
        payload = make_valid_application(
            gross_receipts=3000000.0,
            expenses=[
                {"description": "In-Window", "amount": 4000.0, "date": "2021-05-01"},
                {"description": "Early", "amount": 1000.0, "date": "2020-12-31"},
            ],
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("gross receipts" in reason.lower() for reason in result["reasons"])
        assert any("outside the statutory timeframe" in reason for reason in result["reasons"])

    def test_manual_review_excludes_out_of_window_expenses_from_total(self):
        payload = make_valid_application(
            expenses=[
                {"description": "Qualifying HVAC", "amount": 3500.0, "date": "2021-08-15"},
                {"description": "Pre-Program Expense", "amount": 2000.0, "date": "2020-12-31"},
                {"description": "Post-Program Expense", "amount": 1500.0, "date": "2023-01-01"},
            ]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Manual Review"
        assert result["calculated_eligible_expenses"] == 3500.0
        assert len(result["reasons"]) == 2
        assert all("outside the statutory timeframe" in reason for reason in result["reasons"])

    def test_out_of_window_expense_excluded_causes_below_minimum_denial(self):
        payload = make_valid_application(
            expenses=[
                {"description": "Small In-Window", "amount": 1500.0, "date": "2021-06-01"},
                {"description": "Out-of-Window", "amount": 5000.0, "date": "2023-03-10"},
            ]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("outside the statutory timeframe" in reason for reason in result["reasons"])
        assert any("minimum" in reason.lower() for reason in result["reasons"])

    def test_disqualified_applicant_with_out_of_window_expense_remains_denied(self):
        disqualified_payload = {
            "business_name": "Ineligible Corp",
            "nys_registered_business": True,
            "fte_count": 500,
            "gross_receipts": 10000000.0,
            "expenses": [
                {"description": "Out-of-window expense", "amount": 50000.0, "date": "2020-01-01"}
            ],
        }
        result = ev.validate_application(disqualified_payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("FTE" in reason for reason in result["reasons"])
        assert any("gross receipts" in reason.lower() for reason in result["reasons"])

    def test_unregistered_nys_business_with_out_of_window_expense_remains_denied(self):
        payload = make_valid_application(
            nys_registered_business=False,
            expenses=[
                {"description": "Valid expense", "amount": 5000.0, "date": "2021-06-01"},
                {"description": "Out-of-window expense", "amount": 1000.0, "date": "2020-12-31"},
            ],
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0


class TestInputValidation:
    @pytest.mark.parametrize("bad_payload", [None, [], "invalid", 42])
    def test_non_dict_payload(self, bad_payload):
        result = ev.validate_application(bad_payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert result["reasons"]

    @pytest.mark.parametrize(
        "missing_key",
        ["fte_count", "gross_receipts", "nys_registered_business", "expenses"],
    )
    def test_missing_required_top_level_key(self, missing_key):
        payload = make_valid_application()
        del payload[missing_key]
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any(missing_key in reason for reason in result["reasons"])

    @pytest.mark.parametrize(
        "bad_value",
        [-1, -0.01, "10", None, True, False, math.nan, math.inf, -math.inf, []],
    )
    def test_invalid_numeric_top_level_fields(self, bad_value):
        payload = make_valid_application(fte_count=bad_value, gross_receipts=bad_value)
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("fte_count" in reason for reason in result["reasons"])
        assert any("gross_receipts" in reason for reason in result["reasons"])

    def test_omitted_caps_denied(self):
        omitted_payload = {
            "business_name": "Missing Caps LLC",
            "nys_registered_business": True,
            "expenses": [{"description": "Air filter", "amount": 5000.0, "date": "2021-06-01"}],
        }
        result = ev.validate_application(omitted_payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("fte_count" in reason for reason in result["reasons"])
        assert any("gross_receipts" in reason for reason in result["reasons"])

    def test_nan_caps_payload_denied(self):
        nan_payload = {
            "business_name": "NaN Caps LLC",
            "nys_registered_business": True,
            "fte_count": float("nan"),
            "gross_receipts": float("nan"),
            "expenses": [{"description": "Air filter", "amount": 5000.0, "date": "2021-06-01"}],
        }
        result = ev.validate_application(nan_payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0

    @pytest.mark.parametrize("bad_flag", ["true", "yes", 1, 0, None, []])
    def test_invalid_nys_registered_business_type(self, bad_flag):
        payload = make_valid_application(nys_registered_business=bad_flag)
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("nys_registered_business" in reason for reason in result["reasons"])

    def test_non_list_expenses(self):
        payload = make_valid_application(expenses="not-a-list")
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("expenses" in reason for reason in result["reasons"])

    def test_non_dict_expense_entry(self):
        payload = make_valid_application(expenses=["not-a-dict"])
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("index 0" in reason for reason in result["reasons"])

    @pytest.mark.parametrize("missing_key", ["description", "amount", "date"])
    def test_missing_expense_keys(self, missing_key):
        expense = {"description": "Filter", "amount": 3000.0, "date": "2021-05-01"}
        del expense[missing_key]
        payload = make_valid_application(expenses=[expense])
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any(missing_key in reason for reason in result["reasons"])

    @pytest.mark.parametrize(
        "bad_amount",
        [0, 0.0, -500.0, "3000", None, True, False, math.nan, math.inf, -math.inf],
    )
    def test_invalid_expense_amount(self, bad_amount):
        payload = make_valid_application(
            expenses=[{"description": "Filter", "amount": bad_amount, "date": "2021-05-01"}]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("amount" in reason for reason in result["reasons"])

    @pytest.mark.parametrize(
        "bad_date",
        [
            "2021/05/01",
            "2021-5-1",
            "2021-02-30",
            "2021-W01-1",
            "2021-W1-01",
            "20210501",
            "\u0662\u0660\u0662\u0661-\u0660\u0665-\u0660\u0661",
            "\uff12\uff10\uff12\uff11-\uff10\uff15-\uff10\uff11",
            "+021-05-01",
            "not-a-date",
            20210501,
            None,
            datetime.datetime(2021, 5, 1, 12, 0),
        ],
    )
    def test_malformed_expense_dates(self, bad_date):
        payload = make_valid_application(
            expenses=[{"description": "Filter", "amount": 3000.0, "date": bad_date}]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("YYYY-MM-DD" in reason for reason in result["reasons"])

    def test_parse_iso_date_strict_ascii_and_type_guards(self):
        expected = datetime.date(2021, 5, 1)
        assert ev._parse_iso_date("2021-05-01") == expected
        assert ev._parse_iso_date("  2021-05-01  ") == expected
        assert ev._parse_iso_date(expected) is expected
        assert ev._parse_iso_date(datetime.datetime(2021, 5, 1, 0, 0)) is None
        for invalid in (
            "2021-W01-1",
            "2021-W1-01",
            "2021-001",
            "20210501",
            "2021/05/01",
            "2021-5-1",
            "2021-02-30",
            "2021-13-01",
            "\u0662\u0660\u0662\u0661-\u0660\u0665-\u0660\u0661",
            "\uff12\uff10\uff12\uff11-\uff10\uff15-\uff10\uff11",
            "+021-05-01",
            None,
            20210501,
        ):
            assert ev._parse_iso_date(invalid) is None

    def test_empty_description_rejected(self):
        payload = make_valid_application(
            expenses=[{"description": "   ", "amount": 3000.0, "date": "2021-05-01"}]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("description" in reason for reason in result["reasons"])


def test_load_applications_accepts_single_object_and_rejects_invalid_json(tmp_path):
    """load_applications normalizes a single dict to a list and rejects invalid shapes."""
    single_file = tmp_path / "single.json"
    single_file.write_text(json.dumps(make_valid_application()), encoding="utf-8")
    loaded = ev.load_applications(single_file)
    assert isinstance(loaded, list)
    assert len(loaded) == 1

    bad_file = tmp_path / "invalid.json"
    bad_file.write_text(json.dumps(["not-a-dict"]), encoding="utf-8")
    with pytest.raises(ValueError, match="Input JSON must be an applicant object or a list"):
        ev.load_applications(bad_file)


def test_evaluate_batch_sample_applications_json():
    """evaluate_batch aggregates counts and eligible expenses with fail-closed semantics."""
    sample_path = REPO_ROOT / "data" / "sample_applications.json"
    applications = ev.load_applications(sample_path)
    summary = ev.evaluate_batch(applications)

    assert summary["total_applications"] == 8
    assert summary["status_counts"] == {"Approved": 2, "Manual Review": 1, "Denied": 5}
    assert summary["total_eligible_expenses"] == pytest.approx(13000.00)
