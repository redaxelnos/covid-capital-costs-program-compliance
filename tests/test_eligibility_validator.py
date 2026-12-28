"""
Unit tests for the NY ESD COVID-19 Capital Costs Tax Credit eligibility engine
and batch evaluation helpers.
"""

import datetime
import json
from pathlib import Path

import pandas as pd
import pytest

from batch_evaluator import (
    build_audit_report_csv,
    build_audit_report_json,
    evaluate_batch_dataframe,
    summarize_by_county,
    summarize_by_region,
)
from eligibility_validator import (
    MAX_FULL_TIME_EMPLOYEES,
    MAX_GROSS_RECEIPTS,
    MIN_QUALIFYING_EXPENSE,
    PROGRAM_END_DATE,
    PROGRAM_START_DATE,
    validate_application,
)


def make_valid_application(**overrides):
    """Build a baseline compliant applicant payload with optional overrides."""
    payload = {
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
"""Unit and CLI tests for eligibility_validator.py."""

import copy
import json
import math
import pytest

import eligibility_validator as ev


def make_valid_application(**overrides):
    """Return a deep copy of a valid baseline application with optional overrides."""
    payload = copy.deepcopy(ev.SAMPLE_APPLICATION)
    payload.update(overrides)
    return payload


# --- Statutory Constants ---


def test_statutory_constants():
    assert PROGRAM_START_DATE == datetime.date(2021, 1, 1)
    assert PROGRAM_END_DATE == datetime.date(2022, 12, 31)
    assert MAX_FULL_TIME_EMPLOYEES == 100
    assert MAX_GROSS_RECEIPTS == 2500000.00
    assert MIN_QUALIFYING_EXPENSE == 2000.00


# --- Baseline Approval ---


def test_valid_application_is_approved():
    result = validate_application(make_valid_application())
    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == 8500.00


def test_zero_fte_and_zero_gross_receipts_approved():
    payload = make_valid_application(fte_count=0, gross_receipts=0.0)
    result = validate_application(payload)
    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == 8500.00


# --- FTE Count Thresholds ---


def test_fte_count_at_exact_limit_is_approved():
    payload = make_valid_application(fte_count=MAX_FULL_TIME_EMPLOYEES)
    result = validate_application(payload)
    assert result["status"] == "Approved"
    assert result["reasons"] == []


def test_fte_count_above_limit_is_denied():
    payload = make_valid_application(fte_count=MAX_FULL_TIME_EMPLOYEES + 1)
    result = validate_application(payload)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert any("FTE limit" in reason for reason in result["reasons"])


# --- Gross Receipts Thresholds ---


def test_gross_receipts_at_exact_limit_is_approved():
    payload = make_valid_application(gross_receipts=MAX_GROSS_RECEIPTS)
    result = validate_application(payload)
    assert result["status"] == "Approved"
    assert result["reasons"] == []


def test_gross_receipts_above_limit_is_denied():
    payload = make_valid_application(gross_receipts=MAX_GROSS_RECEIPTS + 0.01)
    result = validate_application(payload)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert any("gross receipts limit" in reason for reason in result["reasons"])


# --- Minimum Qualifying Expense Thresholds ---


def test_expenses_at_exact_minimum_is_approved():
    payload = make_valid_application(
        expenses=[
            {
                "description": "HEPA Filter Unit",
                "amount": MIN_QUALIFYING_EXPENSE,
                "date": "2021-06-01",
            }
        ]
    )
    result = validate_application(payload)
    assert result["status"] == "Approved"
    assert result["calculated_eligible_expenses"] == MIN_QUALIFYING_EXPENSE


def test_expenses_below_minimum_is_denied():
    payload = make_valid_application(
        expenses=[
            {
                "description": "Countertop Barriers",
                "amount": MIN_QUALIFYING_EXPENSE - 0.01,
                "date": "2021-06-01",
            }
        ]
    )
    result = validate_application(payload)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert any("below the" in reason for reason in result["reasons"])


def test_empty_expenses_list_is_denied():
    payload = make_valid_application(expenses=[])
    result = validate_application(payload)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert any("below the" in reason for reason in result["reasons"])


# --- Program Date Window Boundaries ---


@pytest.mark.parametrize(
    "boundary_date",
    [PROGRAM_START_DATE.isoformat(), PROGRAM_END_DATE.isoformat()],
)
def test_expense_on_program_boundary_dates_is_approved(boundary_date):
    payload = make_valid_application(
        expenses=[
            {
                "description": "Boundary Date Expense",
                "amount": 3000.00,
                "date": boundary_date,
            }
        ]
    )
    result = validate_application(payload)
    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == 3000.00


@pytest.mark.parametrize("out_of_range_date", ["2020-12-31", "2023-01-01"])
def test_expense_outside_program_dates_triggers_manual_review(out_of_range_date):
    payload = make_valid_application(
        expenses=[
            {
                "description": "Out-of-Window Expense",
                "amount": 4000.00,
                "date": out_of_range_date,
            }
        ]
    )
    result = validate_application(payload)
    assert result["status"] == "Manual Review"
    assert result["calculated_eligible_expenses"] == 4000.00
    assert any("outside the statutory timeframe" in reason for reason in result["reasons"])


def test_mixed_valid_and_out_of_range_expenses_triggers_manual_review():
    payload = make_valid_application(
        expenses=[
            {"description": "Valid Retrofit", "amount": 2500.00, "date": "2021-05-10"},
            {"description": "Late Purchase", "amount": 1500.00, "date": "2023-03-01"},
        ]
    )
    result = validate_application(payload)
    assert result["status"] == "Manual Review"
    assert result["calculated_eligible_expenses"] == 4000.00
    assert len(result["reasons"]) == 1
    assert "Late Purchase" in result["reasons"][0]


# --- NYS Registration & Edge Cases ---


def test_unregistered_nys_business_is_denied():
    payload = make_valid_application(nys_registered_business=False)
    result = validate_application(payload)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert any("New York State" in reason for reason in result["reasons"])


def test_missing_optional_keys_defaults_to_denied():
    result = validate_application({})
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert len(result["reasons"]) == 2


def test_multiple_denial_reasons_are_all_reported():
    payload = make_valid_application(
        fte_count=150,
        gross_receipts=3000000.00,
        nys_registered_business=False,
        expenses=[{"description": "Signage", "amount": 500.00, "date": "2021-07-01"}],
    )
    result = validate_application(payload)
    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == 0.0
    assert len(result["reasons"]) == 4


def test_invalid_expense_date_format_raises_value_error():
    payload = make_valid_application(
        expenses=[{"description": "Bad Date", "amount": 3000.00, "date": "08/15/2021"}]
    )
    with pytest.raises(ValueError):
        validate_application(payload)


# --- Batch Evaluator & Bundled Sample Dataset ---


def test_bundled_sample_dataset_evaluates_cleanly():
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_applications.csv"
    assert sample_path.exists()

    raw_df = pd.read_csv(sample_path)
    results_df = evaluate_batch_dataframe(raw_df)

    assert len(results_df) == 40
    assert set(results_df["status"].unique()) == {"Approved", "Manual Review", "Denied"}

    county_summary = summarize_by_county(results_df)
    region_summary = summarize_by_region(results_df)
    assert not county_summary.empty
    assert len(region_summary) == 10
    assert county_summary["total_applications"].sum() == len(results_df)
    assert region_summary["total_applications"].sum() == len(results_df)


def test_batch_evaluator_groups_multi_expense_application():
    df = pd.DataFrame(
        [
            {
                "application_id": "APP-MULTI",
                "business_name": "Twin Expense LLC",
                "county": "Albany",
                "nys_registered_business": True,
                "fte_count": 10,
                "gross_receipts": 400000.0,
                "expense_description": "Air Purifier",
                "expense_amount": 1200.0,
                "expense_date": "2021-05-01",
            },
            {
                "application_id": "APP-MULTI",
                "business_name": "Twin Expense LLC",
                "county": "Albany",
                "nys_registered_business": True,
                "fte_count": 10,
                "gross_receipts": 400000.0,
                "expense_description": "Outdoor Heaters",
                "expense_amount": 1300.0,
                "expense_date": "2021-06-01",
            },
        ]
    )
    results_df = evaluate_batch_dataframe(df)
    assert len(results_df) == 1
    assert results_df.loc[0, "status"] == "Approved"
    assert results_df.loc[0, "calculated_eligible_expenses"] == 2500.0
    assert results_df.loc[0, "region"] == "Capital Region"


def test_batch_evaluator_missing_columns_raises_value_error():
    bad_df = pd.DataFrame([{"business_name": "Incomplete LLC"}])
    with pytest.raises(ValueError, match="missing required columns"):
        evaluate_batch_dataframe(bad_df)


def test_audit_report_csv_and_json_exports():
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_applications.csv"
    results_df = evaluate_batch_dataframe(pd.read_csv(sample_path))

    csv_output = build_audit_report_csv(results_df)
    assert "application_id,business_name,county,region" in csv_output
    assert "calculated_eligible_expenses,reason_codes" in csv_output

    json_output = build_audit_report_json(results_df)
    parsed = json.loads(json_output)
    assert parsed["summary"]["total_applications"] == len(results_df)
    assert len(parsed["applications"]) == len(results_df)
    assert "statutory_parameters" in parsed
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

    @pytest.mark.parametrize("bad_value", [-1, -0.01, "10", None, True, False, math.nan, math.inf])
    def test_invalid_numeric_top_level_fields(self, bad_value):
        payload = make_valid_application(fte_count=bad_value, gross_receipts=bad_value)
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("fte_count" in reason for reason in result["reasons"])
        assert any("gross_receipts" in reason for reason in result["reasons"])

    @pytest.mark.parametrize("bad_flag", ["true", 1, 0, None])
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

    @pytest.mark.parametrize("bad_amount", [-500.0, "3000", None, True, math.nan])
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
        ["2021/05/01", "2021-5-1", "2021-02-30", "not-a-date", 20210501, None],
    )
    def test_malformed_expense_dates(self, bad_date):
        payload = make_valid_application(
            expenses=[{"description": "Filter", "amount": 3000.0, "date": bad_date}]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("YYYY-MM-DD" in reason for reason in result["reasons"])

    def test_empty_description_rejected(self):
        payload = make_valid_application(
            expenses=[{"description": "   ", "amount": 3000.0, "date": "2021-05-01"}]
        )
        result = ev.validate_application(payload)
        assert result["status"] == "Denied"
        assert result["calculated_eligible_expenses"] == 0.0
        assert any("description" in reason for reason in result["reasons"])


class TestCLI:
    def test_demo_text_format(self, capsys):
        exit_code = ev.main(["--demo"])
        captured = capsys.readouterr()
        assert exit_code == 0
        assert "Main Street Cafe LLC" in captured.out
        assert "Compliance Status: Approved" in captured.out
        assert "$8,500.00" in captured.out

    def test_demo_json_format(self, capsys):
        exit_code = ev.main(["--demo", "--format", "json"])
        captured = capsys.readouterr()
        assert exit_code == 0
        parsed = json.loads(captured.out)
        assert parsed == {
            "status": "Approved",
            "reasons": [],
            "calculated_eligible_expenses": 8500.0,
        }

    def test_input_file_text_and_json(self, tmp_path, capsys):
        payload = make_valid_application(
            business_name="Harbor Bakery",
            fte_count=120,
            expenses=[
                {"description": "Late Air Filter", "amount": 3000.0, "date": "2023-05-01"},
            ],
        )
        input_file = tmp_path / "app.json"
        input_file.write_text(json.dumps(payload), encoding="utf-8")

        exit_code = ev.main(["--input", str(input_file), "--format", "text"])
        text_out = capsys.readouterr().out
        assert exit_code == 0
        assert "Harbor Bakery" in text_out
        assert "Compliance Status: Denied" in text_out
        assert "$0.00" in text_out

        exit_code = ev.main(["--input", str(input_file), "--format", "json"])
        json_out = capsys.readouterr().out
        assert exit_code == 0
        parsed = json.loads(json_out)
        assert parsed["status"] == "Denied"
        assert parsed["calculated_eligible_expenses"] == 0.0
        assert len(parsed["reasons"]) >= 2

    def test_missing_input_file_returns_nonzero(self, tmp_path, capsys):
        missing = tmp_path / "does_not_exist.json"
        exit_code = ev.main(["--input", str(missing)])
        captured = capsys.readouterr()
        assert exit_code == 1
        assert "Error reading input file" in captured.err

    def test_invalid_json_file_returns_nonzero(self, tmp_path, capsys):
        bad_json = tmp_path / "bad.json"
        bad_json.write_text("{not valid json", encoding="utf-8")
        exit_code = ev.main(["--input", str(bad_json)])
        captured = capsys.readouterr()
        assert exit_code == 1
        assert "Error parsing JSON" in captured.err

    def test_help_flag_exits_zero(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            ev.main(["--help"])
        assert exc_info.value.code == 0
        help_text = capsys.readouterr().out
        assert "--input" in help_text
        assert "--demo" in help_text
        assert "--format" in help_text

    def test_missing_required_mode_exits_two(self):
        with pytest.raises(SystemExit) as exc_info:
            ev.main([])
        assert exc_info.value.code == 2
