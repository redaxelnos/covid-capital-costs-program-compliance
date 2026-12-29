"""Streamlit AppTest coverage for keyboard-accessible expense form and heading hierarchy."""

import datetime
from pathlib import Path

from streamlit.testing.v1 import AppTest

import app as streamlit_app
from eligibility_validator import (
    MIN_QUALIFYING_EXPENSE,
    PROGRAM_END_DATE,
    PROGRAM_START_DATE,
    validate_application,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_PATH = REPO_ROOT / "app.py"


def _run_app() -> AppTest:
    """Create and run an AppTest instance for app.py."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=15)
    at.run()
    assert not at.exception
    return at


def _metric_map(at: AppTest) -> dict[str, str]:
    """Return a label -> value mapping for rendered st.metric widgets."""
    return {metric.label: metric.value for metric in at.metric}


def test_initial_expense_rows_and_inline_instructions():
    """Default expense rows render as native labeled controls with upfront inline instructions."""
    at = _run_app()

    # Existing AppTest index expectation: fte_count stays at number_input[0]
    assert at.number_input[0].label == "Full-Time Equivalent (FTE) Employees"
    assert at.number_input[1].label == "Annual Gross Receipts ($)"

    # Seeded default expense rows render with unique labels and keys
    default_df = streamlit_app._default_expenses_df()
    assert len(at.session_state[streamlit_app.EXPENSE_ROWS_SESSION_KEY]) == len(default_df)

    desc_1 = at.text_input(key="expense_description_1")
    amt_1 = at.number_input(key="expense_amount_1")
    date_1 = at.date_input(key="expense_date_1")
    rm_1 = at.button(key="remove_expense_1")

    desc_2 = at.text_input(key="expense_description_2")
    amt_2 = at.number_input(key="expense_amount_2")
    date_2 = at.date_input(key="expense_date_2")
    rm_2 = at.button(key="remove_expense_2")

    assert desc_1.label == "Expense 1 description"
    assert desc_1.value == "HVAC Air Purifier Installation"
    assert amt_1.label == "Expense 1 amount ($)"
    assert amt_1.value == 3500.0
    assert date_1.label == "Expense 1 date (YYYY-MM-DD)"
    assert date_1.value == datetime.date(2021, 8, 15)
    assert rm_1.label == "Remove expense 1"

    assert desc_2.label == "Expense 2 description"
    assert desc_2.value == "Outdoor Dining Structural Setup"
    assert amt_2.label == "Expense 2 amount ($)"
    assert amt_2.value == 5000.0
    assert date_2.label == "Expense 2 date (YYYY-MM-DD)"
    assert date_2.value == datetime.date(2021, 4, 10)
    assert rm_2.label == "Remove expense 2"

    add_btn = at.button(key="add_expense_row")
    assert add_btn.label == "Add expense"

    # Upfront inline instructions appear in markdown before/around the form controls
    markdown_texts = [md.value for md in at.markdown]
    instruction_matches = [
        text
        for text in markdown_texts
        if "Amount and date are required" in text
        and "YYYY-MM-DD" in text
        and PROGRAM_START_DATE.isoformat() in text
        and PROGRAM_END_DATE.isoformat() in text
        and f"${MIN_QUALIFYING_EXPENSE:,.2f}" in text
    ]
    assert len(instruction_matches) == 1

    # Confirm st.data_editor is no longer used in app.py
    assert "st.data_editor" not in APP_PATH.read_text(encoding="utf-8")


def test_add_populate_and_remove_middle_expense_row_preserves_values():
    """Adding a row and deleting a middle row uses monotonic IDs without shifting stale values."""
    at = _run_app()

    # Add a third row
    at.button(key="add_expense_row").click().run()
    assert not at.exception
    assert len(at.session_state[streamlit_app.EXPENSE_ROWS_SESSION_KEY]) == 3

    # Newly added blank row emits incomplete-row warning while keeping existing rows valid
    assert any("Row 3 is incomplete" in w.value for w in at.warning)

    # Populate row 3 with distinct values
    at.text_input(key="expense_description_3").set_value("Contactless POS Terminal").run()
    at.number_input(key="expense_amount_3").set_value(1500.0).run()
    at.date_input(key="expense_date_3").set_value(datetime.date(2022, 2, 20)).run()
    assert not at.exception
    assert not any("Row 3 is incomplete" in w.value for w in at.warning)

    metrics_with_three = _metric_map(at)
    assert metrics_with_three["Compliance Status"] == "Approved"
    assert metrics_with_three["Eligible Capital Costs"] == "$10,000.00"
    assert metrics_with_three["Submitted Expenses"] == "$10,000.00"

    # Remove the middle row (row_id=2)
    at.button(key="remove_expense_2").click().run()
    assert not at.exception

    remaining_ids = [row["id"] for row in at.session_state[streamlit_app.EXPENSE_ROWS_SESSION_KEY]]
    assert remaining_ids == [1, 3]

    # Row 1 and Row 3 keep their exact values and stable keys, with updated positional labels
    assert at.text_input(key="expense_description_1").label == "Expense 1 description"
    assert at.text_input(key="expense_description_1").value == "HVAC Air Purifier Installation"
    assert at.number_input(key="expense_amount_1").value == 3500.0

    assert at.text_input(key="expense_description_3").label == "Expense 2 description"
    assert at.text_input(key="expense_description_3").value == "Contactless POS Terminal"
    assert at.number_input(key="expense_amount_3").value == 1500.0
    assert at.date_input(key="expense_date_3").value == datetime.date(2022, 2, 20)
    assert at.button(key="remove_expense_3").label == "Remove expense 2"

    metrics_after_remove = _metric_map(at)
    assert metrics_after_remove["Eligible Capital Costs"] == "$5,000.00"
    assert metrics_after_remove["Submitted Expenses"] == "$5,000.00"

    # Adding another row after deletion uses monotonic ID 4 (never reuses deleted ID 2)
    at.button(key="add_expense_row").click().run()
    assert not at.exception
    new_ids = [row["id"] for row in at.session_state[streamlit_app.EXPENSE_ROWS_SESSION_KEY]]
    assert new_ids == [1, 3, 4]


def test_removing_all_expense_rows_does_not_crash_and_keeps_add_button():
    """Removing every expense row evaluates cleanly as Denied and still renders Add expense."""
    at = _run_app()

    at.button(key="remove_expense_1").click().run()
    assert not at.exception
    at.button(key="remove_expense_2").click().run()
    assert not at.exception

    assert at.session_state[streamlit_app.EXPENSE_ROWS_SESSION_KEY] == []
    metrics = _metric_map(at)
    assert metrics["Compliance Status"] == "Denied"
    assert metrics["Eligible Capital Costs"] == "$0.00"
    assert metrics["Submitted Expenses"] == "$0.00"

    # Add expense button remains available and can add a new row from the empty state
    at.button(key="add_expense_row").click().run()
    assert not at.exception
    assert [row["id"] for row in at.session_state[streamlit_app.EXPENSE_ROWS_SESSION_KEY]] == [3]


def test_validator_payload_parity_with_native_expense_form():
    """Single-applicant metrics match validate_application output for valid and out-of-window dates."""
    at = _run_app()

    # Parity on initial default state
    default_expenses, default_warnings = streamlit_app._extract_valid_expenses(
        streamlit_app._default_expenses_df()
    )
    assert default_warnings == []
    expected_default = validate_application(
        {
            "business_name": "Main Street Cafe LLC",
            "nys_registered_business": True,
            "fte_count": 12,
            "gross_receipts": 850000.0,
            "expenses": default_expenses,
        }
    )
    metrics = _metric_map(at)
    assert metrics["Compliance Status"] == expected_default["status"]
    assert (
        metrics["Eligible Capital Costs"]
        == f"${expected_default['calculated_eligible_expenses']:,.2f}"
    )
    assert metrics["Statutory Notices"] == str(len(expected_default["reasons"]))

    # Move row 1 date outside the statutory window -> triggers Manual Review
    at.date_input(key="expense_date_1").set_value(datetime.date(2020, 12, 15)).run()
    assert not at.exception

    expected_manual = validate_application(
        {
            "business_name": "Main Street Cafe LLC",
            "nys_registered_business": True,
            "fte_count": 12,
            "gross_receipts": 850000.0,
            "expenses": [
                {
                    "description": "HVAC Air Purifier Installation",
                    "amount": 3500.0,
                    "date": "2020-12-15",
                },
                {
                    "description": "Outdoor Dining Structural Setup",
                    "amount": 5000.0,
                    "date": "2021-04-10",
                },
            ],
        }
    )
    updated_metrics = _metric_map(at)
    assert updated_metrics["Compliance Status"] == expected_manual["status"] == "Manual Review"
    assert (
        updated_metrics["Eligible Capital Costs"]
        == f"${expected_manual['calculated_eligible_expenses']:,.2f}"
    )
    assert updated_metrics["Submitted Expenses"] == "$8,500.00"
    assert updated_metrics["Statutory Notices"] == str(len(expected_manual["reasons"]))


def test_ordered_heading_hierarchy_across_both_tabs():
    """Both tabs and sidebar follow h1 -> h2 -> h3 without skipped levels or bold pseudo-headings."""
    at = _run_app()

    # h1 (st.title)
    titles = [t.value for t in at.title]
    assert titles == ["NY ESD COVID-19 Capital Costs Tax Credit Simulator"]

    # h2 (st.header) in sidebar and main tabs
    assert [h.value for h in at.sidebar.header] == ["Statutory Parameters"]
    assert [h.value for h in at.main.header] == [
        "Single Applicant Eligibility Check",
        "Batch CSV Evaluation & NY County Analytics",
    ]

    # h3 (st.subheader) under each tab's h2
    assert [s.value for s in at.tabs[0].subheader] == [
        "Itemized Qualifying Capital Expenses",
        "Statutory Reason Codes / Notices",
    ]
    assert [s.value for s in at.tabs[1].subheader] == [
        "Regional Compliance Summary",
        "County-Level Compliance Summary",
        "Evaluated Applications & Audit Report Export",
    ]

    # No raw markdown ### headings or legacy bold section headings remain
    markdown_texts = [md.value for md in at.markdown]
    assert not any(text.lstrip().startswith("###") for text in markdown_texts)
    assert "**Itemized Qualifying Capital Expenses**" not in markdown_texts
    assert "**Statutory Reason Codes / Notices**" not in markdown_texts
    assert not any(
        text.startswith("**Statutory Reason Codes / Notices:**") for text in markdown_texts
    )
