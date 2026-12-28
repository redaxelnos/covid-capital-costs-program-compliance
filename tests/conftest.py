"""Ensure the repository root is importable when invoking bare `pytest`."""

import sys
from pathlib import Path
"""Pytest configuration ensuring the repository root is importable."""

from pathlib import Path
import sys

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
