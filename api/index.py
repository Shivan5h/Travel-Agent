"""Vercel Python Serverless Function entrypoint."""

import sys
from pathlib import Path

# Ensure `src/` is importable on Vercel without editable install
_SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from travel_concierge.api import app  # noqa: E402, F401
