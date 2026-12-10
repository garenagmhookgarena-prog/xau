#!/usr/bin/env python
"""Phase 2 launcher — runs Batch 1 (items 1-3) then rebuilds the Thai summary.

``RUN_PHASE2.bat`` already looks for ``run_phase2.py`` in this folder, so this
file makes the existing launcher work without changing anything outside
``research_hub/phase2``.

The tick-rule delta collector (item 4) is intentionally NOT run here: it is a
daily background job (``tick_delta/RUN_TICK_DELTA_DAILY.bat``) and would slow a
research run down by an order of magnitude.  Run it separately:

    python tick_delta\\collect_tick_rule_delta.py --days-back 2
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _run(script: str) -> None:
    path = HERE / script
    print(f"\n=== {script} ===", flush=True)
    runpy.run_path(str(path), run_name="__main__")


if __name__ == "__main__":
    _run("run_phase2_batch1.py")
    _run("write_phase2_batch1_report.py")
