# COVID-19 Capital Costs Tax Credit Program: Compliance Validator

![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)

- **Author:** Alexander Morrison, MPP
- **Role:** Program Strategy Manager / Policy Researcher
- **Program Context:** New York State (Empire State Development - NY ESD)

## Overview

This repository provides a self-contained, zero-dependency Python eligibility validation engine simulating the statutory compliance rules of the New York State COVID-19 Capital Costs Tax Credit Program.

It translates core program requirements—business size caps, gross receipts thresholds, state registration, minimum qualifying expenses, and eligible expense date windows—into a deterministic validation module and command-line interface (CLI) built solely on the Python standard library.

## Statutory Eligibility Rules

The validator evaluates each application against the following parameters defined in `eligibility_validator.py`:

| Rule | Statutory Parameter | Requirement |
| :--- | :--- | :--- |
| Business Size | `MAX_FULL_TIME_EMPLOYEES` | `fte_count <= 100` (non-negative number) |
| Gross Receipts | `MAX_GROSS_RECEIPTS` | `gross_receipts <= $2,500,000.00` (non-negative number) |
| Minimum Qualifying Expenses | `MIN_QUALIFYING_EXPENSE` | Total in-window eligible expenses `>= $2,000.00` |
| Qualifying Expense Window | `PROGRAM_START_DATE` – `PROGRAM_END_DATE` | `2021-01-01` through `2022-12-31` (`YYYY-MM-DD`) |
| State Registration | `nys_registered_business` | Must be boolean `true` |

### Decision Precedence and Expense Calculation

- **Strict Precedence:** `Denied` always overrides `Manual Review`, which overrides `Approved`.
- **Out-of-Window Expenses:** Expenses dated outside `2021-01-01` to `2022-12-31` are excluded from `calculated_eligible_expenses` and trigger a `Manual Review` notice (unless another rule causes the application to be `Denied`).
- **Denied Applications:** Any application with a final status of `Denied` always reports `0.0` (`$0.00`) in `calculated_eligible_expenses`, while still returning all applicable failure and out-of-window notices.
- **Input Validation:** Missing required fields, negative numbers, invalid types, and malformed dates return structured `Denied` validation errors instead of raising uncaught exceptions.

## Repository Contents

| Path | Description |
| :--- | :--- |
| `eligibility_validator.py` | Eligibility validation engine (`validate_application`) and standard-library CLI (`argparse`). |
| `tests/test_eligibility_validator.py` | `pytest` unit and CLI test suite covering decision precedence, statutory boundaries, input validation, and CLI options. |
| `tests/conftest.py` | Pytest configuration ensuring the repository root is importable. |
| `pyproject.toml` | Ruff linting and formatting configuration. |
| `.pre-commit-config.yaml` | Pre-commit hook configuration for whitespace, YAML, merge conflicts, and Ruff. |
| `.github/workflows/python-package.yml` | GitHub Actions CI workflow running Ruff and `pytest` on Python 3.10, 3.11, and 3.12. |
| `AGENTS.md` | Local code quality and linting standards. |
| `README.md` | Project overview, statutory rules, and usage documentation. |

## Local Setup & Usage

No third-party runtime dependencies, API keys, or environment variables are required (Python 3.10+ standard library only).

```bash
git clone https://github.com/redaxelnos/covid-capital-costs-program-compliance.git
cd covid-capital-costs-program-compliance
```

### CLI Commands

Show available options:

```bash
python3 eligibility_validator.py --help
```

Run the built-in sample application:

```bash
python3 eligibility_validator.py --demo
```

Run the built-in sample application with JSON output:

```bash
python3 eligibility_validator.py --demo --format json
```

Evaluate a custom JSON application file (text or JSON output):

```bash
python3 eligibility_validator.py --input application.json
python3 eligibility_validator.py --input application.json --format json
```

### Example Application Payload (`application.json`)

```json
{
  "business_name": "Main Street Cafe LLC",
  "nys_registered_business": true,
  "fte_count": 12,
  "gross_receipts": 850000.0,
  "expenses": [
    {
      "description": "HVAC Air Purifier Installation",
      "amount": 3500.0,
      "date": "2021-08-15"
    },
    {
      "description": "Outdoor Dining Structural Setup",
      "amount": 5000.0,
      "date": "2021-04-10"
    }
  ]
}
```

### Python API

```python
from eligibility_validator import validate_application

result = validate_application(
    {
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
)
# Returns:
# {
#     "status": "Approved" | "Manual Review" | "Denied",
#     "reasons": [...],
#     "calculated_eligible_expenses": 8500.0,
# }
```

## Development & Testing

Install development tools (`pytest` and `ruff==0.17.6`) and run the CI checks locally:

```bash
pip install ruff==0.17.6 pytest
ruff check .
ruff format --check .
pytest
```

> **Note:** This repository contains a simulated compliance validation framework for portfolio demonstration purposes. All proprietary client data, PII, and production SaaS source code have been excluded or anonymized.
