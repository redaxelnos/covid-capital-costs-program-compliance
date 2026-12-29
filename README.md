# COVID-19 Capital Costs Tax Credit Program: Compliance Simulator & Validator

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B.svg)

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Policy Domain:** New York State (Empire State Development — NY ESD)

## Overview

This repository demonstrates how statutory compliance rules for the New York State **COVID-19 Capital Costs Tax Credit Program** are translated into:

- A **zero-dependency Python eligibility validation library and batch CLI** (`eligibility_validator.py`) driven by versioned JSON rule configurations (`config/ny_esd_rules.json`).
- A **pure-Python batch evaluation and audit export layer** (`batch_evaluator.py`) supporting NY county and NY ESD regional aggregations.
- An **interactive Streamlit compliance simulator** (`app.py`) for single-applicant intake, batch CSV uploads, county/regional analytics charts, and downloadable CSV/JSON audit reports.
- A **policy-to-code traceability matrix** ([`docs/compliance_matrix.md`](docs/compliance_matrix.md)) and automated `pytest` test suite.

> **Note:** This repository contains simulated frameworks, logic models, and synthetic anonymized applicant records for portfolio demonstration purposes. All proprietary client data, real applicant PII, and production SaaS source code from the original deployment have been excluded or anonymized.

## Live Demo

> **Status:** `pending_deployment` (see [`portfolio-metadata.json`](portfolio-metadata.json)). A verified public deployment URL has not yet been linked. Deploy directly via [Streamlit Community Cloud](https://streamlit.io/cloud) using `app.py` as the entrypoint, or run locally using the instructions below. Once a public deployment URL is confirmed live, update `homepage_url` and `live_demo_status` in `portfolio-metadata.json`, link it here, and run `python scripts/sync_github_metadata.py`.

## Statutory Eligibility Rules

The validator evaluates each application against the parameters defined in [`config/ny_esd_rules.json`](config/ny_esd_rules.json) and exposed as module constants in `eligibility_validator.py`:

| Rule | Statutory Parameter | Requirement | Outcome on Violation |
| :--- | :--- | :--- | :--- |
| Business Size | `MAX_FULL_TIME_EMPLOYEES` | `fte_count <= 100` (non-negative number) | `Denied` |
| Gross Receipts | `MAX_GROSS_RECEIPTS` | `gross_receipts <= $2,500,000.00` (non-negative number) | `Denied` |
| Minimum Qualifying Expenses | `MIN_QUALIFYING_EXPENSE` | Total in-window eligible expenses `>= $2,000.00` | `Denied` |
| Qualifying Expense Window | `PROGRAM_START_DATE` – `PROGRAM_END_DATE` | `2021-01-01` through `2022-12-31` (`YYYY-MM-DD`) | `Manual Review` |
| State Registration | `nys_registered_business` | Must be boolean `true` | `Denied` |

### Decision Precedence and Expense Calculation

- **Strict Precedence:** `Denied` always overrides `Manual Review`, which overrides `Approved`.
- **Out-of-Window Expenses:** Expenses dated outside `2021-01-01` to `2022-12-31` are excluded from `calculated_eligible_expenses` and trigger a `Manual Review` notice (unless another rule causes the application to be `Denied`).
- **Denied Applications:** Any application with a final status of `Denied` reports `0.0` (`$0.00`) in `calculated_eligible_expenses`, while still returning all applicable failure and review notices.
- **Defensive Input Handling:** Missing required fields, negative numbers, invalid types, and malformed dates return structured validation outcomes instead of raising uncaught exceptions.

## Architecture & Workflow

```text
docs/compliance_matrix.md          (Policy-to-code statutory rule mapping)
config/ny_esd_rules.json           (Versioned NY ESD rule configuration)
            │
            ▼
eligibility_validator.py           (Stdlib validation engine + batch CLI)
            │
            ├──► batch_evaluator.py               (Batch CSV parser, county/region summaries, CSV/JSON audit exports)
            │         └──► app.py                 (Interactive Streamlit compliance simulator)
            ├──► data/sample_applications.csv     (40 synthetic NY small business applications across 10 NY ESD regions)
            ├──► data/sample_applications.json    (Synthetic anonymized JSON batch scenarios)
            ├──► reports/sample_compliance_report.md
            └──► tests/                           (Unit, boundary, CLI, caching, and docs validation tests)
```

## Repository Contents

| Path | Description |
| :--- | :--- |
| [`app.py`](app.py) | Interactive Streamlit compliance simulator with single-applicant intake, batch CSV upload, NY county/regional analytics charts, and CSV/JSON audit downloads. |
| [`eligibility_validator.py`](eligibility_validator.py) | Zero-dependency Python statutory validation engine (`validate_application`) and `argparse` batch screening CLI (`main`). |
| [`batch_evaluator.py`](batch_evaluator.py) | Pure-Python batch CSV evaluator, NY county/region aggregation helpers, and audit report builders wrapping `eligibility_validator.py`. |
| [`config/ny_esd_rules.json`](config/ny_esd_rules.json) | Versioned default NY ESD statutory rule configuration. |
| [`docs/compliance_matrix.md`](docs/compliance_matrix.md) | Policy-to-code traceability matrix mapping statutory rules to fields, thresholds, outcomes, and tests. |
| [`data/sample_applications.csv`](data/sample_applications.csv) | Synthetic dataset of 40 fictional New York small business applications across all 10 NY ESD regions for the Streamlit simulator. |
| [`data/sample_applications.json`](data/sample_applications.json) | Synthetic JSON applicant batch covering approvals, boundary values, denials, and manual review triggers. |
| [`samples/sample_batch.json`](samples/sample_batch.json) | Sample JSON cohort input for batch CLI screening. |
| [`samples/sample_batch.csv`](samples/sample_batch.csv) | Sample CSV cohort input for batch CLI screening. |
| [`reports/sample_compliance_report.md`](reports/sample_compliance_report.md) | Reproducible static compliance summary report. |
| [`tests/`](tests/) | Automated `pytest` suite covering statutory rules, batch CLI screening, caching, and documentation/metadata validation. |
| [`portfolio-metadata.json`](portfolio-metadata.json) | Standardized GitHub repository metadata manifest (`description`, `topics`, `homepage_url`, `entrypoint`, `live_demo_status`). |
| [`scripts/validate_readme_and_metadata.py`](scripts/validate_readme_and_metadata.py) | Zero-dependency CI validator checking README structure and `portfolio-metadata.json`. |
| [`scripts/sync_github_metadata.py`](scripts/sync_github_metadata.py) | Manual-dispatch script syncing `portfolio-metadata.json` to GitHub repository settings. |
| [`pyproject.toml`](pyproject.toml) | Ruff linting and formatting configuration. |
| [`requirements.txt`](requirements.txt) | Pinned dependencies (`streamlit`, `pandas`, `plotly`, dev/test tools) for running the interactive simulator and tests. |
| [`.github/workflows/docs-check.yml`](.github/workflows/docs-check.yml) | Standalone GitHub Actions workflow validating `README.md` and `portfolio-metadata.json`. |
| [`LICENSE`](LICENSE) | MIT License. |

## Local Setup & Usage

### Prerequisites

- Python 3.10+ (the standalone `eligibility_validator.py` CLI uses only the Python standard library; `app.py` requires the packages in `requirements.txt`).

### Installation

```bash
git clone https://github.com/redaxelnos/covid-capital-costs-program-compliance.git
cd covid-capital-costs-program-compliance
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Launch the Interactive Streamlit Simulator

```bash
streamlit run app.py
```

### Run the Standalone Batch CLI Validator

`eligibility_validator.py` has no Streamlit dependency and can be run directly with only the Python standard library:

```bash
python3 eligibility_validator.py --help
python3 eligibility_validator.py --input samples/sample_batch.json --output-dir audit_exports
python3 eligibility_validator.py --input samples/sample_batch.csv --rules config/ny_esd_rules.json --output-dir audit_exports
```

Each run validates the JSON rule configuration at startup, screens every record, prints a PII-free cohort summary to stdout, and writes timestamped CSV and JSON audit files to the output directory.

### Python Library Usage

```python
from eligibility_validator import validate_application

application = {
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

result = validate_application(application)
print(result["status"], result["calculated_eligible_expenses"])
```

## Configuration & Secrets

No API keys, database credentials, or environment variables are required to run `eligibility_validator.py` or `app.py`.

## Testing & Quality Checks

Run the unit test suite, Ruff checks, and documentation/metadata validator locally:

```bash
pytest -v
ruff check .
ruff format --check .
python3 scripts/validate_readme_and_metadata.py
```

## Data Sources & Governance

- **New York State Empire State Development (NY ESD):** Statutory eligibility thresholds and program guidelines for the COVID-19 Capital Costs Tax Credit Program (2021–2022 qualifying period), encoded in [`config/ny_esd_rules.json`](config/ny_esd_rules.json).
- **Synthetic Sample Records:** All bundled datasets in `data/` and `samples/` are fictional and anonymized for portfolio demonstration. No proprietary client data, real applicant PII, or production SaaS deployment code is included.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
