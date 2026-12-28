# COVID-19 Capital Costs Tax Credit Program: Compliance Validator

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Program Context:** New York State (Empire State Development - NY ESD)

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

- `eligibility_validator.py` — Eligibility validation engine (`validate_application`) and standard-library CLI (`argparse`).
- `tests/test_eligibility_validator.py` — `pytest` unit and CLI test suite covering decision precedence, statutory boundaries, input validation, and CLI options.
- `.github/workflows/python-package.yml` — GitHub Actions CI workflow running `flake8` and `pytest` on Python 3.9, 3.10, and 3.11.
- `README.md` — Project overview, statutory rules, and usage documentation.

## Usage

No third-party runtime dependencies are required (Python 3.9+ standard library only).

### CLI Commands

Show available options:

```bash
python eligibility_validator.py --help
```

Run the built-in sample application:

```bash
python eligibility_validator.py --demo
```

Run the built-in sample application with JSON output:

```bash
python eligibility_validator.py --demo --format json
```

Evaluate a custom JSON application file (text or JSON output):

```bash
python eligibility_validator.py --input application.json
python eligibility_validator.py --input application.json --format json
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

result = validate_application(applicant_payload)
# Returns:
# {
#     "status": "Approved" | "Manual Review" | "Denied",
#     "reasons": [...],
#     "calculated_eligible_expenses": 8500.0,
# }
```

## Development & Testing

Install development tools (`pytest` and `flake8`) and run the CI checks locally:

```bash
pip install pytest flake8
pytest
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
flake8 . --count --max-complexity=10 --max-line-length=127 --statistics
```

> **Note:** This repository contains a simulated compliance validation framework for portfolio demonstration purposes. All proprietary client data, PII, and production SaaS source code have been excluded or anonymized.
# COVID-19 Capital Costs Tax Credit Program: Compliance & Distribution Platform

![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Client Focus:** New York State (Empire State Development - NY ESD)

## Overview

This repository outlines the structural framework, compliance logic, and geographic data analysis architecture developed for the implementation of the COVID-19 Capital Costs Tax Credit Program.

Administered via a centralized SaaS platform, this initiative provided financial relief to small businesses that incurred qualifying structural and operational costs to comply with COVID-19 safety guidelines. The primary challenge was translating complex state and federal statutory requirements into a seamless, automated digital application pipeline and dashboard for government stakeholders.

## Project Scope & Methodologies

### 1. Statutory Compliance & Scope Analysis
- Translated legislative text (state and federal rules) into definitive technical requirements for the SaaS application portal.
- Developed eligibility logic matrices to verify applicant criteria (e.g., maximum employee counts, gross receipts thresholds, and qualifying expense date ranges).
- Ensured audit-readiness and strict data governance in the handling of tax IDs, financial records, and grant distributions.

### 2. Eligibility Verification Engine
- Designed the workflow for automated and manual review of application documents (receipts, tax returns, safety protocol documentation).
- Implemented fraud-prevention guardrails and standardized approval/denial workflows to maintain program integrity.

### 3. Geographic & Fiscal Impact Analysis
- Utilized GIS mapping and heat maps to visualize program reach, identifying underserved rural and urban corridors.
- Performed gap analysis on program distribution to assess cost efficiency and ensure equitable allocation of the state's tax credit funds.
- Built executive-level dashboards for government clients, providing real-time insights into fund depletion, application volume, and demographic impact.

## Repository Contents

| Path | Description |
| --- | --- |
| `eligibility_validator.py` | Python eligibility validation library and batch CLI screening runner with externalized rule loading and structured CSV/JSON audit export. |
| `config/ny_esd_rules.json` | Versioned default NY ESD statutory rule configuration (employee cap, gross receipts cap, minimum qualifying expense, and qualifying date window). |
| `samples/sample_batch.json` & `samples/sample_batch.csv` | Sample cohort input files for testing batch screening and audit exports. |
| `test_eligibility_validator.py` | Core unit tests for `validate_application` statutory rule checks. |
| `tests/test_batch_cli_screening.py` | Automated unit tests covering rule validation, malformed input handling, decision precedence, batch ingestion, and CLI audit export. |
| `/docs/compliance_matrix.md` | *(Placeholder)* Documentation of the policy-to-product translation mapping. |
| `/analysis/spatial_distribution.ipynb` | *(Placeholder)* Jupyter notebook demonstrating GIS heat-mapping of fund distribution across NY counties. |

## Local Setup & Usage

### Prerequisites
- Python 3.9+ (uses only the Python standard library; no third-party packages or API keys are required).

### Installation
```bash
git clone https://github.com/redaxelnos/covid-capital-costs-program-compliance.git
cd covid-capital-costs-program-compliance
```

### Run the Eligibility Validator (Batch CLI)
Run batch eligibility screening using only the Python standard library:

```bash
python3 eligibility_validator.py --input samples/sample_batch.json --output-dir audit_exports
python3 eligibility_validator.py --input samples/sample_batch.csv --rules config/ny_esd_rules.json --output-dir audit_exports
```

Each run validates the JSON rule configuration at startup, screens every record (routing malformed dates or invalid fields to `Manual Review` without crashing the batch and preserving `Denied` precedence over `Manual Review`), prints a PII-free cohort summary to stdout, and writes timestamped CSV and JSON audit files to the output directory.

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

## Configuration & Secrets

No API keys, database credentials, or environment variables are required to run `eligibility_validator.py`.

## Technologies & Skills

- **Policy & Compliance:** Federal/State Regulatory Analysis, Statutory Translation, Audit Preparation.
- **Data & Analytics:** GIS Mapping, Spatial Analysis, Heat Maps, Gap Analysis, Python (Pandas, GeoPandas).
- **Product & Program Management:** SaaS Implementation, Agile/Waterfall methodologies, Executive Advisory, Stakeholder Liaison.

> **Note:** This repository contains simulated frameworks and logic models for portfolio demonstration purposes. All proprietary client data, PII, and specific SaaS source code from the original Forward deployment have been excluded or anonymized.
