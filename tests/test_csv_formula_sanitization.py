"""Regression tests for CSV formula-injection sanitization (CWE-1236)."""

import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import batch_evaluator as be
import eligibility_validator as ev

REPO_ROOT = Path(__file__).resolve().parent.parent
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class TestSanitizeCsvCell:
    """Unit tests for the shared sanitize_csv_cell helper."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("=1+1", "'=1+1"),
            ("+SUM(1,1)", "'+SUM(1,1)"),
            ("-2+3", "'-2+3"),
            ("@TEST", "'@TEST"),
            ("\t=CMD()", "'\t=CMD()"),
            ("\r=CMD()", "'\r=CMD()"),
            (" =1+1", "' =1+1"),
            ("   +SUM(1,1)", "'   +SUM(1,1)"),
            ("  -100", "'  -100"),
            (" @SUM(A1:A2)", "' @SUM(A1:A2)"),
            (" \tpayload", "' \tpayload"),
            (" \rpayload", "' \rpayload"),
            ("\n=1+1", "'\n=1+1"),
        ],
    )
    def test_neutralizes_formula_prefixes_and_leading_space_variants(self, raw, expected):
        assert ev.sanitize_csv_cell(raw) == expected

    @pytest.mark.parametrize(
        "safe_value",
        [
            "",
            "   ",
            "Main Street Cafe LLC",
            "APP-001",
            "New York",
            "8500.00",
            "A + B = C",
            "user@example.com",
            "foo-bar",
        ],
    )
    def test_preserves_safe_strings(self, safe_value):
        assert ev.sanitize_csv_cell(safe_value) == safe_value

    @pytest.mark.parametrize(
        "non_string",
        [
            0,
            42,
            -15,
            0.0,
            3.14,
            -250.75,
            True,
            False,
            None,
        ],
    )
    def test_preserves_non_string_values(self, non_string):
        result = ev.sanitize_csv_cell(non_string)
        assert result == non_string
        assert type(result) is type(non_string)


class TestBuildAuditReportCsvSanitization:
    """Tests for CSV formula neutralization in batch_evaluator.build_audit_report_csv."""

    def test_neutralizes_formula_cells_without_mutating_dataframe_or_json(self):
        sample_df = pd.DataFrame(
            [
                {
                    "application_id": "+SUM(1,1)",
                    "business_name": "=1+1",
                    "county": "@TEST",
                    "region": "=2+2",
                    "nys_registered_business": True,
                    "fte_count": 10,
                    "gross_receipts": 500000.0,
                    "expense_description": "HVAC Upgrade",
                    "expense_amount": 3000.0,
                    "expense_date": "2021-06-15",
                },
                {
                    "application_id": "-APP-2",
                    "business_name": " =CMD|' /C calc'!A0",
                    "county": "\tAlbany",
                    "region": "\rCapital Region",
                    "nys_registered_business": False,
                    "fte_count": 5,
                    "gross_receipts": 100000.0,
                    "expense_description": "Air Purifier",
                    "expense_amount": 2500.0,
                    "expense_date": "2021-07-01",
                },
            ]
        )

        results_df = be.evaluate_batch_dataframe(sample_df)
        original_snapshot = results_df.copy(deep=True)

        csv_output = be.build_audit_report_csv(results_df)
        rows = list(csv.DictReader(io.StringIO(csv_output)))

        assert len(rows) == 2
        assert rows[0]["application_id"] == "'+SUM(1,1)"
        assert rows[0]["business_name"] == "'=1+1"
        assert rows[0]["county"] == "'@TEST"
        assert rows[0]["region"] == "'=2+2"
        assert not rows[0]["business_name"].lstrip(" ").startswith(FORMULA_PREFIXES)
        assert not rows[0]["application_id"].lstrip(" ").startswith(FORMULA_PREFIXES)

        assert rows[1]["application_id"] == "'-APP-2"
        assert rows[1]["business_name"] == "'=CMD|' /C calc'!A0"
        assert rows[1]["county"] == "Albany"
        assert rows[1]["region"] == "Capital Region"

        # Caller DataFrame must not be mutated in place
        pd.testing.assert_frame_equal(results_df, original_snapshot)

        # JSON export must retain raw unescaped strings
        json_payload = json.loads(be.build_audit_report_json(results_df))
        assert json_payload["applications"][0]["application_id"] == "+SUM(1,1)"
        assert json_payload["applications"][0]["business_name"] == "=1+1"
        assert json_payload["applications"][0]["county"] == "@TEST"
        assert json_payload["applications"][0]["region"] == "=2+2"

    def test_preserves_negative_numeric_columns_and_sanitizes_leading_whitespace_in_df(self):
        results_df = pd.DataFrame(
            [
                {
                    "application_id": " =1+1",
                    "business_name": "\tAcme Corp",
                    "county": "\rKings",
                    "region": " +NYC",
                    "nys_registered_business": True,
                    "fte_count": -3,
                    "gross_receipts": -1250.5,
                    "expense_count": 1,
                    "total_submitted_expenses": -500.25,
                    "status": "Denied",
                    "calculated_eligible_expenses": -10.0,
                    "reason_codes": "-Invalid numeric inputs",
                }
            ]
        )

        csv_output = be.build_audit_report_csv(results_df)
        rows = list(csv.DictReader(io.StringIO(csv_output)))

        assert rows[0]["application_id"] == "' =1+1"
        assert rows[0]["business_name"] == "'\tAcme Corp"
        assert rows[0]["county"] == "'\rKings"
        assert rows[0]["region"] == "' +NYC"
        assert rows[0]["reason_codes"] == "'-Invalid numeric inputs"

        # Numeric and boolean columns must stay unquoted / unchanged
        assert rows[0]["nys_registered_business"] == "True"
        assert rows[0]["fte_count"] == "-3"
        assert rows[0]["gross_receipts"] == "-1250.5"
        assert rows[0]["expense_count"] == "1"
        assert rows[0]["total_submitted_expenses"] == "-500.25"
        assert rows[0]["calculated_eligible_expenses"] == "-10.0"

    def test_handles_pandas_string_dtype_with_na(self):
        results_df = pd.DataFrame(
            {
                "application_id": pd.Series(["=1+1", pd.NA], dtype="string"),
                "business_name": pd.Series(["+Biz", "Safe Biz"], dtype="string"),
                "fte_count": pd.Series([10, -2], dtype="int64"),
            }
        )

        csv_output = be.build_audit_report_csv(results_df)
        rows = list(csv.DictReader(io.StringIO(csv_output)))

        assert rows[0]["application_id"] == "'=1+1"
        assert rows[0]["business_name"] == "'+Biz"
        assert rows[0]["fte_count"] == "10"
        assert rows[1]["application_id"] == ""
        assert rows[1]["business_name"] == "Safe Biz"
        assert rows[1]["fte_count"] == "-2"


class TestExportAuditResultsSanitization:
    """Tests for CSV formula neutralization in eligibility_validator.export_audit_results & CLI."""

    def test_export_audit_results_neutralizes_csv_and_preserves_json(self, tmp_path):
        rules = ev.load_rules()
        applications = [
            {
                "applicant_id": "+SUM(1,1)",
                "business_name": "=1+1",
                "nys_registered_business": True,
                "fte_count": 10,
                "gross_receipts": 500000.0,
                "expenses": [
                    {"description": "HVAC", "amount": 3000.0, "date": "2021-06-15"},
                ],
            },
            {
                "applicant_id": " -ID-2",
                "business_name": "@MALICIOUS",
                "nys_registered_business": True,
                "fte_count": 12,
                "gross_receipts": 400000.0,
                "expenses": [
                    {"description": "Air Filter", "amount": 2500.0, "date": "2021-07-01"},
                ],
            },
            {
                "applicant_id": "\tTAB-ID",
                "business_name": "\rCR-BIZ",
                "nys_registered_business": True,
                "fte_count": 8,
                "gross_receipts": 300000.0,
                "expenses": [
                    {"description": "Barriers", "amount": 2200.0, "date": "2021-08-01"},
                ],
            },
        ]

        decisions = ev.screen_batch(applications, rules=rules)
        csv_path, json_path = ev.export_audit_results(decisions, tmp_path, rules=rules)

        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))

        assert len(rows) == 3
        assert rows[0]["applicant_id"] == "'+SUM(1,1)"
        assert rows[0]["business_name"] == "'=1+1"
        assert rows[0]["calculated_eligible_expenses"] == "3000.00"

        assert rows[1]["applicant_id"] == "'-ID-2"
        assert rows[1]["business_name"] == "'@MALICIOUS"

        # Note: validate_application strips leading/trailing whitespace on applicant_id/business_name,
        # so also test _decision_to_csv_row directly for leading \t, \r, and space-prefixed formulas.
        raw_decision = {
            "applicant_id": "\tTAB-ID",
            "business_name": " =1+1",
            "status": "Approved",
            "calculated_eligible_expenses": 3000.0,
            "rule_results": {
                "fte_limit": "pass",
                "gross_receipts_limit": "pass",
                "min_qualifying_expense": "pass",
                "expense_date_range": "pass",
                "nys_registration": "pass",
            },
            "reasons": ["\r=SUM(A1:A2)"],
            "rule_version": "ny-esd-1.0.0",
            "evaluated_at_utc": "2026-01-01T00:00:00Z",
        }
        sanitized_row = ev._decision_to_csv_row(raw_decision)
        assert sanitized_row["applicant_id"] == "'\tTAB-ID"
        assert sanitized_row["business_name"] == "' =1+1"
        assert sanitized_row["reasons"] == "'\r=SUM(A1:A2)"
        assert sanitized_row["calculated_eligible_expenses"] == "3000.00"

        # Companion JSON audit file must preserve exact raw values
        audit_json = json.loads(json_path.read_text(encoding="utf-8"))
        assert audit_json["decisions"][0]["applicant_id"] == "+SUM(1,1)"
        assert audit_json["decisions"][0]["business_name"] == "=1+1"
        assert audit_json["decisions"][1]["business_name"] == "@MALICIOUS"

    def test_cli_runner_neutralizes_formula_prefixes_in_csv_export(self, tmp_path):
        input_path = tmp_path / "formula_batch.json"
        out_dir = tmp_path / "audit_out"
        input_path.write_text(
            json.dumps(
                [
                    {
                        "applicant_id": "+SUM(1,1)",
                        "business_name": "=1+1",
                        "nys_registered_business": True,
                        "fte_count": 10,
                        "gross_receipts": 500000.0,
                        "expenses": [
                            {"description": "HVAC", "amount": 3000.0, "date": "2021-06-15"}
                        ],
                    }
                ]
            ),
            encoding="utf-8",
        )

        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "eligibility_validator.py"),
                "--input",
                str(input_path),
                "--output-dir",
                str(out_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr

        csv_file = next(out_dir.glob("screening_audit_*.csv"))
        json_file = next(out_dir.glob("screening_audit_*.json"))

        with csv_file.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))

        assert len(rows) == 1
        assert rows[0]["applicant_id"] == "'+SUM(1,1)"
        assert rows[0]["business_name"] == "'=1+1"
        assert not rows[0]["applicant_id"].lstrip(" ").startswith(FORMULA_PREFIXES)
        assert not rows[0]["business_name"].lstrip(" ").startswith(FORMULA_PREFIXES)

        audit_json = json.loads(json_file.read_text(encoding="utf-8"))
        assert audit_json["decisions"][0]["applicant_id"] == "+SUM(1,1)"
        assert audit_json["decisions"][0]["business_name"] == "=1+1"
