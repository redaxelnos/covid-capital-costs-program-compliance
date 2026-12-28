# COVID-19 Capital Costs Tax Credit Program: Compliance & Distribution Platform

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Client Focus:** New York State (Empire State Development — NY ESD)

## Overview

This repository outlines the structural framework, statutory compliance logic, and analytical methodology developed for the implementation of the **COVID-19 Capital Costs Tax Credit Program**.

Administered via a centralized SaaS platform, this initiative provided financial relief to small businesses that incurred qualifying structural and operational costs to comply with COVID-19 safety guidelines. The primary challenge was translating complex state and federal statutory requirements into an automated digital application pipeline and executive dashboard for government stakeholders.

> **Note:** This repository contains simulated frameworks and logic models for portfolio demonstration purposes. All proprietary client data, PII, and production SaaS source code from the original deployment have been excluded or anonymized.

## Live Demo

This repository is a standalone Python compliance logic demonstration (`eligibility_validator.py`) with no hosted web frontend. Run it locally using the setup instructions below.

## Project Scope & Methodologies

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

## Repository Contents

| Path | Description |
| --- | --- |
| `eligibility_validator.py` | Sample Python framework translating NY ESD statutory business rules into programmatic validation checks (`validate_application`). |
| `requirements.txt` | Minimal pinned CI/development dependencies (`flake8`, `pytest`). `eligibility_validator.py` itself uses only the Python standard library. |
| `.github/workflows/python-package.yml` | GitHub Actions workflow running `flake8` linting and `pytest` across Python 3.9, 3.10, and 3.11. |
| `LICENSE` | MIT License. |

## Local Setup & Usage

### Prerequisites
- Python 3.9–3.11+

### Installation
```bash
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

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
