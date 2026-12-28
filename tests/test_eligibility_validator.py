"""Unit tests for the COVID-19 Capital Costs Tax Credit eligibility validator and CLI."""

import json
from pathlib import Path

import pytest

import eligibility_validator as ev

REPO_ROOT = Path(__file__).resolve().parent.parent


def make_valid_application(**overrides):
    """Return a baseline valid synthetic application payload with optional overrides."""
    payload = {
        "application_id": "APP-TEST-001",
        "business_name": "Synthetic Small Business LLC",
        "nys_registered_business": True,
        "fte_count": 25,
        "gross_receipts": 500000.00,
        "expenses": [
            {
                "description": "Air Filtration System",
                "amount": 2500.00,
                "date": "2021-06-15",
            }
        ],
    }
    payload.update(overrides)
    return payload


def test_valid_application_approved():
    """A compliant applicant is approved with full eligible expenses and no notices."""
    result = ev.validate_application(make_valid_application())

    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == pytest.approx(2500.00)


@pytest.mark.parametrize(
    ("fte_count", "expected_status", "expected_eligible"),
    [
        (0, "Approved", 2500.00),
        (ev.MAX_FULL_TIME_EMPLOYEES, "Approved", 2500.00),
        (ev.MAX_FULL_TIME_EMPLOYEES + 1, "Denied", 0.0),
    ],
)
def test_fte_boundary_values(fte_count, expected_status, expected_eligible):
    """FTE count must not exceed MAX_FULL_TIME_EMPLOYEES (100 inclusive)."""
    result = ev.validate_application(make_valid_application(fte_count=fte_count))

    assert result["status"] == expected_status
    assert result["calculated_eligible_expenses"] == pytest.approx(expected_eligible)
    if expected_status == "Denied":
        assert f"Exceeds maximum FTE limit of {ev.MAX_FULL_TIME_EMPLOYEES}." in result["reasons"]
    else:
        assert result["reasons"] == []


@pytest.mark.parametrize(
    ("gross_receipts", "expected_status", "expected_eligible"),
    [
        (0.0, "Approved", 2500.00),
        (ev.MAX_GROSS_RECEIPTS, "Approved", 2500.00),
        (ev.MAX_GROSS_RECEIPTS + 0.01, "Denied", 0.0),
    ],
)
def test_gross_receipts_boundary_values(gross_receipts, expected_status, expected_eligible):
    """Gross receipts must not exceed MAX_GROSS_RECEIPTS ($2,500,000.00 inclusive)."""
    result = ev.validate_application(make_valid_application(gross_receipts=gross_receipts))

    assert result["status"] == expected_status
    assert result["calculated_eligible_expenses"] == pytest.approx(expected_eligible)
    if expected_status == "Denied":
        assert (
            f"Exceeds gross receipts limit of ${ev.MAX_GROSS_RECEIPTS:,.2f}." in result["reasons"]
        )
    else:
        assert result["reasons"] == []


@pytest.mark.parametrize(
    ("expenses", "expected_status", "expected_eligible"),
    [
        (
            [
                {
                    "description": "Signage",
                    "amount": ev.MIN_QUALIFYING_EXPENSE - 0.01,
                    "date": "2021-05-01",
                }
            ],
            "Denied",
            0.0,
        ),
        (
            [
                {
                    "description": "Partition",
                    "amount": ev.MIN_QUALIFYING_EXPENSE,
                    "date": "2021-05-01",
                }
            ],
            "Approved",
            ev.MIN_QUALIFYING_EXPENSE,
        ),
        (
            [
                {"description": "Partition A", "amount": 1000.00, "date": "2021-05-01"},
                {"description": "Partition B", "amount": 1000.00, "date": "2021-05-02"},
            ],
            "Approved",
            2000.00,
        ),
    ],
)
def test_qualifying_expense_boundary_values(expenses, expected_status, expected_eligible):
    """Cumulative qualifying expenses must meet or exceed MIN_QUALIFYING_EXPENSE ($2,000.00)."""
    result = ev.validate_application(make_valid_application(expenses=expenses))

    assert result["status"] == expected_status
    assert result["calculated_eligible_expenses"] == pytest.approx(expected_eligible)
    if expected_status == "Denied":
        assert any("below the $2,000.00 minimum" in reason for reason in result["reasons"])
    else:
        assert result["reasons"] == []


def test_empty_expenses_denied():
    """An application with no expenses is denied with $0.00 eligible expenses."""
    result = ev.validate_application(make_valid_application(expenses=[]))

    assert result["status"] == "Denied"
    assert result["calculated_eligible_expenses"] == pytest.approx(0.0)
    assert (
        f"Total qualifying expenses ($0.00) are below the ${ev.MIN_QUALIFYING_EXPENSE:,.2f} minimum."
        in result["reasons"]
    )


@pytest.mark.parametrize(
    ("expense_date", "expected_status"),
    [
        ("2020-12-31", "Manual Review"),
        (ev.PROGRAM_START_DATE.isoformat(), "Approved"),
        (ev.PROGRAM_END_DATE.isoformat(), "Approved"),
        ("2023-01-01", "Manual Review"),
    ],
)
def test_expense_date_boundary_values(expense_date, expected_status):
    """Expenses must fall within PROGRAM_START_DATE through PROGRAM_END_DATE inclusive."""
    expenses = [{"description": "HVAC Upgrade", "amount": 3000.00, "date": expense_date}]
    result = ev.validate_application(make_valid_application(expenses=expenses))

    assert result["status"] == expected_status
    assert result["calculated_eligible_expenses"] == pytest.approx(3000.00)
    if expected_status == "Manual Review":
        expected_msg = (
            f"Expense 'HVAC Upgrade' dated {expense_date} is outside the statutory timeframe."
        )
        assert expected_msg in result["reasons"]
    else:
        assert result["reasons"] == []


def test_mixed_in_range_and_out_of_range_expenses():
    """An out-of-range expense alongside a valid expense flags Manual Review."""
    expenses = [
        {"description": "Valid Retrofit", "amount": 2500.00, "date": "2022-02-15"},
        {"description": "Late Purchase", "amount": 1500.00, "date": "2023-01-05"},
    ]
    result = ev.validate_application(make_valid_application(expenses=expenses))

    assert result["status"] == "Manual Review"
    assert result["calculated_eligible_expenses"] == pytest.approx(4000.00)
    assert result["reasons"] == [
        "Expense 'Late Purchase' dated 2023-01-05 is outside the statutory timeframe."
    ]


@pytest.mark.parametrize(
    ("overrides", "expected_status"),
    [
        ({"nys_registered_business": True}, "Approved"),
        ({"nys_registered_business": False}, "Denied"),
        ({}, "Denied"),
    ],
)
def test_nys_registration_checks(overrides, expected_status):
    """NYS business registration must be explicitly True; False or omitted is denied."""
    payload = make_valid_application()
    payload.pop("nys_registered_business")
    payload.update(overrides)

    result = ev.validate_application(payload)

    assert result["status"] == expected_status
    if expected_status == "Denied":
        assert result["calculated_eligible_expenses"] == pytest.approx(0.0)
        assert (
            "Applicant must be a registered business operating in New York State."
            in result["reasons"]
        )
    else:
        assert result["calculated_eligible_expenses"] == pytest.approx(2500.00)
        assert result["reasons"] == []


def test_missing_optional_numeric_fields_use_defaults():
    """Omitting fte_count and gross_receipts defaults both to 0 without error."""
    payload = make_valid_application()
    payload.pop("fte_count")
    payload.pop("gross_receipts")

    result = ev.validate_application(payload)

    assert result["status"] == "Approved"
    assert result["reasons"] == []
    assert result["calculated_eligible_expenses"] == pytest.approx(2500.00)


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


def test_evaluate_batch_and_cli_formats(tmp_path, capsys):
    """CLI supports text, markdown, and json formats and writes deterministic reports."""
    sample_path = REPO_ROOT / "data" / "sample_applications.json"
    applications = ev.load_applications(sample_path)
    summary = ev.evaluate_batch(applications)

    assert summary["total_applications"] == 8
    assert summary["status_counts"] == {"Approved": 2, "Manual Review": 2, "Denied": 4}
    assert summary["total_eligible_expenses"] == pytest.approx(19000.00)

    # Text format to stdout
    assert ev.main(["--input", str(sample_path), "--format", "text"]) == 0
    stdout_text = capsys.readouterr().out
    assert "Total Applications Evaluated: 8" in stdout_text
    assert "Main Street Cafe LLC" in stdout_text

    # JSON format to output file
    json_out = tmp_path / "report.json"
    assert (
        ev.main(["--input", str(sample_path), "--format", "json", "--output", str(json_out)]) == 0
    )
    parsed = json.loads(json_out.read_text(encoding="utf-8"))
    assert parsed["status_counts"] == {"Approved": 2, "Manual Review": 2, "Denied": 4}


def test_checked_in_sample_report_matches_cli_output(tmp_path):
    """The checked-in static Markdown report is deterministically reproducible by the CLI."""
    sample_path = REPO_ROOT / "data" / "sample_applications.json"
    checked_in_report = REPO_ROOT / "reports" / "sample_compliance_report.md"
    generated_report = tmp_path / "generated_report.md"

    exit_code = ev.main(
        ["--input", str(sample_path), "--format", "markdown", "--output", str(generated_report)]
    )

    assert exit_code == 0
    assert checked_in_report.exists()
    assert generated_report.read_text(encoding="utf-8") == checked_in_report.read_text(
        encoding="utf-8"
    )
