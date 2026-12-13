import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.mars60_oscillator import compute_mars60_from_1s_arrays


class TestMars60Oscillator(unittest.TestCase):
    def test_mars60_bullish_pass(self):
        n = 100
        sec = np.arange(1000, 1000 + n, dtype=np.int64)
        bid = 2600.0 + np.linspace(0.0, 2.5, n)
        ask = bid + 0.20
        res = compute_mars60_from_1s_arrays(sec, bid, ask, m5_high=2601.5, m5_low=2599.5)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["score"], 65.0)
        self.assertEqual(res["status"], "PASS_BUY")
        self.assertGreater(len(res["series"]), 0)

    def test_mars60_bearish_pass(self):
        n = 100
        sec = np.arange(1000, 1000 + n, dtype=np.int64)
        bid = 2610.0 - np.linspace(0.0, 2.5, n)
        ask = bid + 0.20
        res = compute_mars60_from_1s_arrays(sec, bid, ask, m5_high=2610.5, m5_low=2608.5)
        self.assertTrue(res["ok"])
        self.assertLessEqual(res["score"], -65.0)
        self.assertEqual(res["status"], "PASS_SELL")

    def test_mars60_structure_break_reject(self):
        n = 100
        sec = np.arange(1000, 1000 + n, dtype=np.int64)
        bid = 2600.0 + np.linspace(0.0, 1.0, n)
        ask = bid + 0.20
        res = compute_mars60_from_1s_arrays(sec, bid, ask, m5_high=2605.0, m5_low=2602.0)
        self.assertEqual(res["status"], "REJECT")
        self.assertEqual(res["kill_reason"], "STRUCTURE_BREAK")

    def test_mars60_short_input_wait(self):
        sec = np.arange(10, dtype=np.int64)
        bid = np.full(10, 2600.0)
        ask = np.full(10, 2600.2)
        res = compute_mars60_from_1s_arrays(sec, bid, ask)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "WAIT")


if __name__ == "__main__":
    unittest.main()
