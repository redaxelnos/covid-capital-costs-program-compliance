# AGENTS.md

## Local Lint Check

Before committing or opening a pull request, run the exact `flake8` command enforced by `.github/workflows/python-package.yml`:

```bash
flake8 . --count --max-complexity=10 --max-line-length=127 --show-source --statistics
```

If `flake8` is not installed locally, install it with:

```bash
python3 -m pip install flake8
```

## Local Tests

Run the unit test suite with `pytest`:

```bash
pytest
```

## Local Script Verification

Run the eligibility validator script to verify sample output:

```bash
python3 eligibility_validator.py
```
