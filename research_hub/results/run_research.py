"""Shim so ``RUN_ALL_RESEARCH.bat`` (which looks in ``research_hub\\results``)
runs the real research runner one level up without duplicating code."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

HUB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HUB))

if __name__ == "__main__":
    runpy.run_path(str(HUB / "run_research.py"), run_name="__main__")
