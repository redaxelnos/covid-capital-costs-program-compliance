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
