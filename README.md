# COVID-19 Capital Costs Tax Credit Program: Compliance & Distribution Platform

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.9%20%7C%203.10%20%7C%203.11-blue.svg)

- **Author:** Alexander Morrison, MPP
- **Role:** Program Strategy Manager / Policy Researcher
- **Client Focus:** New York State (Empire State Development — NY ESD)

## Overview

This repository outlines the structural framework, statutory compliance logic, and eligibility validation architecture developed for the implementation of the **COVID-19 Capital Costs Tax Credit Program**.

Administered via a centralized SaaS platform, this initiative provided financial relief to small businesses that incurred qualifying structural and operational costs to comply with COVID-19 safety guidelines. The primary challenge was translating complex state and federal statutory requirements into a deterministic, automated digital application pipeline and executive reporting workflow for government stakeholders.

## Live Demo

This repository is a standalone Python compliance library and simulation script rather than a hosted web dashboard. See [Local Setup](#local-setup) below to run the eligibility validation engine and automated test suite locally.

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

## Repository Contents

| File | Description |
| --- | --- |
| `eligibility_validator.py` | Python compliance validation engine translating NY ESD statutory business rules into programmatic eligibility checks. |
| `test_eligibility_validator.py` | Unit tests verifying approval, denial, and manual review decision paths. |
| `requirements.txt` | Pinned development and CI dependencies (`flake8`, `pytest`). |
| `.github/workflows/python-package.yml` | Automated GitHub Actions CI workflow running lint, import/compile checks, and `pytest`. |

## Local Setup

```bash
git clone https://github.com/redaxelnos/covid-capital-costs-program-compliance.git
cd covid-capital-costs-program-compliance
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run the sample eligibility check:

```bash
python eligibility_validator.py
```

Run linting and unit tests:

```bash
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
pytest
```

## Environment Variables & Secrets

No API keys, database credentials, or environment variables are required to run this repository.

## Data Sources & Attribution

- **New York State Empire State Development (NY ESD):** Statutory eligibility thresholds and program guidelines for the COVID-19 Capital Costs Tax Credit Program (2021–2022 qualifying period).
- **Simulated Payloads:** All sample applications in `eligibility_validator.py` and `test_eligibility_validator.py` are synthetic for portfolio demonstration purposes. No proprietary client data, PII, or production SaaS source code is included.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
