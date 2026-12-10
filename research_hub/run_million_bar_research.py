"""Central Million-Bar Research Runner (C:\\ข้อมูลแท่ง\\XAUUSD_M5.csv — 1.4M+ bars).

Runs all key causal research suites across multi-era samples or full dataset:
  1. A-Box Manipulation & AMD Rate (research_a_manipulation)
  2. M5 AMD Box Physical Anatomy (research_m5_amd_anatomy)
  3. Squeeze-Coupled MACD Leader (research_squeeze_macdl_coupling)
  4. Auto Chart Patterns OOS (research_chart_patterns)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
PY = sys.executable

SCRIPTS = [
    ("1. A-Box Manipulation & AMD (200k-bar 5-Era Sample)", HUB_DIR / "research_a_manipulation.py"),
    ("2. M5 AMD Box Anatomy (Real vs Fake)", HUB_DIR / "research_m5_amd_anatomy.py"),
    ("3. Squeeze-Coupled MACD Leader (M5/M15 OOS)", HUB_DIR / "research_squeeze_macdl_coupling.py"),
    ("4. Auto Chart Patterns (M5/M15 OOS)", HUB_DIR / "research_chart_patterns.py"),
]


def main() -> None:
    ap = argparse.ArgumentParser(description="Central Million-Bar Research Runner")
    ap.add_argument("--only", type=int, default=0, help="Run only script # (1-4), 0 = run all")
    args = ap.parse_args()

    for idx, (title, path) in enumerate(SCRIPTS, 1):
        if args.only and args.only != idx:
            continue
        print("\n" + "=" * 76)
        print(f"RUNNING {title}")
        print("=" * 76)
        subprocess.run([PY, str(path)], cwd=str(HUB_DIR), check=False)


if __name__ == "__main__":
    main()
