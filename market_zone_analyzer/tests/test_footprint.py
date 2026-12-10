import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.footprint import compute_footprint_from_data


class TestFootprintEngine(unittest.TestCase):
    def test_tick_rule_footprint_poc_delta_and_disclosure(self):
        bars = pd.DataFrame([
            {"time": 1700000000, "open": 3600.0, "high": 3602.0, "low": 3599.5, "close": 3601.5},
            {"time": 1700000300, "open": 3601.5, "high": 3602.0, "low": 3600.0, "close": 3600.2},
        ])
        ticks = pd.DataFrame([
            {"time_msc": 1700000010000, "bid": 3600.0, "ask": 3600.2},
            {"time_msc": 1700000020000, "bid": 3600.5, "ask": 3600.7},  # up -> ask
            {"time_msc": 1700000030000, "bid": 3601.0, "ask": 3601.2},  # up -> ask
            {"time_msc": 1700000040000, "bid": 3600.8, "ask": 3601.0},  # down -> bid
            {"time_msc": 1700000310000, "bid": 3601.2, "ask": 3601.4},  # up -> ask
            {"time_msc": 1700000320000, "bid": 3600.6, "ask": 3600.8},  # down -> bid
            {"time_msc": 1700000330000, "bid": 3600.1, "ask": 3600.3},  # down -> bid
        ])
        res = compute_footprint_from_data(bars, ticks, step=1.0)
        self.assertIn("Tick-Rule Proxy", res["source_note"])
        self.assertEqual(len(res["candles"]), 2)
        c0, c1 = res["candles"]
        self.assertEqual(c0["total_vol"], 4)
        self.assertEqual(c0["delta"], 2)  # 3 ask - 1 bid
        self.assertEqual(c1["total_vol"], 3)
        self.assertEqual(c1["delta"], -1)  # 1 ask - 2 bid
        self.assertEqual(res["cvd"], 1)
        self.assertIsNotNone(c0["poc"])


if __name__ == "__main__":
    unittest.main()
