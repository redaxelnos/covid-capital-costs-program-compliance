# COVID-19 Capital Costs Tax Credit Program: Compliance & Distribution Platform

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)

- **Author:** Alexander Morrison, MPP
- **Role:** Program Strategy Manager / Policy Researcher
- **Client Focus:** New York State (Empire State Development — NY ESD)

## Overview

This repository outlines the structural framework, statutory compliance logic, and eligibility validation architecture developed for the implementation of the **COVID-19 Capital Costs Tax Credit Program**.

Administered via a centralized SaaS platform, this initiative provided financial relief to small businesses that incurred qualifying structural and operational costs to comply with COVID-19 safety guidelines. The primary challenge was translating complex state and federal statutory requirements into a deterministic, automated digital application pipeline and executive reporting workflow for government stakeholders.

## Live Demo

This repository is a standalone Python compliance library and simulation script rather than a hosted web dashboard. See [Local Setup & Usage](#local-setup--usage) below to run the eligibility validation engine and automated test suite locally.

## Project Scope & Methodologies

### 1. Statutory Compliance & Scope Analysis
- Translated legislative text (state and federal rules) into definitive technical requirements for the SaaS application portal.
- Developed eligibility logic matrices to verify applicant criteria (maximum FTE counts, gross receipts thresholds, minimum qualifying expenses, and statutory expense date ranges).
- Ensured audit-readiness and strict data governance in the handling of tax IDs, financial records, and grant distributions.

### 2. Eligibility Verification Engine
- Designed workflows for automated and manual review of application documents (receipts, tax returns, safety protocol documentation).
- Implemented fraud-prevention guardrails and standardized `Approved` / `Denied` / `Manual Review` decision paths to maintain program integrity.

### 3. Geographic & Fiscal Impact Analysis
- Utilized GIS mapping and heat maps to visualize program reach and identify underserved rural and urban corridors.
- Performed gap analysis on program distribution to assess cost efficiency and equitable allocation of state tax credit funds.
- Built executive-level dashboards for government clients, providing real-time insights into fund depletion, application volume, and demographic impact.

## Repository Contents

| Path | Description |
| --- | --- |
| `eligibility_validator.py` | Python compliance validation engine translating NY ESD statutory business rules into programmatic eligibility checks. |
| `test_eligibility_validator.py` | Unit tests verifying approval, boundary, denial, and manual review decision paths. |
| `requirements.txt` | Pinned development and CI dependencies (`ruff`, `pytest`). |
| `pyproject.toml` | Ruff lint and formatting configuration. |
| `.pre-commit-config.yaml` | Local pre-commit hooks for formatting, linting, and YAML/merge-conflict checks. |
| `.github/workflows/python-package.yml` | Automated GitHub Actions CI workflow running Ruff lint/format checks, syntax/import checks, and `pytest`. |

## Local Setup & Usage

### Prerequisites
- Python 3.9+ (runtime `eligibility_validator.py` uses only the Python standard library; `requirements.txt` provides pinned `ruff` and `pytest` for development and CI).

### Installation

```bash
git clone https://github.com/redaxelnos/covid-capital-costs-program-compliance.git
cd covid-capital-costs-program-compliance
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run the Eligibility Validator

Execute the built-in sample application check directly with Python:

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

### Run Linting, Formatting, and Unit Tests

```bash
ruff check .
ruff format --check .
pytest -v
```

## Environment Variables & Secrets

No API keys, database credentials, or environment variables are required to run this repository.

## Data Sources & Attribution

- **New York State Empire State Development (NY ESD):** Statutory eligibility thresholds and program guidelines for the COVID-19 Capital Costs Tax Credit Program (2021–2022 qualifying period).
- **Simulated Payloads:** All sample applications in `eligibility_validator.py` and `test_eligibility_validator.py` are synthetic for portfolio demonstration purposes. No proprietary client data, PII, or production SaaS source code is included.

## Technologies & Skills

- **Policy & Compliance:** Federal/State Regulatory Analysis, Statutory Translation, Audit Preparation.
- **Data & Analytics:** GIS Mapping, Spatial Analysis, Heat Maps, Gap Analysis, Python (Pandas, GeoPandas).
- **Product & Program Management:** SaaS Implementation, Agile/Waterfall methodologies, Executive Advisory, Stakeholder Liaison.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
