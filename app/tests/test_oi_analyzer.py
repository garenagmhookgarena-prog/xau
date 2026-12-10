"""Unit tests for engines.oi_analyzer (pure, no MT5)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

import numpy as np
import pandas as pd

from engines.oi_analyzer import (
    PROXY_LABEL,
    analyze_oi_proxy,
    detect_liquidity_walls,
    overlap_with_zones,
)


def _mk_df(n=300, price_base=3000.0):
    rng = np.random.default_rng(2)
    close = price_base + rng.normal(0, 1.0, n)
    vol = np.ones(n) * 100.0
    vol[(close > price_base - 0.5) & (close < price_base + 0.5)] = 500.0
    t = np.arange(n) * 300
    return pd.DataFrame({
        "time": t, "open": close, "high": close + 0.5, "low": close - 0.5, "close": close,
        "tick_volume": vol, "real_volume": np.zeros(n),
    })


class TestDetectLiquidityWalls(unittest.TestCase):
    def test_high_volume_level_detected(self):
        df = _mk_df()
        walls = detect_liquidity_walls(df, lookback=300, n_bins=30, strength_mult=1.5)
        self.assertTrue(len(walls) > 0)
        # A wall near the injected high-volume level (3000) should be present
        prices = [w["price"] for w in walls]
        self.assertTrue(any(abs(p - 3000.0) < 2.0 for p in prices))

    def test_proxy_label(self):
        df = _mk_df()
        walls = detect_liquidity_walls(df, lookback=300, n_bins=30)
        self.assertTrue(all(w["source"] == PROXY_LABEL for w in walls))


class TestOverlapWithZones(unittest.TestCase):
    def test_overlap(self):
        walls = [{"price": 3000.0, "strength": 2.0}]
        zones = [{"id": "D1", "type": "DEMAND", "low": 2999.0, "high": 3001.0, "timeframe": "M5"}]
        out = overlap_with_zones(walls, zones, atr=1.0)
        self.assertEqual(out[0]["overlap_count"], 1)
        self.assertEqual(out[0]["overlaps_zones"][0]["id"], "D1")


class TestAnalyzeOiProxy(unittest.TestCase):
    def test_disclosure_and_proxy(self):
        df = _mk_df()
        zones = [{"id": "D1", "type": "DEMAND", "low": 2999.0, "high": 3001.0, "timeframe": "M5"}]
        res = analyze_oi_proxy(df, zones, lookback=300, n_bins=30, strength_mult=1.5, atr=1.0)
        self.assertTrue(res["is_proxy"])
        self.assertEqual(res["source"], PROXY_LABEL)
        self.assertIn("NOT real", res["disclosure"])
        self.assertTrue(len(res["walls"]) >= 1)


if __name__ == "__main__":
    unittest.main()
