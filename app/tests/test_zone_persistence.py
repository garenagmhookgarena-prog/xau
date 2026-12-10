"""Unit tests for Sticky Zone Persistence across analyze_snapshot() calls."""
from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from analyzer import analyze_snapshot
from data_loader import DataQualityReport


def _make_df(n: int = 260, base: float = 3700.0, tf_sec: int = 300) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    t = np.arange(n, dtype=np.int64) * tf_sec + 1_700_000_000
    c = base + np.cumsum(rng.normal(0.0, 0.8, size=n))
    o = np.roll(c, 1)
    o[0] = base
    h = np.maximum(o, c) + rng.uniform(0.3, 1.2, size=n)
    l = np.minimum(o, c) - rng.uniform(0.3, 1.2, size=n)
    v = rng.integers(100, 600, size=n)
    return pd.DataFrame({"time": t, "open": o, "high": h, "low": l, "close": c, "tick_volume": v})


class TestZonePersistence(unittest.TestCase):
    def test_locked_prev_zones_preserve_origin_time_and_stay_sticky(self) -> None:
        df5 = _make_df(260, base=3700.0, tf_sec=300)
        df15 = _make_df(260, base=3700.0, tf_sec=900)
        df30 = _make_df(260, base=3700.0, tf_sec=1800)
        data = {"M5": df5, "M15": df15, "M30": df30}
        reps = {
            k: DataQualityReport(k, 260, 260, 260, 0, 0, False, False, "HIGH", [])
            for k in data
        }
        res1 = analyze_snapshot(data, reps, min_score=50.0)
        zones1 = res1.get("zones", [])
        self.assertTrue(len(zones1) > 0)
        # Every zone must carry its causal origin timestamp > 0
        for z in zones1:
            self.assertGreater(int(z.get("time", 0)), 0)

        # Pick a high-score sticky zone below last_close and pass as prev_zones on next bar
        last_c = float(df5["close"].iloc[-1])
        pinned = dict(zones1[0])
        pinned["type"] = "DEMAND"
        pinned["high"] = round(last_c - 5.0, 2)
        pinned["low"] = round(last_c - 9.0, 2)
        pinned["midpoint"] = round(last_c - 7.0, 2)
        pinned["timeframe"] = "M15"
        pinned["time"] = int(df15["time"].iloc[-2])  # recent origin -> not invalidated
        pinned["score"] = 85.0
        pinned["grade"] = "A+"

        res2 = analyze_snapshot(data, reps, min_score=50.0, prev_zones=[pinned])
        matched = [z for z in res2["zones"] if abs(z["low"] - pinned["low"]) < 0.01 and abs(z["high"] - pinned["high"]) < 0.01]
        self.assertEqual(len(matched), 1)
        self.assertTrue(matched[0].get("locked"))


if __name__ == "__main__":
    unittest.main()
