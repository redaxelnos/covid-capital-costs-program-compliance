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
