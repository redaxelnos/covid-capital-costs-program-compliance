# NY ESD COVID-19 Capital Costs Tax Credit: Policy-to-Code Compliance Matrix

This document maps each statutory eligibility criterion for the simulated New York State Empire State Development (NY ESD) COVID-19 Capital Costs Tax Credit Program directly to its implementation in [`eligibility_validator.py`](../eligibility_validator.py) and its automated unit tests in [`tests/test_eligibility_validator.py`](../tests/test_eligibility_validator.py).

## 1. Statutory Parameters

All configurable program constants are defined at module scope in [`eligibility_validator.py`](../eligibility_validator.py#L17-L21):

| Constant | Value | Policy Meaning | Code Reference |
| --- | --- | --- | --- |
| `PROGRAM_START_DATE` | `2021-01-01` | Earliest qualifying expense incurrence date (inclusive) | `eligibility_validator.py:L17` |
| `PROGRAM_END_DATE` | `2022-12-31` | Latest qualifying expense incurrence date (inclusive) | `eligibility_validator.py:L18` |
| `MAX_FULL_TIME_EMPLOYEES` | `100` | Maximum allowed full-time equivalent (FTE) employee count (inclusive) | `eligibility_validator.py:L19` |
| `MAX_GROSS_RECEIPTS` | `2500000.00` ($2,500,000.00) | Maximum allowed annual gross receipts (inclusive) | `eligibility_validator.py:L20` |
| `MIN_QUALIFYING_EXPENSE` | `2000.00` ($2,000.00) | Minimum cumulative qualifying capital expenses required (inclusive) | `eligibility_validator.py:L21` |

## 2. Policy-to-Code Compliance Matrix

Each incoming application payload (`applicant_data: dict`) is evaluated sequentially by `validate_application(applicant_data)` in [`eligibility_validator.py`](../eligibility_validator.py#L27-L77). Applications start with a default status of `Approved` and transition according to the rules below:

| Rule ID | Statutory Criterion | Input Field & Type | Threshold / Trigger Condition | Outcome Status | Reason Message Format | Code Reference | Unit Test Coverage |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **RULE-01** | Small Business Size Cap (FTE Count) | `fte_count` (`int`, default `0`) | `fte_count > MAX_FULL_TIME_EMPLOYEES` (`> 100`) | `Denied` | `Exceeds maximum FTE limit of 100.` | `eligibility_validator.py:L40-L43` | `test_fte_boundary_values`, `test_missing_optional_numeric_fields_use_defaults` |
| **RULE-02** | Annual Gross Receipts Cap | `gross_receipts` (`float`, default `0.0`) | `gross_receipts > MAX_GROSS_RECEIPTS` (`> $2,500,000.00`) | `Denied` | `Exceeds gross receipts limit of $2,500,000.00.` | `eligibility_validator.py:L45-L48` | `test_gross_receipts_boundary_values`, `test_missing_optional_numeric_fields_use_defaults` |
| **RULE-03** | Minimum Qualifying Capital Expenses | `expenses` (`list[dict]` with numeric `amount`, default `[]`) | `sum(amount) < MIN_QUALIFYING_EXPENSE` (`< $2,000.00`) | `Denied` | `Total qualifying expenses ($<total>) are below the $2,000.00 minimum.` | `eligibility_validator.py:L50-L57` | `test_qualifying_expense_boundary_values`, `test_empty_expenses_denied` |
| **RULE-04** | Qualifying Expense Date Window | `expenses[].date` (`str`, `YYYY-MM-DD`) and `expenses[].description` (`str`) | `not (PROGRAM_START_DATE <= exp_date <= PROGRAM_END_DATE)` (`< 2021-01-01` or `> 2022-12-31`) | `Manual Review` | `Expense '<description>' dated <YYYY-MM-DD> is outside the statutory timeframe.` | `eligibility_validator.py:L59-L66` | `test_expense_date_boundary_values`, `test_mixed_in_range_and_out_of_range_expenses` |
| **RULE-05** | New York State Business Registration | `nys_registered_business` (`bool`, default `False`) | `not nys_registered_business` (`False` or omitted) | `Denied` | `Applicant must be a registered business operating in New York State.` | `eligibility_validator.py:L68-L71` | `test_nys_registration_checks` |

## 3. Output Contract

`validate_application(applicant_data)` returns a dictionary (`eligibility_validator.py:L73-L77`) with three keys:

| Output Field | Type | Description |
| --- | --- | --- |
| `status` | `str` | Final determination: `"Approved"`, `"Manual Review"`, or `"Denied"`. |
| `reasons` | `list[str]` | Ordered list of compliance notices appended for each triggered rule. Empty (`[]`) when approved. |
| `calculated_eligible_expenses` | `float` | Sum of all reported expense `amount` values when `status != "Denied"`; `0.0` when `status == "Denied"`. |

## 4. Boundary & Governance Notes

- **Inclusive Thresholds**: An applicant with `fte_count == 100`, `gross_receipts == 2500000.00`, cumulative `expenses == 2000.00`, expense dates on `2021-01-01` or `2022-12-31`, and `nys_registered_business == True` satisfies all statutory criteria and receives `Approved`.
- **Sequential Rule Evaluation**: Rules 1 through 5 are evaluated in sequence so all applicable notices are collected in `reasons`. Because Rule 4 assigns `status = "Manual Review"` and Rule 5 assigns `status = "Denied"`, reviewers should consult both `status` and the full `reasons` list during audit review.
- **Synthetic Data Only**: All datasets and sample reports in this repository (`data/sample_applications.json` and `reports/sample_compliance_report.md`) use synthetic, anonymized applicant records with no proprietary client data or PII.
