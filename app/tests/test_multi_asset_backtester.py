"""Unit tests for tools/multi_asset_backtester.py (headless, no MT5 required)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

TOOLS_DIR = Path(__file__).resolve().parent.parent.parent / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from multi_asset_backtester import (
    DEFAULT_ASSETS,
    AssetSpec,
    build_html_report,
    fmt_thai,
    run_backtest_on_dataframe,
    save_trades_csv,
    thai_session_label,
)


class TestMultiAssetBacktester(unittest.TestCase):
    def test_six_distinct_strategies_configured(self):
        self.assertEqual(len(DEFAULT_ASSETS), 6)
        strategies = [a.strategy for a in DEFAULT_ASSETS]
        self.assertEqual(len(strategies), len(set(strategies)), "Each asset must have a distinct strategy")

    def test_thai_timestamp_and_session_labels(self):
        # 2026-12-11 06:00 UTC == 13:00 Thai -> LONDON
        ep_lon = int(datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc).timestamp())
        self.assertEqual(fmt_thai(ep_lon), "2026-12-11 13:00")
        self.assertIn("LONDON", thai_session_label(ep_lon))

        # 2026-12-11 02:00 UTC == 09:00 Thai -> ASIA
        ep_asia = int(datetime(2026, 12, 11, 2, 0, tzinfo=timezone.utc).timestamp())
        self.assertIn("ASIA", thai_session_label(ep_asia))

        # 2026-12-11 14:00 UTC == 21:00 Thai -> NEWYORK
        ep_ny = int(datetime(2026, 12, 11, 14, 0, tzinfo=timezone.utc).timestamp())
        self.assertIn("NEWYORK", thai_session_label(ep_ny))

    def test_dataframe_backtest_and_report_exports(self):
        # Synthetic H1 trending bars with periodic 2x ATR expansion breakouts
        t0 = int(datetime(2026, 10, 1, 0, 0, tzinfo=timezone.utc).timestamp())
        rows = []
        px = 100.0
        for k in range(240):
            if k in (80, 120, 160, 200):
                o = px
                l = px - 0.2
                h = px + 3.2
                c = px + 3.0  # strong close near high (> 78%) & range >= 1.6*ATR
                px = c
            else:
                o = px
                h = px + 0.6
                l = px - 0.5
                c = px + 0.15
                px = c
            rows.append({
                "time": t0 + k * 3600, "open": o, "high": h, "low": l, "close": c,
                "tick_volume": 150, "spread": 5,
            })
        df = pd.DataFrame(rows)
        spec = AssetSpec("USOILm", "H1", "DUAL_ATR_EXPANSION", 2.0, False, 240, "test")
        meta = {
            "point": 0.001, "digits": 3, "tick_size": 0.001, "tick_value": 0.01,
            "volume_min": 0.01, "volume_step": 0.01, "spread": 5,
            "swap_mode": 0, "swap_long": 0.0, "swap_short": 0.0,
        }
        res = run_backtest_on_dataframe(spec, df, meta, capital=300.0, risk_pct=1.0)
        self.assertGreaterEqual(res["all"]["n"], 1)
        self.assertIn("data_start_th", res)
        self.assertIn("split_time_th", res)

        with tempfile.TemporaryDirectory() as tmp:
            csv_p = save_trades_csv(res["trades"], Path(tmp) / "t.csv")
            html_p = build_html_report([res], res["trades"], 300.0, Path(tmp) / "r.html")
            self.assertTrue(csv_p.exists())
            self.assertTrue(html_p.exists())
            self.assertIn("USOILm", html_p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
