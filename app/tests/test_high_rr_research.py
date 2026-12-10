"""Unit tests for research_high_rr_bounces (pure helpers; causal + Zone-Only)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

import numpy as np
import pandas as pd

import research_high_rr_bounces as rhr


class TestSplitRecords(unittest.TestCase):
    def test_chronological_60_40(self):
        recs = [{"touch_time": i, "mfe_r": 1.0, "broke": False} for i in range(10)]
        is_r, oos_r = rhr.split_records(recs, 0.6)
        self.assertEqual(len(is_r), 6)
        self.assertEqual(len(oos_r), 4)
        # IS strictly before OOS in time
        self.assertLess(is_r[-1]["touch_time"], oos_r[0]["touch_time"])


class TestStats(unittest.TestCase):
    def test_stats_math(self):
        # mfe: 3.5 (run12+13), 2.0 (run12), 1.0 (short), 0.2 (fail)
        recs = [
            {"mfe_r": 3.5, "broke": False},
            {"mfe_r": 2.0, "broke": False},
            {"mfe_r": 1.0, "broke": False},
            {"mfe_r": 0.2, "broke": False},
        ]
        s = rhr.stats(recs)
        self.assertEqual(s["N"], 4)
        self.assertAlmostEqual(s["run12"], 50.0)   # 2 of 4 >= 2
        self.assertAlmostEqual(s["run13"], 25.0)   # 1 of 4 >= 3
        self.assertAlmostEqual(s["short"], 25.0)   # 1 of 4 in [0.5, 2)
        self.assertAlmostEqual(s["fail"], 25.0)    # 1 of 4 < 0.5


class TestDeltaCat(unittest.TestCase):
    def test_priority(self):
        self.assertEqual(rhr.delta_cat({"delta_surge": True, "delta_flip2": True, "delta_absorption": True}), "SURGE")
        self.assertEqual(rhr.delta_cat({"delta_surge": False, "delta_flip2": True, "delta_absorption": True}), "FLIP2")
        self.assertEqual(rhr.delta_cat({"delta_surge": False, "delta_flip2": False, "delta_absorption": True}), "ABSORPTION")
        self.assertEqual(rhr.delta_cat({"delta_surge": False, "delta_flip2": False, "delta_absorption": False}), "NONE")


class TestEmaTrendCausal(unittest.TestCase):
    def test_trend_series_values(self):
        df = pd.DataFrame({
            "close": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10] * 10,
        })
        ts = rhr.ema_trend_series(df)
        self.assertEqual(len(ts), len(df))
        self.assertTrue(all(x in ("BULLISH", "BEARISH", "SIDEWAY") for x in ts))

    def test_trend_as_of_uses_prior_bar(self):
        times = np.arange(5) * 100          # 0,100,200,300,400
        trend = np.array(["A", "B", "C", "D", "E"], dtype=object)
        # t=250 -> last bar opened strictly before 250 is index 2 (time 200)
        self.assertEqual(rhr.trend_as_of(trend, times, 250), "C")
        # t=300 == times[3] -> strictly before -> index 2
        self.assertEqual(rhr.trend_as_of(trend, times, 300), "C")
        # t before the first bar -> default SIDEWAY
        self.assertEqual(rhr.trend_as_of(trend, times, -50), "SIDEWAY")


class TestZoneOnlyChecklist(unittest.TestCase):
    def test_checklist_no_trade_recommendation(self):
        recs = [{"mfe_r": 1.0, "broke": False, "type": "DEMAND", "depth_bucket": "BOTTOM_25%",
                 "delta_surge": True, "delta_flip2": False, "delta_absorption": False,
                 "delta_cat": "SURGE", "combined": "ALIGNED_TREND+SWEEP/MSS", "reject_atr": 0.6,
                 "has_displacement": True, "rej_cat": "DISP+REJ>=0.5ATR", "session": "LONDON",
                 "vol_regime": "HIGH", "tf": "M5", "h1_trend": "BULLISH", "m15_trend": "BULLISH",
                 "sweep": True, "mss_recent": True, "touch_time": 0}] * 30
        txt = rhr._build_checklist(recs)
        self.assertIn("Zone-Only", txt)
        self.assertIn("ไม่มี Entry/SL/TP/RR", txt)
        # The disclaimer mentions the forbidden words, but there must be no
        # concrete price/entry/SL/TP numbers being recommended.
        self.assertNotIn("Entry=", txt)


if __name__ == "__main__":
    unittest.main()
