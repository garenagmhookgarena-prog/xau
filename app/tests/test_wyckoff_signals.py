"""Unit tests for Master Wyckoff + Liquidity Sweep Signal Engine, scoring adjustments, and Split Exit."""
from __future__ import annotations

import unittest
import numpy as np
import pandas as pd

from engines.wyckoff_signals import deduplicate_signals, evaluate_zone_signals
from engines.zone_scoring import apply_research_adjustments
from engines.mt5_trader import build_split_exit_plan
from engines.neural_scorer import score_zone_neural


def _make_base_df(n: int = 50, base_px: float = 2650.0) -> pd.DataFrame:
    t = np.arange(n, dtype=np.int64) * 300 + 1700000000
    o = np.full(n, base_px, dtype=np.float64)
    c = np.full(n, base_px + 0.2, dtype=np.float64)
    h = np.full(n, base_px + 1.0, dtype=np.float64)
    l = np.full(n, base_px - 1.0, dtype=np.float64)
    v = np.full(n, 100.0, dtype=np.float64)
    # Slight downtrend into bar 41, staying strictly above 2644.5 before touch
    for i in range(25, 42):
        o[i] = base_px - (i - 25) * 0.25
        c[i] = o[i] - 0.2
        h[i] = o[i] + 0.4
        l[i] = c[i] - 0.3
    return pd.DataFrame({"time": t, "open": o, "high": h, "low": l, "close": c, "tick_volume": v})


class TestWyckoffSignals(unittest.TestCase):
    def test_spring_plus_rsi_flip_triggers_master_wyckoff(self) -> None:
        df = _make_base_df(50)
        # Zone at [2641.5, 2644.0], origin at bar 20
        zone = {"type": "DEMAND", "low": 2641.5, "high": 2644.0, "timeframe": "M15", "time": int(df["time"].iloc[20])}
        # Bar 43: Wyckoff Spring sweeping below zone low (2640.5) & reclaiming close inside zone (2643.5)
        df.loc[43, ["open", "high", "low", "close", "tick_volume"]] = [2643.0, 2644.0, 2640.5, 2643.5, 180.0]
        # Bar 44-45: strong bounce -> RSI flips up >= +5 / >50
        df.loc[44, ["open", "high", "low", "close", "tick_volume"]] = [2643.5, 2646.5, 2643.2, 2646.2, 200.0]
        df.loc[45, ["open", "high", "low", "close", "tick_volume"]] = [2646.2, 2649.0, 2646.0, 2648.5, 210.0]

        res = evaluate_zone_signals(df, zone, lookback_touch_bars=12)
        import json
        json.dumps(res)  # Must be strictly JSON-serializable (no numpy.bool_)
        self.assertTrue(res["has_signal"])
        self.assertTrue(res["wyckoff_flags"]["spring"])
        self.assertTrue(res["wyckoff_flags"]["rsi_flip"])
        self.assertTrue(res["wyckoff_flags"]["master_wyckoff"])
        self.assertIn(res["signal_tier"], ("A (MASTER_WK)", "A+ (SNIPER)"))
        self.assertIsNotNone(res["exit_plan"])

        nn_res = score_zone_neural(df, zone, touch_idx=43)
        self.assertTrue(nn_res["nn_available"])
        self.assertGreaterEqual(nn_res["nn_prob_bounce"], 0.0)
        self.assertLessEqual(nn_res["nn_prob_bounce"], 1.0)

    def test_sweep_accum_breakout_triggers_sniper(self) -> None:
        df = _make_base_df(55)
        zone = {"type": "DEMAND", "low": 2641.5, "high": 2644.0, "timeframe": "M5", "time": int(df["time"].iloc[15])}
        # Bar 42: Sweep 20-bar low & reclaim
        df.loc[42, ["open", "high", "low", "close", "tick_volume"]] = [2643.0, 2643.8, 2639.0, 2643.2, 160.0]
        # Bars 43..46: tight 4-bar accumulation above midpoint (2642.75), box <= 1.8 ATR
        for k in range(43, 47):
            df.loc[k, ["open", "high", "low", "close", "tick_volume"]] = [2643.3, 2644.2, 2642.9, 2643.8, 70.0]
        # Bar 47: Breakout candle >= 0.5 ATR above box_hi (2644.2)
        df.loc[47, ["open", "high", "low", "close", "tick_volume"]] = [2643.8, 2646.5, 2643.6, 2646.2, 220.0]

        res = evaluate_zone_signals(df, zone, lookback_touch_bars=15)
        self.assertTrue(res["has_signal"])
        self.assertTrue(res["wyckoff_flags"]["sweep_accum"])
        self.assertTrue(res["wyckoff_flags"]["sweep_accum_breakout"])
        self.assertEqual(res["signal_tier"], "A+ (SNIPER)")

    def test_deduplicate_merges_m5_into_m15_within_cooldown(self) -> None:
        sigs = [
            {"zone_id": "D001", "type": "DEMAND", "timeframe": "M5", "signal_tier": "A (MASTER_WK)", "has_signal": True, "signal_time": 1000, "tags": ["WK_SPRING"]},
            {"zone_id": "D002", "type": "DEMAND", "timeframe": "M15", "signal_tier": "A (MASTER_WK)", "has_signal": True, "signal_time": 1300, "tags": ["WK_LPS"]},
        ]
        dedup = deduplicate_signals(sigs, cooldown_sec=900)
        self.assertEqual(len(dedup), 1)
        self.assertEqual(dedup[0]["timeframe"], "M15")
        self.assertTrue(dedup[0].get("mtf_confluence"))
        self.assertIn("MTF_CONFIRMED", dedup[0]["tags"])

    def test_research_adjustments_and_split_exit(self) -> None:
        base = {"score": 70.0, "grade": "B", "high_bounce": False}
        boosted = apply_research_adjustments(
            base,
            sig_info={
                "has_signal": True,
                "wyckoff_flags": {"master_wyckoff": True, "lps": True, "holds_mid_3": True},
                "negative_filters": [],
                "approach": "V_SHAPE",
            },
            nested_h4=True,
        )
        self.assertGreater(boosted["score"], 85.0)
        self.assertTrue(boosted["high_bounce"])

        penalized = apply_research_adjustments(
            base,
            sig_info={"has_signal": False, "wyckoff_flags": {}, "negative_filters": ["TL_SWEPT", "CASCADE_2+"], "approach": "COMPRESSION"},
            nested_h4=False,
        )
        self.assertLess(penalized["score"], base["score"])

        plan = build_split_exit_plan("BUY", 0.20, 2650.0, 2.0, 2647.8, trail_mode="EMA20_TRAIL")
        self.assertEqual(plan["leg1_volume"], 0.10)
        self.assertEqual(plan["leg2_volume"], 0.10)
        self.assertEqual(plan["leg1_tp"], 2654.0)
        self.assertEqual(plan["leg2_tp_target"], 2658.0)


if __name__ == "__main__":
    unittest.main()
