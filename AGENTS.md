# AGENTS.md

## Local Code Quality Checks

Before committing or opening a pull request, run the exact lint, formatting, syntax, data provenance, and test checks enforced by CI:

```bash
ruff check .
ruff format --check .
flake8 . --count --max-complexity=10 --max-line-length=127 --show-source --statistics
python3 -m py_compile app.py batch_evaluator.py eligibility_validator.py tests/test_eligibility_validator.py scripts/verify_data_manifest.py
python3 scripts/verify_data_manifest.py
pytest -v
pre-commit run --all-files
```

To automatically apply Ruff formatting fixes locally:

```bash
ruff format .
```

## Data Provenance Verification

Verify that bundled datasets (`data/sample_applications.csv`, `data/sample_applications.json`) and statutory rules (`config/ny_esd_rules.json`) match the SHA-256 checksums, schemas, and statutory bounds recorded in `data/data_manifest.json`:

```bash
python3 scripts/verify_data_manifest.py
```

## Local Script Verification

Run the eligibility validator script to verify sample output:

```bash
python3 eligibility_validator.py
```

## Standards

- Ruff configuration is defined in `pyproject.toml` (pinned to `ruff==0.17.6` in CI and `.pre-commit-config.yaml`).
- Do not disable lint rules, add `# noqa` suppressions for fixable issues, or mask failures with `--exit-zero`.
