"""Unit tests for engines.intermarket_dxy (pure, no MT5)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

import numpy as np
import pandas as pd

from engines.intermarket_dxy import (
    _align,
    analyze_dxy_intermarket,
    dxy_sr_alignment,
    dxy_zone_feature,
    rolling_correlation,
    smt_divergence,
)


def _mk_df(closes, base_hi=0.0, base_lo=0.0):
    closes = np.asarray(closes, dtype=np.float64)
    n = len(closes)
    t = np.arange(n) * 300
    return pd.DataFrame({
        "time": t,
        "open": closes,
        "high": closes + 0.5 + base_hi,
        "low": closes - 0.5 + base_lo,
        "close": closes,
    })


class TestRollingCorrelation(unittest.TestCase):
    def test_inverse_series_negative(self):
        n = 300
        x = 100 + np.cumsum(np.random.default_rng(0).normal(0, 0.2, n))
        y = 200 - 0.5 * (x - 100) + np.random.default_rng(1).normal(0, 0.001, n)
        c = rolling_correlation(x, y, 20)
        self.assertLess(c[-1], -0.9)

    def test_equal_series_positive(self):
        n = 200
        x = np.cumsum(np.random.default_rng(2).normal(0, 0.1, n))
        c = rolling_correlation(x, x.copy(), 30)
        self.assertGreater(c[-1], 0.99)

    def test_nan_prefix(self):
        n = 100
        x = np.random.default_rng(3).normal(0, 1, n)
        c = rolling_correlation(x, x, 20)
        self.assertTrue(np.isnan(c[10]))
        self.assertFalse(np.isnan(c[-1]))

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            rolling_correlation([1, 2, 3], [1, 2], 5)


class TestAlign(unittest.TestCase):
    def test_align_prefixes(self):
        t = np.arange(10) * 300
        x = pd.DataFrame({"time": t, "open": 1, "high": 2, "low": 0, "close": 1})
        d = pd.DataFrame({"time": t, "open": 3, "high": 4, "low": 2, "close": 3})
        m = _align(x, d)
        self.assertIn("xau_close", m.columns)
        self.assertIn("dxy_close", m.columns)
        self.assertEqual(len(m), 10)


class TestSmtDivergence(unittest.TestCase):
    def _m(self, xau, dxy):
        n = len(xau)
        xau = np.asarray(xau, float)
        dxy = np.asarray(dxy, float)
        return pd.DataFrame({
            "xau_high": xau + 1.0, "xau_low": xau - 1.0,
            "dxy_high": dxy + 1.0, "dxy_low": dxy - 1.0,
        })

    def test_bullish_xau(self):
        n = 40
        m = self._m(np.linspace(100, 110, n), np.linspace(200, 190, n))
        self.assertEqual(smt_divergence(m, lookback=20)["bias"], "BULLISH_XAU")

    def test_bearish_xau(self):
        n = 40
        m = self._m(np.linspace(110, 100, n), np.linspace(190, 200, n))
        self.assertEqual(smt_divergence(m, lookback=20)["bias"], "BEARISH_XAU")

    def test_neutral(self):
        n = 40
        m = self._m(np.linspace(100, 105, n), np.linspace(200, 205, n))
        self.assertEqual(smt_divergence(m, lookback=20)["bias"], "NEUTRAL")


class TestAnalyzeIntermarket(unittest.TestCase):
    def test_unavailable_when_no_dxy(self):
        xau = {"H1": _mk_df(np.linspace(100, 110, 200))}
        r = analyze_dxy_intermarket(xau, None)
        self.assertFalse(r["available"])

    def test_available_with_aligned_data(self):
        n = 200
        xau = _mk_df(100 + np.cumsum(np.random.default_rng(4).normal(0, 0.1, n)))
        dxy = _mk_df(200 - np.cumsum(np.random.default_rng(5).normal(0, 0.1, n)))
        r = analyze_dxy_intermarket({"H1": xau, "M15": xau, "M5": xau}, {"H1": dxy, "M15": dxy, "M5": dxy})
        self.assertTrue(r["available"])
        self.assertIn("correlations", r["timeframes"]["H1"])


class TestDxyZoneFeature(unittest.TestCase):
    def test_unavailable_zero(self):
        self.assertEqual(dxy_zone_feature({"available": False}, "DEMAND")["value"], 0.0)

    def test_value_in_range(self):
        im = {
            "available": True,
            "primary_tf": "H1",
            "timeframes": {"H1": {"corr_now": -0.8, "smt": {"bias": "BULLISH_XAU"},
                                   "sr_alignment": {"alignment": "DXY_NEAR_SUPPORT"}}},
        }
        v = dxy_zone_feature(im, "DEMAND")["value"]
        self.assertGreaterEqual(v, -1.0)
        self.assertLessEqual(v, 1.0)
        # corr -0.8 => +0.4, smt BULLISH_XAU => +1.0 -> 1.4 clipped to 1.0
        self.assertAlmostEqual(v, 1.0, places=2)


if __name__ == "__main__":
    unittest.main()
