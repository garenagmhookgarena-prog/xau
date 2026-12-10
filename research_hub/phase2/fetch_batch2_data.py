#!/usr/bin/env python
"""Batch 2 data prep: cache real MT5 bars for XAUUSDm / XAGUSDm / USDJPYm / DXYm.

Phase 2 rules apply: broker server time (EET/EEST) is converted to UTC by
``hub.core.server_to_utc``; nothing is fabricated when the terminal is missing.
Only writes into ``research_hub/cache`` (data cache) - never into ``app/``.
"""
from __future__ import annotations

import sys
from pathlib import Path

PHASE2 = Path(__file__).resolve().parent
HUB = PHASE2.parent
sys.path.insert(0, str(HUB))
sys.path.insert(0, str(HUB / "vendor"))

import pandas as pd  # noqa: E402

from hub import core  # noqa: E402

SYMBOLS = ["XAUUSDm", "XAGUSDm", "USDJPYm", "DXYm"]
BARS = {"M5": 10000, "M15": 20000}


def main() -> None:
    core.ensure_dirs()
    for tf, bars in BARS.items():
        for sym in SYMBOLS:
            path = core.CACHE / f"MT5_{sym}_{tf}.csv"
            try:
                df = core.fetch_mt5(sym, tf, bars)
            except Exception as exc:  # pragma: no cover - terminal dependent
                print(f"[fail] {sym} {tf}: {exc}", flush=True)
                continue
            df.to_csv(path, index=False)
            print(
                f"[ok] {sym} {tf}: {len(df)} bars "
                f"{pd.to_datetime(int(df['time'].iloc[0]), unit='s', utc=True)} -> "
                f"{pd.to_datetime(int(df['time'].iloc[-1]), unit='s', utc=True)}",
                flush=True,
            )


if __name__ == "__main__":
    main()
