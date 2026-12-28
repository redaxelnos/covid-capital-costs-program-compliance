# AGENTS.md

## Local Code Quality Checks

Before committing or opening a pull request, run the exact lint, formatting, and pre-commit checks enforced by CI:

```bash
ruff check .
ruff format --check .
flake8 . --count --max-complexity=10 --max-line-length=127 --show-source --statistics
pre-commit run --all-files
```

To automatically apply Ruff formatting fixes locally:

```bash
ruff format .
```

To run the test suite:

```bash
pytest
```

## Local Script Verification

Run the eligibility validator script to verify sample output:

```bash
python3 eligibility_validator.py
```

## Standards

- Ruff configuration is defined in `pyproject.toml` (pinned to `ruff==0.17.6` in CI and `.pre-commit-config.yaml`).
- Do not disable lint rules, add `# noqa` suppressions for fixable issues, or mask failures with `--exit-zero`.
