# COVID-19 Capital Costs Tax Credit Program: Compliance Validation Library & CLI

![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)

**Author:** Alexander Morrison, MPP
**Role:** Program Strategy Manager / Policy Researcher
**Policy Domain:** New York State (Empire State Development - NY ESD)

## Overview

This repository provides a self-contained, zero-dependency Python compliance validation library, policy-to-code traceability matrix, batch evaluation CLI, and automated `pytest` test suite modeled on the New York State COVID-19 Capital Costs Tax Credit Program.
# COVID-19 Capital Costs Tax Credit Program: Compliance Simulator
# COVID-19 Capital Costs Tax Credit Program: Compliance & Distribution Platform

It demonstrates how legislative eligibility criteria—business size limits, gross receipts caps, minimum qualifying capital expenses, statutory date windows, and state business registration requirements—are translated into deterministic programmatic rules, verifiable unit tests, and auditable batch compliance reports.
**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Client Focus:** New York State (Empire State Development — NY ESD)

## Overview

This repository outlines the structural framework, statutory compliance logic, and analytical methodology developed for the implementation of the **COVID-19 Capital Costs Tax Credit Program**.

Administered via a centralized SaaS platform, this initiative provided financial relief to small businesses that incurred qualifying structural and operational costs to comply with COVID-19 safety guidelines. The primary challenge was translating complex state and federal statutory requirements into an automated digital application pipeline and executive dashboard for government stakeholders.

> **Note:** This repository contains simulated frameworks and logic models for portfolio demonstration purposes. All proprietary client data, PII, and production SaaS source code from the original deployment have been excluded or anonymized.

## Live Demo

This repository is a standalone Python compliance logic demonstration (`eligibility_validator.py`) with no hosted web frontend. Run it locally using the setup instructions below.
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

![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Client Focus:** New York State (Empire State Development — NY ESD)

## Overview

This repository demonstrates how New York State statutory compliance rules for the **COVID-19 Capital Costs Tax Credit Program** are translated into an automated eligibility validation engine, an interactive Streamlit simulator, and county-level distribution analytics.

The application allows policy stakeholders and technical reviewers to:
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

## Architecture & Workflow

```text
docs/compliance_matrix.md          (Policy-to-code statutory rule mapping)
            │
            ▼
eligibility_validator.py           (Standard-library validation engine + batch CLI)
            │
            ├──► data/sample_applications.json       (Synthetic anonymized applicant batch)
            ├──► reports/sample_compliance_report.md (Reproducible Markdown summary report)
            └──► tests/test_eligibility_validator.py (Boundary & CLI pytest suite)
```

- **Runtime Dependencies:** Python standard library only (`argparse`, `datetime`, `json`, `pathlib`). Tested in CI on Python 3.10, 3.11, and 3.12.
- **Test & Lint Tooling:** `pytest` and `ruff` (configured in `pyproject.toml` and `.pre-commit-config.yaml`), verified automatically via GitHub Actions (`.github/workflows/python-package.yml`).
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
### 1. Statutory Compliance & Scope Analysis
- Translated state and federal legislative text into definitive technical requirements for the SaaS application portal.
- Developed eligibility logic matrices verifying applicant criteria (maximum FTE counts, gross receipts thresholds, and qualifying expense date ranges).
- Maintained audit-readiness and strict data governance for tax IDs, financial records, and grant distributions.

### 2. Eligibility Verification Engine
- Designed workflows for automated and manual review of application documents (receipts, tax returns, and safety protocol documentation).
- Implemented fraud-prevention guardrails and standardized `Approved` / `Denied` / `Manual Review` decision paths.

### 3. Geographic & Fiscal Impact Analysis
- Applied GIS mapping and heat maps to visualize program reach and identify underserved rural and urban corridors.
- Performed gap analysis on program distribution to evaluate cost efficiency and equitable allocation of state tax credit funds.
- Built executive dashboards for government stakeholders tracking fund depletion, application volume, and demographic impact.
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

### 1. Install Dependencies

Python 3.10, 3.11, and 3.12 are tested in CI.
| Path | Description |
| --- | --- |
| [`eligibility_validator.py`](eligibility_validator.py) | Statutory eligibility validation engine (`validate_application`) and `argparse` batch CLI (`main`). |
| [`docs/compliance_matrix.md`](docs/compliance_matrix.md) | Policy-to-code traceability matrix mapping each NY ESD statutory rule to its input field, threshold, status, reason message, code reference, and unit tests. |
| [`data/sample_applications.json`](data/sample_applications.json) | Bundled synthetic, anonymized batch dataset of 8 applicant scenarios covering approvals, boundary values, denials, and manual review triggers. |
| [`reports/sample_compliance_report.md`](reports/sample_compliance_report.md) | Reproducible static compliance summary report generated from `data/sample_applications.json`. |
| [`tests/test_eligibility_validator.py`](tests/test_eligibility_validator.py) | `pytest` unit test suite verifying statutory boundaries, defaults, batch aggregation, CLI output formats, and report reproducibility. |
| [`test_eligibility_validator.py`](test_eligibility_validator.py) | Root-level `pytest` unit tests covering core `validate_application` compliance scenarios. |
| [`pyproject.toml`](pyproject.toml) | Ruff lint and formatting configuration. |
| [`.pre-commit-config.yaml`](.pre-commit-config.yaml) | Pre-commit hook configuration for whitespace, YAML, merge-conflict, and Ruff checks. |
| [`.github/workflows/python-package.yml`](.github/workflows/python-package.yml) | GitHub Actions CI workflow running `ruff` and `pytest` across Python 3.10, 3.11, and 3.12. |
| `eligibility_validator.py` | Sample Python framework translating NY ESD statutory business rules into programmatic validation checks (`validate_application`). |
| `requirements.txt` | Minimal pinned CI/development dependencies (`flake8`, `pytest`). `eligibility_validator.py` itself uses only the Python standard library. |
| `.github/workflows/python-package.yml` | GitHub Actions workflow running `flake8` linting and `pytest` across Python 3.9, 3.10, and 3.11. |
| `LICENSE` | MIT License. |
| `eligibility_validator.py` | Python compliance validation engine translating NY ESD statutory business rules into programmatic eligibility checks. |
| `test_eligibility_validator.py` | Unit tests verifying approval, boundary, denial, and manual review decision paths. |
| `requirements.txt` | Pinned development and CI dependencies (`ruff`, `pytest`). |
| `pyproject.toml` | Ruff lint and formatting configuration. |
| `.pre-commit-config.yaml` | Local pre-commit hooks for formatting, linting, and YAML/merge-conflict checks. |
| `.github/workflows/python-package.yml` | Automated GitHub Actions CI workflow running Ruff lint/format checks, syntax/import checks, and `pytest`. |
| `eligibility_validator.py` | Python eligibility validation library and batch CLI screening runner with externalized rule loading and structured CSV/JSON audit export. |
| `config/ny_esd_rules.json` | Versioned default NY ESD statutory rule configuration (employee cap, gross receipts cap, minimum qualifying expense, and qualifying date window). |
| `samples/sample_batch.json` & `samples/sample_batch.csv` | Sample cohort input files for testing batch screening and audit exports. |
| `test_eligibility_validator.py` | Core unit tests for `validate_application` statutory rule checks. |
| `tests/test_batch_cli_screening.py` | Automated unit tests covering rule validation, malformed input handling, decision precedence, batch ingestion, and CLI audit export. |
| `/docs/compliance_matrix.md` | *(Placeholder)* Documentation of the policy-to-product translation mapping. |
| `/analysis/spatial_distribution.ipynb` | *(Placeholder)* Jupyter notebook demonstrating GIS heat-mapping of fund distribution across NY counties. |

## CLI Usage

Run the batch validator against the bundled synthetic dataset (outputs plain text to stdout by default):
```bash
pip install -r requirements.txt
```

### 2. Launch the Interactive Streamlit Simulator

```bash
streamlit run app.py
```

### 3. Run the Standalone CLI Validator

`eligibility_validator.py` has no Streamlit dependency and can be run directly with only the Python standard library:
### Prerequisites
- Python 3.9–3.11+

```bash
python3 eligibility_validator.py
```

Evaluate a specific JSON file and print a structured JSON summary:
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
```bash
python eligibility_validator.py
```

### Lint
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
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
```

## Configuration & Secrets

No API keys, database credentials, or `.env` files are required to run `eligibility_validator.py`.

## Data Sources & Manual Refresh

- **Statutory Program Parameters** (`PROGRAM_START_DATE`, `PROGRAM_END_DATE`, `MAX_FULL_TIME_EMPLOYEES`, `MAX_GROSS_RECEIPTS`, `MIN_QUALIFYING_EXPENSE`): Defined directly in `eligibility_validator.py` based on NY ESD COVID-19 Capital Costs Tax Credit Program statutory guidelines (last updated **2026-03-13**).
- **Sample Payload**: Simulated applicant payload embedded in `eligibility_validator.py` for local verification.
- **Manual Refresh Steps**: If statutory thresholds or program dates change, update the top-level constants in `eligibility_validator.py` and re-run `python eligibility_validator.py` and `flake8`. Automated data-refresh workflows are not required for this static statutory model and are tracked separately for live data apps.

## Technologies & Skills

- **Policy & Compliance:** Federal/State Regulatory Analysis, Statutory Translation, Audit Preparation
- **Data & Analytics:** GIS Mapping, Spatial Analysis, Heat Maps, Gap Analysis, Python
- **Product & Program Management:** SaaS Implementation, Agile/Waterfall Methodologies, Executive Advisory, Stakeholder Liaison

Execute the built-in sample application check directly with Python:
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

## Testing & Linting

Run the test suite locally:

```bash
pytest -v
```

Run the same Ruff lint and formatting checks executed in GitHub Actions:

```bash
ruff check .
ruff format --check .
```

## Data Governance & Disclaimer

This repository contains simulated compliance frameworks, synthetic applicant records, and portfolio documentation for demonstration purposes. All proprietary client data, personally identifiable information (PII), and original SaaS deployment code have been excluded or anonymized.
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
## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
