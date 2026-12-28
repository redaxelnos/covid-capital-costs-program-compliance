# COVID-19 Capital Costs Tax Credit Program: Compliance Validation Library & CLI

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Policy Domain:** New York State (Empire State Development - NY ESD)

## Overview

This repository provides a self-contained, zero-dependency Python compliance validation library, policy-to-code traceability matrix, batch evaluation CLI, and automated `pytest` test suite modeled on the New York State COVID-19 Capital Costs Tax Credit Program.

It demonstrates how legislative eligibility criteria—business size limits, gross receipts caps, minimum qualifying capital expenses, statutory date windows, and state business registration requirements—are translated into deterministic programmatic rules, verifiable unit tests, and auditable batch compliance reports.

## Architecture & Workflow

```text
docs/compliance_matrix.md          (Policy-to-code statutory rule mapping)
            │
            ▼
eligibility_validator.py           (Standard-library validation engine + batch CLI)
            │
            ├──► data/sample_applications.json     (Synthetic anonymized applicant batch)
            ├──► reports/sample_compliance_report.md (Reproducible Markdown summary report)
            └──► tests/test_eligibility_validator.py (Boundary & CLI pytest suite)
```

- **Runtime Dependencies:** Python standard library only (`argparse`, `datetime`, `json`, `pathlib`). Compatible with Python 3.9, 3.10, and 3.11+.
- **Test & Lint Tooling:** `pytest` and `flake8`, verified automatically via GitHub Actions (`.github/workflows/python-package.yml`).

## Repository Contents

| Path | Description |
| --- | --- |
| [`eligibility_validator.py`](eligibility_validator.py) | Statutory eligibility validation engine (`validate_application`) and `argparse` batch CLI (`main`). |
| [`docs/compliance_matrix.md`](docs/compliance_matrix.md) | Policy-to-code traceability matrix mapping each NY ESD statutory rule to its input field, threshold, status, reason message, code reference, and unit tests. |
| [`data/sample_applications.json`](data/sample_applications.json) | Bundled synthetic, anonymized batch dataset of 8 applicant scenarios covering approvals, boundary values, denials, and manual review triggers. |
| [`reports/sample_compliance_report.md`](reports/sample_compliance_report.md) | Reproducible static compliance summary report generated from `data/sample_applications.json`. |
| [`tests/test_eligibility_validator.py`](tests/test_eligibility_validator.py) | `pytest` unit test suite verifying statutory boundaries, defaults, batch aggregation, CLI output formats, and report reproducibility. |
| [`.github/workflows/python-package.yml`](.github/workflows/python-package.yml) | GitHub Actions CI workflow running `flake8` and `pytest` across Python 3.9, 3.10, and 3.11. |

## CLI Usage

Run the batch validator against the bundled synthetic dataset (outputs plain text to stdout by default):

```bash
python3 eligibility_validator.py
```

Evaluate a specific JSON file and print a structured JSON summary:

```bash
python3 eligibility_validator.py --input data/sample_applications.json --format json
```

Regenerate the static Markdown compliance summary report:

```bash
python3 eligibility_validator.py \
  --input data/sample_applications.json \
  --format markdown \
  --output reports/sample_compliance_report.md
```

### Library Usage

`validate_application` can also be imported directly with zero third-party runtime dependencies:

```python
from eligibility_validator import validate_application

application = {
    "business_name": "Main Street Cafe LLC",
    "nys_registered_business": True,
    "fte_count": 12,
    "gross_receipts": 850000.00,
    "expenses": [
        {"description": "HVAC Air Purifier Installation", "amount": 3500.00, "date": "2021-08-15"},
        {"description": "Outdoor Dining Structural Setup", "amount": 5000.00, "date": "2021-04-10"},
    ],
}

result = validate_application(application)
print(result["status"], result["calculated_eligible_expenses"])
```

## Testing & Linting

Run the test suite locally:

```bash
pytest -v
```

Run the same `flake8` checks executed in GitHub Actions:

```bash
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
flake8 . --count --exit-zero --max-complexity=10 --max-line-length=127 --statistics
```

## Data Governance & Disclaimer

This repository contains simulated compliance frameworks, synthetic applicant records, and portfolio documentation for demonstration purposes. All proprietary client data, personally identifiable information (PII), and original SaaS deployment code have been excluded or anonymized.
