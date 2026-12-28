# Repository Guidelines

## Local CI Checks

Run the same linting and test commands configured in `.github/workflows/python-package.yml` before opening or updating a pull request:

```bash
# Stop on Python syntax errors or undefined names
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics

# Check style, complexity, and line length (max 127 chars)
flake8 . --count --exit-zero --max-complexity=10 --max-line-length=127 --statistics

# Run unit tests
pytest
```

Keep code and tests compatible with Python 3.9, 3.10, and 3.11.
