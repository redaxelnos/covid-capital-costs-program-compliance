# COVID-19 Capital Costs Tax Credit Program: Compliance Simulator

![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Client Focus:** New York State (Empire State Development — NY ESD)

## Overview

This repository demonstrates how New York State statutory compliance rules for the **COVID-19 Capital Costs Tax Credit Program** are translated into an automated eligibility validation engine, an interactive Streamlit simulator, and county-level distribution analytics.

The application allows policy stakeholders and technical reviewers to:

- Evaluate individual small business applications against NY ESD statutory thresholds in real time.
- Run batch compliance evaluations on a bundled synthetic New York county dataset or upload custom CSV files.
- Explore interactive NY county and NY ESD regional summary charts (application counts by status, approval rates, and total eligible capital costs).
- Export downloadable audit reports in **CSV** or **JSON** format with statutory reason codes.

## NY ESD Statutory Rules Modeled

| Parameter | Statutory Threshold | Outcome on Violation |
| --- | --- | --- |
| Program Expense Window | `2021-01-01` to `2022-12-31` | `Manual Review` |
| Max Full-Time Employees (FTE) | `100` FTE | `Denied` |
| Max Annual Gross Receipts | `$2,500,000.00` | `Denied` |
| Min Qualifying Capital Expenses | `$2,000.00` | `Denied` |
| NYS Business Registration | Required (`True`) | `Denied` |

## Quick Start

### 1. Install Dependencies

Python 3.10, 3.11, and 3.12 are tested in CI.

```bash
pip install -r requirements.txt
```

### 2. Launch the Interactive Streamlit Simulator

```bash
streamlit run app.py
```

### 3. Run the Standalone CLI Validator

`eligibility_validator.py` has no Streamlit dependency and can be run directly with only the Python standard library:

```bash
python3 eligibility_validator.py
```

Expected output:

```text
Analyzing Application for: Main Street Cafe LLC
Compliance Status: Approved
Total Eligible Capital Costs: $8,500.00
```

You can also import `validate_application` in your own Python scripts:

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
print(result["status"], result["calculated_eligible_expenses"])
```

### 4. Run Unit Tests and Linting

```bash
pip install pytest ruff==0.17.6
pytest -v
ruff check .
ruff format --check .
```

## Configuration & Secrets

No API keys, database credentials, or environment variables are required to run `eligibility_validator.py` or `app.py`.

## Repository Contents

- `app.py`: Interactive Streamlit compliance simulator featuring single-applicant intake, batch CSV upload, NY county and regional analytics charts, and CSV/JSON audit report downloads.
- `eligibility_validator.py`: Standalone Python compliance validation engine implementing NY ESD statutory thresholds (`validate_application`) with zero web-framework dependencies.
- `batch_evaluator.py`: Pure-Python batch CSV parser, county/region aggregation helpers, and CSV/JSON audit report builders wrapping `eligibility_validator.py`.
- `data/sample_applications.csv`: Bundled synthetic, anonymized dataset of 40 fictional New York small business applications across all 10 NY ESD economic development regions.
- `test_eligibility_validator.py`: Root unit tests for `eligibility_validator.py`.
- `tests/test_eligibility_validator.py`: Extended `pytest` suite covering statutory thresholds, date boundaries, edge cases, batch evaluation, and audit report exports.
- `requirements.txt`: Dependencies (`streamlit`, `pandas`, `plotly`) for the interactive simulator.
- `pyproject.toml`: Ruff linting and formatting configuration.
- `.pre-commit-config.yaml`: Pre-commit hook definitions for formatting, YAML validation, and Ruff checks.
- `.github/workflows/python-package.yml`: GitHub Actions CI matrix running Ruff and `pytest` across Python 3.10, 3.11, and 3.12.

## Data Privacy Notice

This repository contains simulated frameworks, logic models, and synthetic sample records for portfolio demonstration purposes. All proprietary client data, real applicant PII, and specific SaaS source code from the original deployment have been excluded or anonymized.
