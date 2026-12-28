# COVID-19 Capital Costs Tax Credit Program: Compliance & Distribution Platform

![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)

**Author:** Alexander Morrison, MPP  
**Role:** Program Strategy Manager / Policy Researcher  
**Client Focus:** New York State (Empire State Development - NY ESD)

## Overview

This repository outlines the structural framework, compliance logic, and geographic data analysis architecture developed for the implementation of the COVID-19 Capital Costs Tax Credit Program.

Administered via a centralized SaaS platform, this initiative provided financial relief to small businesses that incurred qualifying structural and operational costs to comply with COVID-19 safety guidelines. The primary challenge was translating complex state and federal statutory requirements into a seamless, automated digital application pipeline and dashboard for government stakeholders.

Project Scope & Methodologies
1. Statutory Compliance & Scope Analysis
Translated legislative text (state and federal rules) into definitive technical requirements for the SaaS application portal.
Developed eligibility logic matrices to verify applicant criteria (e.g., maximum employee counts, gross receipts thresholds, and qualifying expense date ranges).
Ensured audit-readiness and strict data governance in the handling of tax IDs, financial records, and grant distributions.
2. Eligibility Verification Engine
Designed the workflow for automated and manual review of application documents (receipts, tax returns, safety protocol documentation).
Implemented fraud-prevention guardrails and standardized approval/denial workflows to maintain program integrity.
3. Geographic & Fiscal Impact Analysis
Utilized GIS mapping and heat maps to visualize program reach, identifying underserved rural and urban corridors.
Performed gap analysis on program distribution to assess cost efficiency and ensure equitable allocation of the state's tax credit funds.
Built executive-level dashboards for government clients, providing real-time insights into fund depletion, application volume, and demographic impact.

Repository Contents
eligibility_validator.py: Python eligibility validation library and batch CLI screening runner with externalized rule loading and structured CSV/JSON audit export.
config/ny_esd_rules.json: Versioned default NY ESD statutory rule configuration (employee cap, gross receipts cap, minimum qualifying expense, and qualifying date window).
samples/sample_batch.json & samples/sample_batch.csv: Sample cohort input files for testing batch screening and audit exports.
tests/test_eligibility_validator.py: Automated unit tests covering rule validation, malformed input handling, decision precedence, batch ingestion, and CLI audit export.
/docs/compliance_matrix.md: (Placeholder) Documentation of the policy-to-product translation mapping.
/analysis/spatial_distribution.ipynb: (Placeholder) Jupyter notebook demonstrating GIS heat-mapping of fund distribution across NY counties.

Batch CLI Usage
Run batch eligibility screening using only the Python standard library (Python 3.9+):

  python3 eligibility_validator.py --input samples/sample_batch.json --output-dir audit_exports
  python3 eligibility_validator.py --input samples/sample_batch.csv --rules config/ny_esd_rules.json --output-dir audit_exports

Each run validates the JSON rule configuration at startup, screens every record (routing malformed dates or invalid fields to Manual Review without crashing the batch and preserving Denied precedence over Manual Review), prints a PII-free cohort summary to stdout, and writes timestamped CSV and JSON audit files to the output directory.

Technologies & Skills
Policy & Compliance: Federal/State Regulatory Analysis, Statutory Translation, Audit Preparation.
Data & Analytics: GIS Mapping, Spatial Analysis, Heat Maps, Gap Analysis, Python (Pandas, GeoPandas).
Product & Program Management: SaaS Implementation, Agile/Waterfall methodologies, Executive Advisory, Stakeholder Liaison.

Note: This repository contains simulated frameworks and logic models for portfolio demonstration purposes. All proprietary client data, PII, and specific SaaS source code from the original Forward deployment have been excluded or anonymized.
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
| `eligibility_validator.py` | Sample Python framework demonstrating how statutory business rules (FTE caps, gross receipts limits, qualifying expense minimums, statutory date ranges, and NYS registration) are translated into programmatic validation checks. |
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
            {"description": "HVAC Air Purifier Installation", "amount": 3500.00, "date": "2021-08-15"},
            {"description": "Outdoor Dining Structural Setup", "amount": 5000.00, "date": "2021-04-10"},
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
